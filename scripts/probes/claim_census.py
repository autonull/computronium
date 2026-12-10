"""Claim census: rank the corpus's legal L2 cells by headroom (TODO115 P4).

A claim candidate is a measured ladder at L2 with at least five seeds, one
declared knob and more than one rung value. The census reads every corpus
store, keeps the cells the declared space accepts, drops plateaus and
undeclared knobs, and ranks what remains by ``val_acc - bar``. It writes the
next candidate's box so the fidelity pilot can run it without a hand copy.

Run::

    uv run python scripts/probes/claim_census.py
    uv run python scripts/probes/claim_census.py --out results/todo115/claim_census.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from computronium.experiment.evidence.corpus import default_store_paths
from computronium.experiment.execution.claim_box import AXIS_NAMES, box_from_record
from computronium.experiment.sec_loop import _is_legal
from computronium.experiment.sec_pilot import task_families

from computronium.experiment.evidence.store import RecordStore, StoreConfig
from computronium.experiment.registry.task_registry import (
    TaskRegistry,
    primary_pass_bar,
)
from computronium.experiment.schema.axis import StructuralAxis, get_axis_spec
from computronium.experiment.schema.coordinate import Coordinate
from computronium.experiment.schema.seed_registries import seed_all_registries

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
OUT_PATH: Final = ROOT / "results" / "todo115" / "claim_census.json"
MIN_SEEDS: Final = 5
GROUP_FIELDS: Final = (
    "credit",
    "substrate",
    "geometry",
    "dynamics",
    "plasticity",
    "update",
)


@dataclass(frozen=True, slots=True)
class Cell:
    """One stored L2 measurement, with the fields the census ranks."""

    store: str
    record: Any
    legal: bool
    refusal: str | None
    val_acc: float | None
    bar: float | None
    seeds: int


def _bar_for(record: Any) -> float | None:
    declared = record.payload.get("pass_bar")
    if isinstance(declared, dict) and declared.get("value") is not None:
        return float(declared["value"])
    bar = primary_pass_bar(TaskRegistry().get(record.schedule.task_id))
    return None if bar is None else float(bar.value)


def _seeds(record: Any) -> int:
    return int(record.schedule.n_seeds)


def _read_store(path: Path) -> list[Cell]:
    cells: list[Cell] = []
    with RecordStore(StoreConfig(path=path, read_only=True)) as store:
        for record in store.query_records(fidelity="L2"):
            payload = record.payload
            if payload.get("status") not in {"evaluated", "measured"}:
                continue
            val = payload.get("val_acc")
            coordinate = Coordinate(
                substrate=record.substrate,
                geometry=record.geometry,
                dynamics=record.dynamics,
                plasticity=record.plasticity,
                credit=record.credit,
                update=record.update,
                params=dict(record.params),
            )
            legal, refusal = _is_legal(coordinate, record.schedule.task_id)
            cells.append(
                Cell(
                    store=path.name,
                    record=record,
                    legal=legal,
                    refusal=refusal,
                    val_acc=None if val is None else float(val),
                    bar=_bar_for(record),
                    seeds=_seeds(record),
                )
            )
    return cells


def _declared_knob(record: Any, key: str) -> bool:
    axis, _, name = key.partition(".")
    if axis not in AXIS_NAMES:
        return False
    primitive = getattr(record, axis)
    spec = get_axis_spec(StructuralAxis(axis), primitive)
    return spec is not None and name in spec.accepted_params


def _group_key(cell: Cell) -> tuple[Any, ...]:
    record = cell.record
    schedule = record.schedule
    return (
        *(getattr(record, field) for field in GROUP_FIELDS),
        schedule.task_id,
        schedule.fidelity,
        schedule.epochs,
        schedule.batch_limit,
        schedule.batch_size,
        schedule.param_budget,
    )


def _rung_value(record: Any, knob: str) -> Any:
    return record.params.get(knob)


def _acc(cell: Cell) -> float:
    assert cell.val_acc is not None
    return cell.val_acc


def _ladder_cells(group: list[Cell]) -> list[dict[str, Any]]:
    """One legal L2 ladder's rungs: its varied knob and each measured value."""
    measured = [cell for cell in group if cell.legal and cell.val_acc is not None]
    if not measured:
        return []
    seeds = max(cell.seeds for cell in measured)
    if seeds < MIN_SEEDS:
        return []
    keys = {
        key
        for cell in measured
        for key in cell.record.params
        if _declared_knob(cell.record, key)
    }
    varied = {
        key
        for key in keys
        if len({
            json.dumps(_rung_value(cell.record, key), sort_keys=True)
            for cell in measured
        })
        > 1
    }
    if not varied:
        return []
    if len(varied) > 1:
        return []
    knob = next(iter(varied))
    values = [_acc(cell) for cell in measured]
    if len({round(value, 12) for value in values}) == 1:
        return []
    bar = next((cell.bar for cell in measured if cell.bar is not None), None)
    if bar is None:
        return []
    counts = Counter(
        json.dumps(_rung_value(cell.record, knob), sort_keys=True) for cell in measured
    )
    control_value = json.loads(counts.most_common(1)[0][0])
    task = str(measured[0].record.schedule.task_id)
    families = task_families(task)
    return [
        {
            "credit": cell.record.credit,
            "task": task,
            "families": list(families),
            "family": families[0] if families else "undeclared",
            "knob": knob,
            "n": seeds,
            "value": _rung_value(cell.record, knob),
            "val_acc": cell.val_acc,
            "seed": int(cell.record.schedule.seed),
            "control_value": control_value,
            "bar": bar,
            "headroom": _acc(cell) - bar,
            "box": box_from_record(cell.record),
            "store": cell.store,
            "rungs": len(measured),
        }
        for cell in measured
    ]


def _census(paths: tuple[Path, ...]) -> dict[str, Any]:
    cells: list[Cell] = []
    unreadable: dict[str, str] = {}
    for path in paths:
        try:
            cells.extend(_read_store(path))
        except Exception as exc:  # ruff: ignore[blind-except] - one store, never the census
            unreadable[path.name] = f"{type(exc).__name__}: {exc}"
    groups: dict[tuple[Any, ...], list[Cell]] = defaultdict(list)
    for cell in cells:
        groups[_group_key(cell)].append(cell)
    rows = [row for group in groups.values() for row in _ladder_cells(group)]
    breadth: dict[str, set[str]] = defaultdict(set)
    for cell in cells:
        if cell.legal and cell.val_acc is not None:
            families = task_families(str(cell.record.schedule.task_id))
            breadth[cell.record.credit].update(
                families or (str(cell.record.schedule.task_id),)
            )
    for row in rows:
        row["credit_families"] = sorted(breadth.get(row["credit"], set()))
        row["mechanism_readable"] = row["credit"] != "gradient" and row[
            "knob"
        ].partition(".")[0] in {"credit", "update", "dynamics"}
    rows.sort(key=lambda row: row["headroom"], reverse=True)
    candidates = [
        row
        for row in rows
        if row["value"] is not None and row["value"] != row["control_value"]
    ]
    mechanism = [
        row
        for row in candidates
        if row["mechanism_readable"] and len(row["credit_families"]) >= 2
    ]
    next_candidate = (
        mechanism[0] if mechanism else (candidates[0] if candidates else None)
    )
    if next_candidate is not None and not mechanism:
        next_candidate = {
            **next_candidate,
            "candidate_status": (
                "capacity-only: the corpus has no L2 ladder whose knob is a "
                "credit/update/dynamics mechanism; the next claim needs a new "
                "L2 cell, not another run of this box"
            ),
        }
    return {
        "ruler": "L2, legal, n>=5, one declared varied knob, val_acc varied",
        "stores": [path.name for path in paths],
        "unreadable": unreadable,
        "records": len(cells),
        "cells": rows,
        "next_candidate": next_candidate,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--store", type=Path, nargs="*")
    args = parser.parse_args(argv)
    seed_all_registries()
    paths = tuple(args.store) if args.store else default_store_paths(args.root)
    payload = _census(paths)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    candidate = payload["next_candidate"]
    print(
        f"census: {len(payload['cells'])} legal cells from "
        f"{payload['records']} L2 records; wrote {args.out}"
    )
    if candidate is not None:
        print(
            f"next: {candidate['credit']} {candidate['task']} "
            f"{candidate['knob']}={candidate['value']} "
            f"headroom={candidate['headroom']:+.4f} "
            f"mechanism={candidate['mechanism_readable']}"
        )
        if candidate.get("candidate_status"):
            print(candidate["candidate_status"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
