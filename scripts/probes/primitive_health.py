"""One L0 cell per composed primitive: the defect sweep (TODO118 P1).

The census says where a primitive composes; it does not say whether it trains.
This probe spends one L0 cell (1 epoch, 1 seed) on every composed primitive at
its declared family base and records: measured, crashed with the reason, or
refused by the space. The record is the defect list, produced by using the
experiment system rather than by reading its declarations.

Exit codes: 0 every cell measured, 1 at least one defective cell, 2 refused.

    uv run python scripts/probes/primitive_health.py --device cuda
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
from computronium.experiment.kernel.evaluate import evaluate_cell
from computronium.experiment.sec_ladder import LADDER_SEED, _run_point, rung_zero
from computronium.experiment.sec_loop import _box_summary, screen_coordinate
from computronium.experiment.sec_pilot import base_schedule

if TYPE_CHECKING:
    from collections.abc import Iterable

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
OUT_PATH: Final = ROOT / "results" / "todo118" / "primitive_health.json"


def _coordinate(answer: PrimitiveAnswer) -> Any:
    """The answer's cell: its family base box with its own primitive selected."""
    from computronium.experiment.sec_pilot import BASE_BOXES

    if answer.family is None:
        msg = f"{answer.axis} {answer.primitive}: no declaring family"
        raise ValueError(msg)
    base = BASE_BOXES[answer.family]
    return screen_coordinate(
        {**dict(base.base_coordinate or {}), answer.axis: answer.primitive},
        answer.axis,
        answer.primitive,
    )


def _health(
    answer: PrimitiveAnswer, device: str, *, rung0_only: bool = False
) -> dict[str, Any]:
    """Rung 0, then (unless asked) one L0 cell: measured, crashed or refused."""
    coordinate = _coordinate(answer)
    if answer.task is None:
        msg = f"{answer.axis} {answer.primitive}: no declaring task"
        raise ValueError(msg)
    base = base_schedule(answer.task, device)
    if base is None:
        msg = f"{answer.task}: declares no base schedule"
        raise ValueError(msg)
    schedule = replace(
        base,
        fidelity="L0",
        epochs=1,
        seed=0,
        n_seeds=1,
        batch_limit=1,
    )
    zero = rung_zero(_box_summary(coordinate, schedule), device=device)
    if rung0_only:
        return {
            "axis": answer.axis,
            "primitive": answer.primitive,
            "family": answer.family,
            "task": answer.task,
            "status": zero.status,
            "val_acc": None,
            "walltime_s": zero.walltime_s,
            "reason": zero.reason,
            "rung": 0,
        }
    if zero.status != "composed":
        # Rung 0 is composition and one dry step: a box that cannot train
        # is a defect here, before a cell is spent (TODO117 P1).
        return {
            "axis": answer.axis,
            "primitive": answer.primitive,
            "family": answer.family,
            "task": answer.task,
            "status": zero.status,
            "val_acc": None,
            "walltime_s": zero.walltime_s,
            "reason": zero.reason,
            "rung": 0,
        }
    rung = _run_point(evaluate_cell, coordinate, schedule, 1.0, 1.0, LADDER_SEED)
    return {
        "axis": answer.axis,
        "primitive": answer.primitive,
        "family": answer.family,
        "task": answer.task,
        "status": rung.status,
        "val_acc": rung.val_acc,
        "walltime_s": rung.walltime_s,
        "reason": rung.reason,
        "rung": 1,
    }


def _answers(
    only: tuple[str, ...],
    primitive: str | None,
    families: tuple[str, ...],
) -> Iterable[PrimitiveAnswer]:
    for answer in primitive_answers():
        if not answer.composed:
            continue
        if only and answer.axis not in only:
            continue
        if primitive is not None and answer.primitive != primitive:
            continue
        if families and answer.family not in families:
            continue
        yield answer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", action="append", default=[], help="Axis to sweep")
    parser.add_argument("--primitive", default=None, help="One primitive to sweep")
    parser.add_argument("--family", action="append", default=[], help="Family to sweep")
    parser.add_argument(
        "--rung0-only",
        action="store_true",
        help="Rung 0 for every primitive; spend no cell",
    )
    parser.add_argument("--device", default="auto", help="Cell device")
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    answers = tuple(_answers(tuple(args.only), args.primitive, tuple(args.family)))
    if args.dry_run:
        for answer in answers:
            print(f"{answer.axis:10} {answer.primitive:28} {answer.family}")
        return 0
    started = time.monotonic()
    rows: list[dict[str, Any]] = []
    for answer in answers:
        print(f"sweep {answer.axis} {answer.primitive}", flush=True)
        row = _health(answer, args.device, rung0_only=args.rung0_only)
        rows.append(row)
        print(
            f"  {row['status']} val_acc={row['val_acc']} "
            f"({row['walltime_s'] or 0.0:.1f} s) {row['reason'] or ''}",
            flush=True,
        )
    crashed = [
        row for row in rows if row["status"] == "crashed" and not args.rung0_only
    ]
    refused = [row for row in rows if row["status"] == "refused"]
    defective = [row for row in rows if row["status"] == "defective"]
    payload = {
        "rows": rows,
        "measured": sum(row["status"] == "measured" for row in rows),
        "crashed": len(crashed),
        "defective": len(defective),
        "refused": len(refused),
        "device": args.device,
        "walltime_s": time.monotonic() - started,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print(
        f"{payload['measured']} measured, {len(crashed)} crashed, "
        f"{len(refused)} refused; wrote {args.out}",
        flush=True,
    )
    if crashed or defective:
        return 1
    return 0 if not refused else 2


if __name__ == "__main__":
    sys.exit(main())
