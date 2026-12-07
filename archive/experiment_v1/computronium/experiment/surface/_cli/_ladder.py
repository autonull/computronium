"""Ladder command: one box through rungs 0-2, stopping at the first outcome.

Rung 0 is composition (seconds, CPU), rung 1 one L0 cell, rung 2 three knob
points at L1 plus one confirmation seed, and rung 3 is priced at the box's own
fidelity. A phantom box is refused before a cell; the ladder's cost is its own.

``--dry-run`` spends rung 0 only and prints the knob, its points and the
claim's price (TODO119 P4): the ladder ran rungs 1-2 before it showed the
rung-3 price, so a session paid ~8 min to decide against a ~64 min claim.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from argparse import Namespace

    from computronium.experiment.sec_ladder import BoxLadder, BoxLadderPlan

__all__ = ["_cmd_ladder"]

_EXIT: dict[str, int] = {
    "tuned": 0,
    "unimplemented": 0,
    "refused": 2,
    "defective": 1,
}


def _cmd_ladder(args: Namespace) -> int:
    """Run the box's rungs and return the first definitive outcome."""
    from computronium.experiment.sec_ladder import run_box_ladder

    data = json.loads(args.box.read_text(encoding="utf-8"))
    box = dict(data.get("box", data))
    values = None
    if args.values is not None:
        values = tuple(float(value) for value in args.values.split(","))
        if len(values) < 2:
            msg = "--values needs at least two points"
            raise ValueError(msg)
    if args.dry_run:
        from computronium.experiment.sec_ladder import plan_box_ladder

        plan = plan_box_ladder(box, device=args.device, knob=args.knob, values=values)
        _render_plan(plan)
        if args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(
                json.dumps(plan.to_dict(), indent=2, default=str), encoding="utf-8"
            )
        return 0 if plan.zero.status == "composed" and plan.points else 1
    ladder = run_box_ladder(
        box,
        device=args.device,
        knob=args.knob,
        values=values,
    )
    _render(ladder)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(ladder.to_dict(), indent=2, default=str), encoding="utf-8"
        )
    return _EXIT[ladder.verdict]


def _render_plan(plan: BoxLadderPlan) -> None:
    """Print rung 0, the knob and its points, and the price, before a cell."""
    zero = plan.zero
    print(f"rung 0  {zero.status} ({zero.walltime_s:.1f} s)")
    if zero.reason:
        print(f"  {zero.reason}")
    if plan.knob is None:
        print("rung 1/2  no cell: the box declares no ladder knob")
    elif not plan.points:
        print(f"rung 1/2  no cell: the law does not read {plan.knob}")
    else:
        points = ", ".join(f"{point:g}" for point in plan.points)
        print(f"rung 1/2  knob={plan.knob} points=[{points}] (spends no cell)")
    if plan.price_s is not None:
        floor = ">=" if plan.price_is_floor else "="
        print(
            f"rung 3  price{floor}{plan.price_s:.0f} s "
            f"(a table floor; rung 2's measured cell anchors it)"
        )


def _render(ladder: BoxLadder) -> None:
    """Print each rung's verdict and cost."""
    zero = ladder.zero
    derived = (
        ", ".join(
            f"{target}={value} (from {source})"
            for target, source, value in zero.derived
        )
        or "none"
    )
    dropped = ", ".join(zero.dropped) or "none"
    print(
        f"rung 0  {zero.status}  derived: {derived}; dropped: {dropped} "
        f"({zero.walltime_s:.1f} s)"
    )
    if zero.reason:
        print(f"  {zero.reason}")
    if ladder.level is not None:
        level = ladder.level
        print(
            f"rung 1  {level.status}  L0 val_acc={level.val_acc} "
            f"({level.walltime_s or 0.0:.1f} s)"
        )
        if level.reason:
            print(f"  {level.reason}")
    record = ladder.record
    if record is not None:
        best = record.best
        print(
            f"rung 2  {record.verdict}  knob={record.knob} "
            f"best={None if best is None else best.value} runs={record.runs} "
            f"({record.walltime_s:.1f} s)"
        )
        print(f"  {record.reason or record.close_condition or 'a coordinate'}")
    if ladder.price_s is not None:
        floor = "=" if ladder.price_is_anchored else ">="
        print(
            f"rung 3  price{floor}{ladder.price_s:.1f} s "
            f"(the claim's own fidelity x arms x seeds)"
        )
