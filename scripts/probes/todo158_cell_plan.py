"""The pass-2 current-code cell plan for the active digital primitives (TODO158).

For every active digital axis value, pick the cheapest stored legal digital
cell that carries it; deduplicate the picks by ``(task, cell_key)``. Values no
stored cell carries (the two new estimator credits, for example) join the
companion repair on ``digits``. The output is one JSON plan plus one bare
systems file per task, ready for ``comp measure --systems ... --task ...``.

The plan is data, so it lands under ``results/plan``; this script is the recipe
that regenerates it from the registry and the stored coverage census.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from computronium.experiment.schema.coordinate import DEFAULT_AXES  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.measure.batch import (  # ruff: ignore[module-import-not-at-top-of-file]
    current_code_version,
    scan_batches,
)
from computronium.measure.report import coverage_entries  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.measure.systems import companion_systems  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.primitives.population import active_digital_values  # ruff: ignore[module-import-not-at-top-of-file]

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.measure.batch import BatchSnapshot


def _value_key(axis: str, value: str) -> tuple[str, str]:
    return (axis, value)


def _entry_values(entry: Mapping[str, object]) -> set[tuple[str, str]]:
    system = entry.get("system")
    if not isinstance(system, Mapping):
        return set()
    return {_value_key(axis, str(system.get(axis))) for axis in DEFAULT_AXES}


def _is_digital_cell(entry: Mapping[str, object]) -> bool:
    system = entry.get("system")
    return isinstance(system, Mapping) and str(system.get("substrate")) == "digital"


def _price(entry: Mapping[str, object]) -> float:
    price = entry.get("price_s")
    return float(price) if isinstance(price, int | float) else float("inf")


def _cheapest_per_value(
    entries: Sequence[Mapping[str, object]], wanted: set[tuple[str, str]]
) -> dict[tuple[str, str], Mapping[str, object]]:
    chosen: dict[tuple[str, str], Mapping[str, object]] = {}
    for entry in entries:
        if not entry.get("legal") or not _is_digital_cell(entry):
            continue
        for value in _entry_values(entry) & wanted:
            held = chosen.get(value)
            if held is None or (_price(entry), str(entry.get("task"))) < (
                _price(held),
                str(held.get("task")),
            ):
                chosen[value] = entry
    return chosen


def _companions(
    missing: set[tuple[str, str]],
) -> dict[tuple[str, str], Mapping[str, object]]:
    if not missing:
        return {}
    repairs = companion_systems("digits", targets=sorted(missing), device="cpu")
    found: dict[tuple[str, str], Mapping[str, object]] = {}
    for coordinate in repairs:
        entry: dict[str, object] = {
            "task": "digits",
            "system_hash": coordinate.cell_key(),
            "system": coordinate.to_dict(),
            "price_s": None,
        }
        for axis in DEFAULT_AXES:
            value = _value_key(axis, str(getattr(coordinate, axis)))
            if value in missing and value not in found:
                found[value] = entry
    return found


def build_plan(snapshots: Sequence[BatchSnapshot]) -> dict[str, object]:
    """The deduplicated cell plan covering every active digital primitive."""
    wanted = set(active_digital_values())
    entries = coverage_entries(list(snapshots))
    chosen = _cheapest_per_value(entries, wanted)
    missing = wanted - set(chosen)
    chosen.update(_companions(missing))

    jobs: dict[tuple[str, str], dict[str, object]] = {}
    for value in sorted(wanted):
        entry = chosen.get(value)
        if entry is None:
            continue
        task = str(entry["task"])
        system = entry["system"]
        assert isinstance(system, Mapping)
        cell_key = str(entry["system_hash"])
        job = jobs.setdefault(
            (task, cell_key),
            {
                "task": task,
                "cell_key": cell_key,
                "system": dict(system),
                "primitives": [],
                "price_s": entry.get("price_s"),
            },
        )
        job["primitives"].append(f"{value[0]}.{value[1]}")
    covered = {
        value for entry in chosen.values() for value in _entry_values(entry) & wanted
    }
    return {
        "version": current_code_version(),
        "active": len(wanted),
        "covered": len(covered),
        "missing": sorted(f"{axis}.{name}" for axis, name in wanted - covered),
        "unique_cells": len(jobs),
        "cells": [jobs[key] for key in sorted(jobs)],
    }


def _write_per_task(plan: Mapping[str, object], out: Path) -> list[str]:
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    cells = plan["cells"]
    assert isinstance(cells, list)
    for cell in cells:
        assert isinstance(cell, dict)
        grouped[str(cell["task"])].append(cell["system"])
    tasks_dir = out.parent / "tasks"
    tasks_dir.mkdir(parents=True, exist_ok=True)
    for stale in tasks_dir.glob("*.json"):
        stale.unlink()
    written: list[str] = []
    for task, systems in sorted(grouped.items()):
        path = tasks_dir / f"{task}.json"
        path.write_text(
            json.dumps({"systems": systems}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        written.append(task)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument(
        "--out", type=Path, default=Path("results/plan/todo158_cell_plan.json")
    )
    args = parser.parse_args()
    plan = build_plan(scan_batches(args.results_dir))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    tasks = _write_per_task(plan, args.out)
    print(
        f"active {plan['active']}, covered {plan['covered']}, "
        f"unique cells {plan['unique_cells']}, tasks {len(tasks)}"
    )
    missing = plan["missing"]
    if isinstance(missing, list) and missing:
        print("missing: " + ", ".join(missing))


if __name__ == "__main__":
    main()
