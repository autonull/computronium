"""The cell pool: one process per worker, one row per cell, no shared state.

Pebble owns the process lifecycle. A cell that overruns its watchdog is
terminated and recorded as ``timeout``; a worker that dies is recorded as
``crash`` with its exit code; either way the pool replaces the worker and the
campaign continues. The pool yields rows as they finish, so a killed run
keeps everything it measured.

Workers are warm for the life of a :class:`Pool` instance (TODO128 R8):
the first ``map`` imports the cell's world in each worker — outside every
cell's watchdog — and later maps reuse those workers, so a lane pays the
import once, not once per cell. ``close`` (or interpreter exit) stops them.

A worker lost *after* its budget was consumed reads ``timeout``, not
``crash``: from the lab's side the cell spent its whole wall budget (queue
wait included, and named in the row) without a result, which is a budget
outcome — a settle past its tolerance included. A worker killed from outside
under load reads ``instrument``, not ``crash``: D21's digits cell (`lazy`,
tolerance 1e-6) died by SIGKILL ~121 s into a 577 s budget under
shared-machine load, and that row is the machine's, not the primitive's
(measured 2026-12-08, `scripts/probes/lazy_tolerance.py`; TODO128 R0). Any
other worker loss is a ``crash`` with its exit code.

A worker whose CUDA context a device-side assert poisoned is discarded
at the next chunk boundary: the trigger row stands as its own verdict
and no later cell schedules into the sticky context (measured
2026-12-08 on sweep128: 825 fallout rows at ``epochs=0`` before the
discard existed; TODO128 R0 follow-up).
"""

from __future__ import annotations

import atexit
import multiprocessing as mp
import threading
import time
import weakref
from typing import TYPE_CHECKING, Final, Self

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from pebble import ProcessPool

    from computronium.lab.cell import CellResult, CellSpec

__all__ = ["Pool"]

#: The signals an outside kill sends: SIGKILL (a scheduler or the OOM killer)
#: and SIGTERM. A worker that takes any other signal failed on its own.
_EXTERNAL_KILLS: Final[frozenset[int]] = frozenset({9, 15})
#: How long a worker may take to import the cell's world once per lane.
_WARMUP_TIMEOUT_S: Final = 300.0

#: Pools with live workers, closed at interpreter exit.
_OPEN: Final[weakref.WeakSet[Pool]] = weakref.WeakSet()


def _close_open_pools() -> None:
    for pool in list(_OPEN):
        pool.close()


atexit.register(_close_open_pools)


def _import_cell_deps() -> bool:
    """Warm one worker: import exactly what :func:`run_cell` imports."""
    import torch  # ruff: ignore[unused-import]

    from computronium.experiment.kernel.evaluate import evaluate_cell  # ruff: ignore[unused-import]
    from computronium.experiment.registry.task_registry import (  # ruff: ignore[unused-import]
        get_task_registry,
    )
    from computronium.experiment.schema.coordinate import Coordinate, Schedule  # ruff: ignore[unused-import]
    from computronium.lab.instrument import cause_of  # ruff: ignore[unused-import]

    return True


def _expired_row(
    spec: CellSpec, elapsed_s: float, timeout_s: float, exc: Exception
) -> CellResult:
    """One lost worker: a budget spent, an outside kill, or a crash."""
    from computronium.experiment.schema.record import FailureCause
    from computronium.lab.cell import CellResult

    if elapsed_s >= timeout_s:
        return CellResult(
            spec=spec,
            status="timeout",
            error=(
                f"no result within {timeout_s:g} s (worker lost after {elapsed_s:.0f}s)"
            ),
        )
    code = getattr(exc, "exitcode", None)
    if isinstance(code, int) and -code in _EXTERNAL_KILLS:
        return CellResult(
            spec=spec,
            status="error",
            error=f"{exc}: signal {-code} from outside",
            cause=FailureCause.INSTRUMENT.value,
            exit_code=code,
        )
    return CellResult(
        spec=spec,
        status="crash",
        error=str(exc),
        exit_code=code if isinstance(code, int) else None,
    )


class Pool:
    """Run cells in worker processes, concurrent and isolated cell by cell."""

    def __init__(self, workers: int = 4, timeout_s: float = 600.0) -> None:
        self._workers = max(1, int(workers))
        self._timeout_s = float(timeout_s)
        self._pool: ProcessPool | None = None
        self._pool_workers = 0
        self._lock = threading.Lock()
        _OPEN.add(self)

    def close(self) -> None:
        """Stop the workers; a later ``map`` spawns a fresh, warm pool."""
        lock = getattr(self, "_lock", None)
        if lock is None:
            return
        with lock:
            pool, self._pool = self._pool, None
        if pool is not None:
            try:
                pool.stop()  # type: ignore[attr-defined]
                pool.join()  # type: ignore[attr-defined]
            except Exception:  # ruff: ignore[blind-except, try-except-pass] - closing must not raise
                pass

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def __del__(self) -> None:
        self.close()

    def map(self, specs: Iterable[CellSpec]) -> Iterator[CellResult]:
        """Yield one result per spec, in completion order, never raising."""
        items = list(specs)
        if not items:
            return
        yield from self._run(items)

    def run(self, spec: CellSpec) -> CellResult:
        """Run one cell through the pool."""
        return next(self.map([spec]))

    def _ensure_pool(self, specs: list[CellSpec]):
        """The live pebble pool, created and warmed on first use."""
        from pebble import ProcessPool

        with self._lock:
            if self._pool is not None:
                return self._pool
            # Spawn, never fork: the parent holds torch threads, and a forked
            # worker inherits locks it can never release (measured: the 3-worker
            # resume died in 48 s with no traceback).
            workers = min(self._workers, len(specs))
            pool = ProcessPool(max_workers=workers, context=mp.get_context("spawn"))
            self._pool = pool
            self._pool_workers = workers
            self._warm(pool, workers)
            return pool

    @staticmethod
    def _warm(pool, workers: int) -> None:
        """Import the cell's world in every worker, once, outside any watchdog."""
        futures = []
        for _ in range(workers):
            try:
                futures.append(
                    pool.schedule(_import_cell_deps, timeout=_WARMUP_TIMEOUT_S)
                )
            except Exception:  # ruff: ignore[blind-except] - cells name their own import failure
                break
        for future in futures:
            try:
                future.result(timeout=_WARMUP_TIMEOUT_S)
            except Exception:  # ruff: ignore[blind-except, try-except-continue] - a broken import is a cell row, not a campaign
                continue

    def _discard(self, pool) -> None:
        """Drop a pool: forget it under the lock, then stop it best-effort."""
        with self._lock:
            if self._pool is pool:
                self._pool = None
        try:
            pool.stop()  # type: ignore[attr-defined]
            pool.join()  # type: ignore[attr-defined]
        except Exception:  # ruff: ignore[blind-except, try-except-pass] - discarding must not raise
            pass

    @staticmethod
    def _resolve(
        future, spec: CellSpec, elapsed_s: float, timeout_s: float
    ) -> tuple[CellResult, bool]:
        """One scheduled cell's row; the flag says the pool itself broke."""
        from concurrent.futures import TimeoutError as FutureTimeout
        from concurrent.futures.process import BrokenProcessPool

        from pebble import ProcessExpired

        from computronium.lab.cell import CellResult

        try:
            return future.result(), False
        except BrokenProcessPool:
            return (
                CellResult(
                    spec=spec,
                    status="error",
                    error=(f"BrokenProcessPool: no worker survived for {spec.key()}"),
                ),
                True,
            )
        except FutureTimeout:
            return (
                CellResult(
                    spec=spec,
                    status="timeout",
                    error=f"no result within {spec.timeout_s:g} s",
                ),
                False,
            )
        except ProcessExpired as exc:
            return _expired_row(spec, elapsed_s, timeout_s, exc), False
        except Exception as exc:  # ruff: ignore[blind-except] - a cell row, not a campaign
            return (
                CellResult(
                    spec=spec,
                    status="error",
                    error=f"{type(exc).__name__}: {exc}",
                ),
                False,
            )

    def _run(self, specs: list[CellSpec]) -> Iterator[CellResult]:
        from concurrent.futures.process import BrokenProcessPool

        from computronium.lab.cell import run_cell
        from computronium.lab.instrument import is_cuda_context_error

        # Cells are scheduled one worker-width at a time: a worker whose
        # CUDA context an assert poisoned is discarded at the chunk
        # boundary, so the fallout is bounded by the chunk that met the
        # trigger instead of the rest of the lane (sweep128: 825 rows
        # scheduled into one dead context).
        for start in range(0, len(specs), self._workers):
            chunk = specs[start : start + self._workers]
            pool = self._ensure_pool(chunk)
            scheduled = []
            submitted: list[float] = []
            broken = False
            for spec in chunk:
                submitted.append(time.monotonic())
                try:
                    future = pool.schedule(
                        run_cell,
                        args=(spec,),
                        timeout=spec.timeout_s or self._timeout_s,
                    )
                except BrokenProcessPool, RuntimeError:
                    # A pool that died before scheduling measured nothing:
                    # drop it and resubmit on a fresh worker, so the row is a
                    # cell's outcome, not the manager's corpse (TODO131 W2).
                    self._discard(pool)
                    pool = self._ensure_pool(chunk)
                    try:
                        future = pool.schedule(
                            run_cell,
                            args=(spec,),
                            timeout=spec.timeout_s or self._timeout_s,
                        )
                    except (BrokenProcessPool, RuntimeError) as exc:
                        broken = True
                        future = _FailedFuture(exc)
                scheduled.append((future, spec))
            poisoned = False
            for index, (future, spec) in enumerate(scheduled):
                result, pool_broke = self._resolve(
                    future,
                    spec,
                    time.monotonic() - submitted[index],
                    spec.timeout_s or self._timeout_s,
                )
                broken = broken or pool_broke
                if result.error and is_cuda_context_error(result.error):
                    poisoned = True
                yield result
            if broken or poisoned:
                self._discard(pool)


class _FailedFuture:
    """A future already failed at schedule time: raises the stored error."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def result(self, timeout: float | None = None) -> object:
        raise self._exc
