"""The cell pool: one process per worker, one row per cell, no shared state.

Pebble owns the process lifecycle. A cell that overruns its watchdog is
terminated and recorded as ``timeout``; a worker that dies is recorded as
``crash`` with its exit code; either way the pool replaces the worker and the
campaign continues. The pool yields rows as they finish, so a killed run
keeps everything it measured.

A worker lost *after* its budget was consumed reads ``timeout``, not
``crash``: from the lab's side the cell spent its whole wall budget (queue
wait included, and named in the row) without a result, which is a budget
outcome — a settle past its tolerance included. A worker killed from outside
under load reads ``instrument``, not ``crash``: D21's digits cell (`lazy`,
tolerance 1e-6) died by SIGKILL ~121 s into a 577 s budget under
shared-machine load, and that row is the machine's, not the primitive's
(measured 2026-12-08, `scripts/probes/lazy_tolerance.py`; TODO128 R0). Any
other worker loss is a ``crash`` with its exit code.
"""

from __future__ import annotations

import multiprocessing as mp
import time
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from computronium.lab.cell import CellResult, CellSpec

__all__ = ["Pool"]

#: The signals an outside kill sends: SIGKILL (a scheduler or the OOM killer)
#: and SIGTERM. A worker that takes any other signal failed on its own.
_EXTERNAL_KILLS: Final[frozenset[int]] = frozenset({9, 15})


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

    def map(self, specs: Iterable[CellSpec]) -> Iterator[CellResult]:
        """Yield one result per spec, in completion order, never raising."""
        items = list(specs)
        if not items:
            return
        yield from self._run(items)

    def run(self, spec: CellSpec) -> CellResult:
        """Run one cell through the pool."""
        return next(self.map([spec]))

    def _run(self, specs: list[CellSpec]) -> Iterator[CellResult]:
        from concurrent.futures import TimeoutError as FutureTimeout

        from pebble import ProcessExpired, ProcessPool

        from computronium.lab.cell import CellResult, run_cell

        # Spawn, never fork: the parent holds torch threads, and a forked
        # worker inherits locks it can never release (measured: the 3-worker
        # resume died in 48 s with no traceback).
        context = mp.get_context("spawn")
        workers = min(self._workers, len(specs))
        with ProcessPool(max_workers=workers, context=context) as pool:
            scheduled = []
            submitted: list[float] = []
            for spec in specs:
                submitted.append(time.monotonic())
                scheduled.append((
                    pool.schedule(
                        run_cell,
                        args=(spec,),
                        timeout=spec.timeout_s or self._timeout_s,
                    ),
                    spec,
                ))
            for index, (future, spec) in enumerate(scheduled):
                try:
                    yield future.result()
                except FutureTimeout:
                    yield CellResult(
                        spec=spec,
                        status="timeout",
                        error=f"no result within {spec.timeout_s:g} s",
                    )
                except ProcessExpired as exc:
                    yield _expired_row(
                        spec,
                        time.monotonic() - submitted[index],
                        spec.timeout_s or self._timeout_s,
                        exc,
                    )
                except Exception as exc:  # ruff: ignore[blind-except] - a cell row, not a campaign
                    yield CellResult(
                        spec=spec,
                        status="error",
                        error=f"{type(exc).__name__}: {exc}",
                    )
