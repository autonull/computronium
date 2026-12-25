#!/usr/bin/env python3
"""Generate the TODO167 system JSONs from reference_system + arm.

Never hand-write a coordinate; this script is the single source for the
lead-confirm boxes, the lazy re-measure cells, and the declared cell plan.
"""

from __future__ import annotations

import json
from pathlib import Path

from computronium.experiment.schema.coordinate import Coordinate
from computronium.measure.systems import (
    arm,
    reference_system,
    refusal_for,
)

PANEL_TASKS = [
    "mnist",
    "digits",
    "pubmed",
    "proteins",
    "breast_cancer",
    "wine",
    "xor",
    "char_ngram",
    "copy_task",
    "spiral",
    "pendulum_state",
    "split_mnist",
]

# The 10 `dynamics=lazy` cells the TODO166 report left `unattributed`.
LAZY_CELLS: dict[str, str] = {
    "acrobot": "homeostatic",
    "cifar10": "gradient",
    "fashion_mnist": "gradient",
    "kmnist": "gradient",
    "memristor_simulation": "gradient",
    "mnist": "gradient",
    "optical_mnist_sim": "gradient",
    "pendulum": "homeostatic",
    "sequential_mnist": "gradient",
    "spiking_mnist": "gradient",
}

# Lead confirms: (id, task, axis, value, n_max_per_list, margin, metric)
LEAD_CONFIRMS: tuple[tuple[str, str, str, str, int, float, str], ...] = (
    ("H5a", "copy_task", "geometry", "recurrent", 50, 0.01, "val_acc"),
    ("H5b", "char_ngram", "geometry", "attention", 5, 1.35, "val_ppl"),
    ("H6a", "char_ngram", "plasticity", "closed_form_ridge", 5, 1.35, "val_ppl"),
)


def _system_to_dict(system: Coordinate) -> dict[str, object]:
    return {
        "update": system.update,
        "credit": system.credit,
        "substrate": system.substrate,
        "dynamics": system.dynamics,
        "geometry": system.geometry,
        "plasticity": system.plasticity,
        "params": system.params,
    }


def _write_systems(
    path: Path, systems: list[Coordinate], task: str | None = None
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, object] = {"systems": [_system_to_dict(s) for s in systems]}
    if task:
        data["task"] = task
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"  wrote {len(systems)} system(s) to {path}")


def _legality(systems: list[Coordinate], task: str, label: str) -> list[Coordinate]:
    legal: list[Coordinate] = []
    for system in systems:
        refusal = refusal_for(system, task)
        if refusal is None:
            legal.append(system)
        else:
            print(f"    REFUSED ({label}): {system.cell_key()[:12]} -> {refusal}")
    return legal


def _fresh_seeds(per_list: int, start: int = 3) -> list[list[int]]:
    return [
        list(range(start, start + per_list)),
        list(range(start + per_list, start + 2 * per_list)),
    ]


def generate_lead_confirms(out_dir: Path) -> None:
    for cid, task, axis, value, n_max, margin, _metric in LEAD_CONFIRMS:
        ref = reference_system(task)
        treatment = arm(ref, axis, value)
        legal = _legality([ref, treatment], task, cid)
        if len(legal) != 2:
            raise SystemExit(f"{cid}: expected a legal pair, got {len(legal)}")
        confirm_dir = out_dir / "confirm"
        confirm_dir.mkdir(parents=True, exist_ok=True)
        filename = confirm_dir / f"confirm_{task}_{value}.json"
        _write_systems(filename, legal, task)
        payload = json.loads(filename.read_text(encoding="utf-8"))
        payload["confirm_seeds"] = ";".join(
            ",".join(str(s) for s in one) for one in _fresh_seeds(n_max)
        )
        payload["n_max"] = n_max
        payload["margin"] = margin
        payload["hypothesis_id"] = cid
        filename.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"    {cid} confirm_seeds n_max={n_max} margin={margin}")


def generate_lazy_cells(out_dir: Path) -> None:
    for task, credit in LAZY_CELLS.items():
        ref = reference_system(task)
        lazy = arm(ref, "dynamics", "lazy")
        if lazy.credit != credit:
            lazy = arm(lazy, "credit", credit)
        legal = _legality([lazy], task, f"lazy_{task}")
        if len(legal) != 1:
            raise SystemExit(f"lazy/{task}: refused: {legal}")
        _write_systems(out_dir / f"lazy_{task}.json", legal, task)


def generate_cell_plan(out_dir: Path) -> None:
    cells: list[dict[str, object]] = []

    def _add(task: str, path: Path, kind: str) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in data.get("systems", []):
            cells.append({"task": task, "system": entry, "kind": kind})

    for _cid, task, _axis, value, _n_max, _margin, _metric in LEAD_CONFIRMS:
        _add(
            task,
            out_dir / "confirm" / f"confirm_{task}_{value}.json",
            "confirm",
        )
    for task in LAZY_CELLS:
        _add(task, out_dir / f"lazy_{task}.json", "explore")

    path = out_dir / "cell_plan.json"
    path.write_text(json.dumps({"cells": cells}, indent=2) + "\n", encoding="utf-8")
    print(f"  wrote {len(cells)} declared cells to {path}")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Generate TODO167 system JSONs")
    parser.add_argument("--out", type=Path, default=Path("results/plan/todo167"))
    args = parser.parse_args()
    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Generating TODO167 system JSONs...")
    generate_lead_confirms(out_dir)
    generate_lazy_cells(out_dir)
    generate_cell_plan(out_dir)
    print("Done.")


if __name__ == "__main__":
    main()
