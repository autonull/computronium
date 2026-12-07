"""The cell pool: one process per worker, one row per cell, no shared state.

Pebble owns the process lifecycle. A cell that overruns its watchdog is
terminated and recorded as ``timeout``; a worker that dies is recorded as
``crash`` with its exit code; either way the pool replaces the worker and the
campaign continues. The pool yields rows as they finish, so a killed run
keeps everything it measured.
"""

from __future__ import annotations

import multiprocessing as mp
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from computronium.lab.cell import CellResult, CellSpec

__all__ = ["Pool"]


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
            scheduled = [
                (
                    pool.schedule(
                        run_cell,
                        args=(spec,),
                        timeout=spec.timeout_s or self._timeout_s,
                    ),
                    spec,
                )
                for spec in specs
            ]
            for future, spec in scheduled:
                try:
                    yield future.result()
                except FutureTimeout:
                    yield CellResult(
                        spec=spec,
                        status="timeout",
                        error=f"no result within {spec.timeout_s:g} s",
                    )
                except ProcessExpired as exc:
                    yield CellResult(
                        spec=spec,
                        status="crash",
                        error=str(exc),
                        exit_code=exc.exitcode,
                    )
                except Exception as exc:  # ruff: ignore[blind-except] - a cell row, not a campaign
                    yield CellResult(
                        spec=spec,
                        status="error",
                        error=f"{type(exc).__name__}: {exc}",
                    )
