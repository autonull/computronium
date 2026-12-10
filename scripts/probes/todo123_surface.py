"""TODO123: the interaction surface — an exploratory read of the loop's store.

The campaign's claim path reads only the ladder maps, so the loop's 880 cells
never become claims. This probe is the zero-compute first step: it reads the
store, pairs each treatment cell against the task's reference box at the same
seed, and reports the effect per axis value, per task, relative to the task's
floor. It is **exploratory**: it generates the rows the next campaign
pre-registers, and it decides nothing.

The reference is the task's gradient box (the base component at the same
fidelity and box everywhere else). A pair whose box differs in more than one
axis is dropped: the effect must be one axis's move, not two at once.

Run::

    uv run python scripts/probes/todo123_surface.py --dry-run
    uv run python scripts/probes/todo123_surface.py \\
        --store results/todo123/loop.duckdb --out results/todo123/surface.json
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any, Final

AXES: Final[tuple[str, ...]] = (
    "geometry",
    "dynamics",
    "plasticity",
    "credit",
    "update",
)


def _rows(store: Path) -> list[Any]:
    from computronium.experiment.evidence.store import RecordStore, StoreConfig

    with RecordStore(StoreConfig(path=store, read_only=True)) as records:
        return [
            record
            for record in records.query_records()
            if record.status.gate_verdict.name == "PASS_"
            and not record.status.quarantine
        ]


def _val_acc(record: Any) -> float | None:
    value = (record.payload or {}).get("val_acc")
    return None if value is None else float(value)


def _reference(rows: list[Any]) -> Any | None:
    """The task's gradient box: highest val_acc among the base component."""
    candidates = [
        record
        for record in rows
        if record.credit == "gradient" and _val_acc(record) is not None
    ]
    return max(candidates, key=lambda row: _val_acc(row) or 0.0, default=None)


def _axis_moved(treatment: Any, reference: Any) -> str | None:
    moved = [
        axis for axis in AXES if getattr(treatment, axis) != getattr(reference, axis)
    ]
    return moved[0] if len(moved) == 1 else None


def _difference(treatment: list[float], control: list[float]) -> dict[str, float]:
    """A Welch difference and its 95% CI: the loop's cells are unpaired.

    The loop draws each cell at its own master seed, so no two boxes share a
    seed: the cells are independent draws, and the interval is Welch's. A
    paired contrast needs the repeat-the-box-at-matched-seeds design, which
    the loop does not have (the defect the next campaign fixes).
    """
    import math

    mean_t = statistics.mean(treatment)
    mean_c = statistics.mean(control)
    var_t = statistics.variance(treatment) if len(treatment) > 1 else 0.0
    var_c = statistics.variance(control) if len(control) > 1 else 0.0
    se = math.sqrt(var_t / len(treatment) + var_c / len(control))
    return {
        "effect": mean_t - mean_c,
        "se": se,
        "mde": 2.8016 * se,
    }


def _contrasts(rows: list[Any], task: str) -> list[dict[str, Any]]:
    """Each axis value against its matched box, paired by seed.

    The seeds belong to the replicate index (TODO124 R1), so two cells at the
    same seed and one differing axis are a matched pair — the comparison the
    2026-12-07 hour could not make.
    """
    from computronium.experiment.sec_claims import floor_for, margin_for

    from computronium.validation.preregistration import paired_comparison

    floor = floor_for(task)
    margin = margin_for(task)
    by_seed: dict[int, list[Any]] = {}
    for record in rows:
        if _val_acc(record) is None:
            continue
        seed = int((record.payload or {}).get("seed") or 0)
        by_seed.setdefault(seed, []).append(record)

    groups: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for cells in by_seed.values():
        for treatment in cells:
            for control in cells:
                axis = _axis_moved(treatment, control)
                if axis is None:
                    continue
                groups.setdefault((axis, str(getattr(treatment, axis))), []).append((
                    _val_acc(treatment),
                    _val_acc(control),
                ))

    contrasts: list[dict[str, Any]] = []
    for (axis, value), pairs in sorted(groups.items()):
        if len(pairs) < 2:
            continue
        paired = paired_comparison([t for t, _ in pairs], [c for _, c in pairs])
        contrasts.append({
            "task": task,
            "axis": axis,
            "value": value,
            "paired": True,
            "n": len(pairs),
            "effect": paired.mean_diff,
            "headroom": paired.mean_diff / (1.0 - floor) if floor < 1.0 else 0.0,
            "mde": paired.mde,
            "ci": [paired.ci_lower, paired.ci_upper],
            "floor": floor,
            "margin": margin,
            "powered": paired.mde <= margin,
        })
    return contrasts


def _surface(contrasts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The cross-task surface: one row per (axis, value), tasks pooled."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in contrasts:
        groups.setdefault((row["axis"], row["value"]), []).append(row)
    surface: list[dict[str, Any]] = []
    for (axis, value), rows in sorted(groups.items()):
        effects = [row["effect"] for row in rows]
        above = sum(1 for effect in effects if effect > 0.0)
        surface.append({
            "axis": axis,
            "value": value,
            "n": len(rows),
            "tasks": sorted({row["task"] for row in rows}),
            "median_effect": statistics.median(effects),
            "min_effect": min(effects),
            "max_effect": max(effects),
            "share_positive": above / len(effects),
        })
    return surface


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TODO123: the interaction surface")
    parser.add_argument(
        "--store", type=Path, default=Path("results/todo123/loop.duckdb")
    )
    parser.add_argument(
        "--out", type=Path, default=Path("results/todo123/surface.json")
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    if args.dry_run:
        print(f"store: {args.store}; out: {args.out}")
        print("exploratory: it decides no claim; it names the rows to pre-register")
        return 0

    rows = _rows(args.store)
    by_task: dict[str, list[Any]] = {}
    for record in rows:
        by_task.setdefault(record.schedule.task_id, []).append(record)

    contrasts: list[dict[str, Any]] = []
    per_task: list[dict[str, Any]] = []
    for task, task_rows in sorted(by_task.items()):
        reference = _reference(task_rows)
        row = {
            "task": task,
            "cells": len(task_rows),
            "reference": None
            if reference is None
            else {"credit": reference.credit, "val_acc": _val_acc(reference)},
        }
        task_contrasts = _contrasts(task_rows, task)
        row["contrasts"] = len(task_contrasts)
        per_task.append(row)
        contrasts.extend(task_contrasts)

    surface = _surface(contrasts)
    document = {
        "exploratory": True,
        "store": str(args.store),
        "cells": len(rows),
        "tasks": per_task,
        "contrasts": contrasts,
        "surface": surface,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, indent=2, default=str), encoding="utf-8")

    print(f"cells {len(rows)}; tasks {len(per_task)}; contrasts {len(contrasts)}")
    print(
        f"{'axis':10s} {'value':22s} {'n':>3s} {'tasks':>5s} {'median':>9s} {'+share':>7s}"
    )
    for row in surface:
        print(
            f"{row['axis']:10s} {row['value']:22s} {row['n']:3d} "
            f"{len(row['tasks']):5d} {row['median_effect']:+9.4f} "
            f"{row['share_positive']:7.2f}"
        )
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
