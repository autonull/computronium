"""Rung 0 for every declared primitive, and one L0 cell per family (TODO118 P1/P2).

Rung 0 is composition plus one dry step, no cell: every declared primitive
gets a row — ``composed``, ``defective`` (the law is unwired, with the reason)
or ``refused`` (the space's rule). A census gap is a declared refusal, not a
crash, so its row carries the census's own rule.

One L0 cell per family (``--family``) is the data-dependent layer: the family's
declared base box at 1 epoch, 1 seed, batch limit 1. It catches shape, dtype
and memory defects at the family's real data, and spends at most one cell per
family.

Exit codes: 0 no defective or crashed row, 1 a defective, crashed or
census-disagreeing row.

    uv run python scripts/probes/primitive_health.py --rung0-only --device cuda
    uv run python scripts/probes/primitive_health.py \\
        --family vision --family graph --family sequence --device cuda
    uv run python scripts/probes/primitive_health.py --axis dynamics --device cpu
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from computronium.experiment.execution.primitive_census import (
    PrimitiveAnswer,
    primitive_answers,
)
from computronium.experiment.sec_ladder import LADDER_SEED, _run_point, rung_zero
from computronium.experiment.sec_loop import _box_summary, screen_coordinate
from computronium.experiment.sec_pilot import BASE_BOXES, base_schedule

from computronium.experiment.kernel.evaluate import evaluate_cell

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
OUT_DIR: Final = ROOT / "results" / "todo118"


def _out_path(families: tuple[str, ...]) -> Path:
    """The artifact's path: the family cells never replace the census.

    The done criteria run the census and then the six family cells. One path
    would let the second run write six family rows over the 75 census rows and
    delete the P1 evidence from the artifact the plan cites.
    """
    name = "family_health.json" if families else "primitive_health.json"
    return OUT_DIR / name


def _coordinate(answer: PrimitiveAnswer) -> Any:
    """The answer's cell: its family base box with its own primitive selected."""
    if answer.family is None:
        msg = f"{answer.axis} {answer.primitive}: no declaring family"
        raise ValueError(msg)
    base = BASE_BOXES[answer.family]
    return screen_coordinate(
        {**dict(base.base_coordinate or {}), answer.axis: answer.primitive},
        answer.axis,
        answer.primitive,
    )


def _schedule(task: str, device: str) -> Any:
    base = base_schedule(task, device)
    if base is None:
        msg = f"{task}: declares no base schedule"
        raise ValueError(msg)
    return replace(
        base,
        fidelity="L0",
        epochs=1,
        seed=0,
        n_seeds=1,
        batch_limit=1,
    )


def _row(
    *,
    axis: str,
    primitive: str,
    family: str | None,
    task: str | None,
    status: str,
    walltime_s: float | None,
    reason: str | None,
    rung: int,
    val_acc: float | None = None,
    source: str = "rung0",
) -> dict[str, Any]:
    return {
        "axis": axis,
        "primitive": primitive,
        "family": family,
        "task": task,
        "status": status,
        "val_acc": val_acc,
        "walltime_s": walltime_s,
        "reason": reason,
        "rung": rung,
        "source": source,
    }


def _health(
    answer: PrimitiveAnswer, device: str, *, rung0_only: bool = False
) -> dict[str, Any]:
    """Rung 0, then (unless asked) one L0 cell: composed, defective or refused."""
    if not answer.composed:
        return _row(
            axis=answer.axis,
            primitive=answer.primitive,
            family=answer.family,
            task=answer.task,
            status="refused",
            walltime_s=0.0,
            reason=answer.reason,
            rung=0,
            source="census",
        )
    coordinate = _coordinate(answer)
    if answer.task is None:
        msg = f"{answer.axis} {answer.primitive}: no declaring task"
        raise ValueError(msg)
    schedule = _schedule(answer.task, device)
    zero = rung_zero(_box_summary(coordinate, schedule), device=device)
    if rung0_only or zero.status != "composed":
        return _row(
            axis=answer.axis,
            primitive=answer.primitive,
            family=answer.family,
            task=answer.task,
            status=zero.status,
            walltime_s=zero.walltime_s,
            reason=zero.reason,
            rung=0,
            source="rung0" if zero.status != "composed" else "rung0-composed",
        )
    rung = _run_point(evaluate_cell, coordinate, schedule, 1.0, 1.0, LADDER_SEED)
    return _row(
        axis=answer.axis,
        primitive=answer.primitive,
        family=answer.family,
        task=answer.task,
        status=rung.status,
        walltime_s=rung.walltime_s,
        reason=rung.reason,
        rung=1,
        val_acc=rung.val_acc,
    )


def _answers(
    only: tuple[str, ...],
    primitive: str | None,
    families: tuple[str, ...],
    *,
    any_family: bool = False,
) -> Iterable[PrimitiveAnswer]:
    """The census answers the filters select.

    ``families`` keeps an answer whose first legal family is requested, or
    (``any_family``) whose legal families include a requested one.
    """
    for answer in primitive_answers():
        if only and answer.axis not in only:
            continue
        if primitive is not None and answer.primitive != primitive:
            continue
        if families:
            declared = answer.families if any_family else (answer.family,)
            if not any(family in declared for family in families):
                continue
        yield answer


def _family_base(family: str, device: str) -> dict[str, Any]:
    """One L0 cell at the family's declared base box, no varied primitive."""
    base = BASE_BOXES[family]
    coordinate = screen_coordinate(
        dict(base.base_coordinate or {}), "", "", task_id=base.task_id
    )
    schedule = _schedule(base.task_id, device)
    zero = rung_zero(_box_summary(coordinate, schedule), device=device)
    if zero.status != "composed":
        return _row(
            axis="",
            primitive="base",
            family=family,
            task=base.task_id,
            status=zero.status,
            walltime_s=zero.walltime_s,
            reason=zero.reason,
            rung=0,
            source="rung0",
        )
    rung = _run_point(evaluate_cell, coordinate, schedule, 1.0, 1.0, LADDER_SEED)
    return _row(
        axis="",
        primitive="base",
        family=family,
        task=base.task_id,
        status=rung.status,
        walltime_s=rung.walltime_s,
        reason=rung.reason,
        rung=1,
        val_acc=rung.val_acc,
    )


def _print(row: Mapping[str, Any]) -> None:
    label = row["family"] or "-"
    print(
        f"  {row['status']} val_acc={row['val_acc']} "
        f"({row['walltime_s'] or 0.0:.1f} s) [{label}] {row['reason'] or ''}",
        flush=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", action="append", default=[], help="Axis to sweep")
    parser.add_argument("--primitive", default=None, help="One primitive to sweep")
    parser.add_argument(
        "--family",
        action="append",
        default=[],
        help="One L0 cell per family base box",
    )
    parser.add_argument(
        "--rung0-only",
        action="store_true",
        help="Rung 0 for every primitive; spend no cell",
    )
    parser.add_argument("--device", default="auto", help="Cell device")
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Artifact path (default: one per mode)",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    families = tuple(dict.fromkeys(args.family))
    out = args.out or _out_path(families)
    family_work: tuple[str, ...] = ()
    if families and args.primitive is not None:
        answers = tuple(
            _answers(
                tuple(args.only),
                args.primitive,
                families,
                any_family=True,
            )
        )
    elif families:
        answers = ()
        family_work = families
    else:
        answers = tuple(_answers(tuple(args.only), args.primitive, ()))
    if args.dry_run:
        for family in family_work:
            print(f"base        {family}")
        for answer in answers:
            print(f"{answer.axis:10} {answer.primitive:28} {answer.family}")
        return 0
    started = time.monotonic()
    rows: list[dict[str, Any]] = []
    for family in family_work:
        print(f"family {family}", flush=True)
        row = _family_base(family, args.device)
        rows.append(row)
        _print(row)
    for answer in answers:
        print(f"sweep {answer.axis} {answer.primitive}", flush=True)
        row = _health(answer, args.device, rung0_only=args.rung0_only)
        rows.append(row)
        _print(row)
    crashed = [row for row in rows if row["status"] == "crashed"]
    defective = [row for row in rows if row["status"] == "defective"]
    refused = [row for row in rows if row["status"] == "refused"]
    disagreements = [row for row in refused if row["source"] == "rung0"]
    payload = {
        "rows": rows,
        "composed": sum(row["status"] == "composed" for row in rows),
        "measured": sum(row["status"] == "measured" for row in rows),
        "crashed": len(crashed),
        "defective": len(defective),
        "refused": len(refused),
        "census_refused": sum(row["source"] == "census" for row in refused),
        "device": args.device,
        "walltime_s": time.monotonic() - started,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print(
        f"{payload['composed']} composed, {payload['measured']} measured, "
        f"{len(crashed)} crashed, {len(defective)} defective, "
        f"{len(refused)} refused ({payload['census_refused']} census); "
        f"wrote {out}",
        flush=True,
    )
    return 1 if crashed or defective or disagreements else 0


if __name__ == "__main__":
    sys.exit(main())
