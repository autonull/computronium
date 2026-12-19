"""Re-qualify the D1 conv cell and both TODO158 gates at the frozen HEAD.

TODO158 D1 retired ``geometry.hidden_dim`` on ``conv``. The canonical one-axis
conv cell therefore changed from the retired ``dcc5…`` key (a phantom width) to
``87…`` (the budget-sized ladder), so the historical two-seed conv rows are
inventory at a key the current coverage code no longer asks about. This probe
fills that key on every legal conv task with two seeds, then runs the coverage
and digital gates at the frozen code version.

The rows are gate evidence, not treatment readings: the reference row at the
same box is already stored for each task, and the coverage gate only needs the
legal pair to be finished. Run it from the repository root::

    uv run python scripts/probes/todo158_d1_requalify.py

Measured regime (2026-12-19, CUDA): nine legal conv tasks, seed 0/1, L0, one
epoch. The probe regenerates ``results/plan`` first, so it uses the current
library population rather than a copied cell list.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from todo158_cell_plan import _write_per_task, build_plan  # ruff: ignore[module-import-not-at-top-of-file]

from computronium.experiment.schema.coordinate import Coordinate  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.measure.batch import (  # ruff: ignore[module-import-not-at-top-of-file]
    ExperimentBatch,
    current_code_version,
    scan_batches,
)
from computronium.measure.cli import _schedule  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.measure.report import (  # ruff: ignore[module-import-not-at-top-of-file]
    coverage_entries,
    coverage_gate,
    digital_gate,
)
from computronium.measure.runner import (  # ruff: ignore[module-import-not-at-top-of-file]
    Job,
    execute_jobs,
)

if TYPE_CHECKING:
    from collections.abc import Sequence


def _conv_cell(plan: dict[str, object]) -> Coordinate:
    cells = plan["cells"]
    assert isinstance(cells, list)
    for cell in cells:
        assert isinstance(cell, dict)
        system = cell["system"]
        assert isinstance(system, dict)
        if system.get("geometry") == "conv":
            return Coordinate.from_dict(system)
    msg = "the plan has no conv cell"
    raise RuntimeError(msg)


def _conv_rows(entries: Sequence[dict[str, object]]) -> dict[str, set[int]]:
    """Ok seeds per task for the canonical conv cell."""
    found: dict[str, set[int]] = {}
    for entry in entries:
        if (
            entry.get("legal")
            and entry.get("axis") == "geometry"
            and entry.get("value") == "conv"
        ):
            seeds = entry.get("seeds")
            assert isinstance(seeds, list)
            found[str(entry["task"])] = {int(seed) for seed in seeds}
    return found


def _header(task: str, cell: Coordinate, seeds: Sequence[int]) -> dict[str, object]:
    return {
        "question": f"TODO158 D1 requalify {task}",
        "proposed_by": "measure",
        "kind": "explore",
        "declared": {"systems": [cell.to_dict()]},
        "tasks": [task],
        "epochs": 1,
        "fidelity": "L0",
        "seeds": list(seeds),
        "max_results": len(seeds),
    }


def _measure(
    task: str,
    cell: Coordinate,
    seeds: Sequence[int],
    *,
    results_dir: Path,
    device: str,
    timeout_s: float,
) -> None:
    path = results_dir / f"todo158-d1-conv-{task}.sqlite3"
    header = _header(task, cell, seeds)
    batch = (
        ExperimentBatch.open(path)
        if path.exists()
        else ExperimentBatch.create(path, header)
    )
    args = argparse.Namespace(
        fidelity="L0",
        epochs=1,
        batch_limit=0,
        batch_size=32,
        param_budget=50_000,
        device=device,
        backend="auto",
    )
    jobs = [Job(cell, _schedule(args, task, seed), threads=1) for seed in seeds]
    try:
        rows = execute_jobs(batch, jobs, workers=1, timeout_for=lambda _job: timeout_s)
    finally:
        batch.close()
    by_status: dict[str, int] = {}
    for row in rows:
        by_status[row.status] = by_status.get(row.status, 0) + 1
    spread = ", ".join(f"{name}={count}" for name, count in sorted(by_status.items()))
    print(f"{task}: {len(rows)} row(s) ({spread}) at {batch.version[:12]}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument(
        "--out", type=Path, default=Path("results/plan/todo158_cell_plan.json")
    )
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--timeout-s", type=float, default=300.0)
    args = parser.parse_args()

    plan = build_plan(scan_batches(args.results_dir))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _write_per_task(plan, args.out)
    cell = _conv_cell(plan)

    version = current_code_version()
    seeds_by_task = _conv_rows(coverage_entries(scan_batches(args.results_dir)))
    for task, seeds in sorted(seeds_by_task.items()):
        missing = sorted({0, 1} - seeds)
        if missing:
            _measure(
                task,
                cell,
                missing,
                results_dir=args.results_dir,
                device=args.device,
                timeout_s=args.timeout_s,
            )

    snapshots = scan_batches(args.results_dir)
    coverage = coverage_gate(coverage_entries(snapshots))
    digital = digital_gate(snapshots, version)
    print(json.dumps({"coverage": coverage, "digital": digital}, indent=2))
    return 0 if coverage["passed"] and digital["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
