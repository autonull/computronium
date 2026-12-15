"""The runtime_error cells of TODO143's failure map, re-run under current code.

The first triage pass left 19 cells with ``cause="runtime_error"`` in
``results/exp``. This probe replays each distinct cell (task + system hash)
with the stored coordinate and schedule under the working tree's code and says
which are stale rows and which are live defects.

Measured 2026-12-15 at ``baeb0500`` on ``results/exp``: 23 distinct cells;
18 pass (stale rows) and 5 are live (two fixed at ``20e13d15``, three
declared refusals).
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, cast

from computronium.experiment.schema.coordinate import Coordinate, Schedule
from computronium.measure.batch import scan_batches
from computronium.measure.runner import run_experiment


def _cells(results_dir: Path) -> list[tuple[str, str, Coordinate, Schedule]]:
    seen: dict[tuple[str, str], tuple[str, Coordinate, Schedule]] = {}
    for snap in scan_batches(results_dir):
        for row in snap.results:
            if row.status != "error" or row.cause != "runtime_error":
                continue
            key = (row.task, row.system_hash)
            if key in seen:
                continue
            coordinate = Coordinate.from_dict(cast("dict[str, Any]", dict(row.system)))
            schedule = Schedule.from_dict(cast("dict[str, Any]", dict(row.conditions)))
            seen[key] = (row.task, coordinate, schedule)
    return [
        (task, system_hash, coordinate, schedule)
        for (task, system_hash), (_, coordinate, schedule) in sorted(seen.items())
    ]


def _option(coordinate: Coordinate) -> str:
    from computronium.experiment.schema.coordinate import DEFAULT_AXES

    moved = (
        f"{axis}={getattr(coordinate, axis)}"
        for axis in DEFAULT_AXES
        if getattr(coordinate, axis) != DEFAULT_AXES[axis]
    )
    return ";".join(moved) or "reference"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--task", default=None)
    parser.add_argument("--rerun", action="store_true")
    args = parser.parse_args()
    cells = [
        cell
        for cell in _cells(args.results_dir)
        if args.task is None or cell[0] == args.task
    ]
    for task, system_hash, coordinate, schedule in cells:
        label = f"{task} {_option(coordinate)} [{system_hash[:8]}]"
        if not args.rerun:
            print(f"{label}: {schedule.epochs} epochs, seed {schedule.seed}")
            continue
        result = run_experiment(coordinate, schedule, threads=1)
        verdict = (
            result.status
            if result.status == "ok"
            else f"{result.status}/{result.cause}"
        )
        print(
            f"{label}: {verdict} in {result.walltime_s:.1f}s | {str(result.error or '')[:160]}"
        )


if __name__ == "__main__":
    main()
