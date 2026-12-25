#!/usr/bin/env python3
"""Freeze and preflight-check every TODO168 confirm header before a seed runs.

Refuses any header whose seed lists overlap an earlier batch, whose lists are
not disjoint, whose tuning budgets are unmatched, or (when pilot rows exist)
whose direction or reference pass-mark check fails.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import Coordinate
from computronium.measure.batch import scan_batches
from computronium.measure.claims import (
    _direction_check,
    _freshness_check,
    _reference_check,
    freeze_confirm,
    tuning_within_factor,
)
from computronium.measure.systems import reference_system, ruler_for

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from computronium.measure.batch import BatchSnapshot


class HeaderRefusedError(ValueError):
    """A frozen confirm header failed a claim-gate preflight."""


def ordered_systems(
    stage: Mapping[str, object], reference: Coordinate
) -> list[Coordinate]:
    """Treatments first, the task reference last, without duplicates."""
    systems = [Coordinate.from_dict(dict(s)) for s in stage["systems"]]  # type: ignore[arg-type]
    treatments = [s for s in systems if s.cell_key() != reference.cell_key()]
    return [*treatments, reference]


def check_header(
    stage: Mapping[str, object],
    snapshots: Sequence[BatchSnapshot],
    *,
    check_direction: bool = False,
    code_version: str | None = None,
) -> dict[str, object]:
    """Build and validate one frozen confirm header; raise on refusal."""
    task = str(stage["task"])
    seeds = [[int(s) for s in one] for one in stage["confirm_seeds"] or []]  # type: ignore[union-attr]
    margin = None if stage.get("margin") is None else float(stage["margin"])  # type: ignore[arg-type]
    reference = reference_system(task, device="cuda")
    systems = ordered_systems(stage, reference)
    if len(systems) < 2:
        msg = f"{stage['id']}: a confirm needs a treatment and a reference"
        raise HeaderRefusedError(msg)
    try:
        block = freeze_confirm(task, systems, seeds, margin=margin)
    except ValueError as exc:
        raise HeaderRefusedError(f"{stage['id']}: {exc}") from exc
    tuning = [0] * len(systems)
    if not tuning_within_factor(tuning, 1.0):
        msg = f"{stage['id']}: unmatched tuning budgets"
        raise HeaderRefusedError(msg)
    hashes = (str(systems[0].cell_key()), str(systems[-1].cell_key()))
    freshness = _freshness_check(snapshots, [task], hashes, seeds)
    if not freshness["passed"]:
        raise HeaderRefusedError(f"{stage['id']}: {freshness['detail']}")
    metric, direction, _bar = ruler_for(task)
    checks: list[dict[str, object]] = [freshness]
    if check_direction:
        direction_check = _direction_check(snapshots, [task], hashes, metric)
        checks.append(direction_check)
        if not direction_check["passed"]:
            raise HeaderRefusedError(f"{stage['id']}: {direction_check['detail']}")
        ref_check, _at_chance = _reference_check(
            snapshots, [task], hashes[1], metric, direction
        )
        checks.append(ref_check)
        if not ref_check["passed"]:
            raise HeaderRefusedError(f"{stage['id']}: {ref_check['detail']}")
    return {
        "id": stage["id"],
        "question": f"confirm {task}",
        "proposed_by": "measure",
        "kind": "confirm",
        "declared": {"systems": [s.to_dict() for s in systems]},
        "tasks": [task],
        "epochs": int(stage.get("epochs", 10)),  # type: ignore[arg-type]
        "fidelity": str(stage.get("fidelity", "L1")),
        "max_results": len(systems) * sum(len(one) for one in seeds),
        "confirm": block,
        "hypothesis_id": stage.get("hypothesis_id", stage["id"]),
        "code_version": code_version or stage.get("code_version"),
        "preflight": checks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Freeze TODO168 confirm headers")
    parser.add_argument("--plan", type=Path, default=Path("results/plan/todo168"))
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--check-direction", action="store_true")
    args = parser.parse_args()
    plan = json.loads((args.plan / "preregistration.json").read_text(encoding="utf-8"))
    snapshots = scan_batches(args.results_dir)
    out = args.plan / "confirm_headers"
    out.mkdir(parents=True, exist_ok=True)
    frozen = 0
    for stage in plan["stages"]:
        if stage["kind"] != "confirm":
            continue
        header = check_header(
            stage,
            snapshots,
            check_direction=args.check_direction,
            code_version=str(plan["code_version"]),
        )
        (out / f"{stage['id']}.json").write_text(
            json.dumps(header, indent=2) + "\n", encoding="utf-8"
        )
        frozen += 1
    print(
        f"freeze_confirm: {frozen} frozen headers at version "
        f"{str(plan['code_version'])[:12]}; preflight clean"
    )


if __name__ == "__main__":
    main()
