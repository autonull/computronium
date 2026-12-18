"""The TODO158 pass-3 family audit plan: one cheapest representative per family.

For each declared task family, pick the cheapest representative (declared cheap
cost class first, then the cheapest measured L0 1-epoch reference walltime at
the frozen version). For each representative, pick the best stored L1 1-epoch legal
digital treatment from the TODO156 search at the same batch/param box, and write
one systems file per task for the L0 1-epoch matched-box comparison.

The reference row measured at the frozen version is reused, never re-measured:
a representative whose best arm is its own reference needs no new batch (its
frozen L0 reference row is the reading).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from computronium.experiment.registry.task_registry import (  # ruff: ignore[module-import-not-at-top-of-file]
    get_task_registry,
)
from computronium.experiment.schema.coordinate import (  # ruff: ignore[module-import-not-at-top-of-file]
    Coordinate,
)
from computronium.measure.batch import (  # ruff: ignore[module-import-not-at-top-of-file]
    current_code_version,
    scan_batches,
)
from computronium.measure.systems import (  # ruff: ignore[module-import-not-at-top-of-file]
    reference_system,
    refusal_for,
    ruler_for,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.measure.batch import BatchSnapshot

FROZEN = "ec992f95eb57023a62bd591a1421a749cc4e7ef3ef91f1a9114ca5dd286874b5"
BOX = {"fidelity": "L0", "epochs_run": 1, "batch_limit": 0, "batch_size": 32}
PARAM_BUDGET = 50000


def _ratio(task: str, score: float, direction: str) -> float:
    return score if direction == "maximize" else -score


def _primary(row: object, task: str) -> bool:
    metric, _, _ = ruler_for(task)
    return row.metric == metric and row.score() is not None


def _l1_treatments(
    snapshots: Sequence[BatchSnapshot], task: str
) -> list[tuple[float, dict[str, object], dict[str, object], str]]:
    metric, direction, _ = ruler_for(task)
    reference = reference_system(task, device="cpu").to_dict()
    found: list[tuple[float, dict[str, object], dict[str, object], str]] = []
    for snap in snapshots:
        for row in snap.results:
            if row.task != task or row.status != "ok":
                continue
            conditions = row.conditions
            if (
                conditions.get("fidelity") != "L1"
                or row.epochs_run != 1
                or conditions.get("batch_limit") != 0
                or conditions.get("batch_size") != 32
                or conditions.get("param_budget") != PARAM_BUDGET
            ):
                continue
            if row.metric != metric or row.score() is None:
                continue
            system = dict(row.system)
            if system.get("substrate") != "digital":
                continue
            if (
                refusal_for(Coordinate.from_dict(system), task, device="cpu")
                is not None
            ):
                continue
            kind = "reference" if system == reference else "treatment"
            found.append((row.score(), system, conditions, kind))
    found.sort(key=lambda item: _ratio(task, item[0], direction), reverse=True)
    return found


def _frozen_references(
    snapshots: Sequence[BatchSnapshot], version: str
) -> dict[str, list[float]]:
    prices: dict[str, list[float]] = defaultdict(list)
    for snap in snapshots:
        if snap.version != version:
            continue
        for row in snap.results:
            if row.status != "ok" or not _primary(row, row.task):
                continue
            conditions = row.conditions
            if (
                conditions.get("fidelity") != "L0"
                or row.epochs_run != 1
                or conditions.get("batch_limit") != 0
                or conditions.get("batch_size") != 32
                or conditions.get("param_budget") != PARAM_BUDGET
            ):
                continue
            if row.system == reference_system(row.task, device="cpu").to_dict():
                prices[row.task].append(row.walltime_s)
    return prices


def build_plan(
    snapshots: Sequence[BatchSnapshot], version: str = FROZEN
) -> dict[str, object]:
    registry = get_task_registry()
    families: dict[str, list[str]] = defaultdict(list)
    for task in sorted(registry.task_ids()):
        for family in registry.get(task).task_families:
            families[family].append(task)

    prices = _frozen_references(snapshots, version)
    representatives: dict[str, str] = {}
    for family, tasks in sorted(families.items()):
        cheap = [
            task
            for task in tasks
            if str(registry.get(task).cost_class).split(".")[-1] == "cheap"
        ]
        pool = cheap or tasks
        representatives[family] = min(
            pool,
            key=lambda task: (min(prices.get(task, [float("inf")])), task),
        )

    arms: dict[str, dict[str, object]] = {}
    for task in sorted(set(representatives.values())):
        ranked = _l1_treatments(snapshots, task)
        if not ranked:
            arms[task] = {"arm": None}
            continue
        score, system, _, kind = ranked[0]
        arms[task] = {
            "arm": system if kind == "treatment" else None,
            "kind": kind,
            "l1_score": score,
            "delta_vs_reference": 0.0,
            "reference_l1_score": next(
                (s for s, _, _, k in ranked if k == "reference"),
                None,
            ),
        }
    return {
        "version": version,
        "current_code_version": current_code_version(),
        "families": dict(sorted(families.items())),
        "representatives": representatives,
        "arms": arms,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument(
        "--out", type=Path, default=Path("results/plan/todo158_family_audit.json")
    )
    args = parser.parse_args()
    plan = build_plan(scan_batches(args.results_dir))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    tasks_dir = args.out.parent / "family"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    arms = plan["arms"]
    assert isinstance(arms, dict)
    to_run: list[str] = []
    for task, entry in sorted(arms.items()):
        assert isinstance(entry, dict)
        arm = entry.get("arm")
        family = [name for name, rep in plan["representatives"].items() if rep == task]
        if arm is None:
            print(f"{task:24s} {family} reuse reference")
            continue
        (tasks_dir / f"{task}.json").write_text(
            json.dumps({"systems": [arm]}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        to_run.append(task)
        print(f"{task:24s} {family} measure L1 best {entry['l1_score']:.3f}")
    print(f"tasks to measure: {len(to_run)} ({','.join(to_run)})")


if __name__ == "__main__":
    main()
