"""Does the cheap rung order what it cuts? HPO's promotion test (TODO120 C7).

A successive-halving bracket promotes at a cheap fidelity and decides at a dear
one, so the cheap rung must order the arms it keeps. Measured 2026-12-05 at the
vision base box (375 batches, seed 0, CPU, `_warm_composition` in place):

    arm               L0/1 ep   L1/5 ep
    gradient           0.3152    0.9305
    pepita             0.6267    0.9208
    local_contrastive  0.2797    0.2968
    local_goodness     0.1032    0.1135
    forward_tangent    0.1032    0.1135
    zeroth_order       0.1032    0.1135

Kendall tau 0.83 (p=0.03), but the top two flip: a cut at the cheap rung's
top would promote pepita and drop gradient, the dear winner. The cheap rung's
bottom is safe; its top needs the measured band, not the rank.

    uv run python scripts/probes/fidelity_order.py
    uv run python scripts/probes/fidelity_order.py --arms gradient,pepita
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import replace

from computronium.experiment.sec_loop import _is_legal, screen_coordinate
from computronium.experiment.sec_pilot import BASE_BOXES, base_schedule

from computronium.experiment.kernel.evaluate import evaluate_cell
from computronium.experiment.schema.coordinate import Coordinate, Schedule

ARMS = (
    "gradient",
    "pepita",
    "local_contrastive",
    "local_goodness",
    "forward_tangent",
    "zeroth_order",
)


def _coordinate(credit: str) -> Coordinate:
    base = BASE_BOXES["vision"]
    return screen_coordinate(
        dict(base.base_coordinate or {}), "credit", credit, task_id=base.task_id
    )


def _rungs(task: str, device: str) -> tuple[Schedule, Schedule]:
    base = base_schedule(task, device)
    if base is None:
        msg = f"{task}: declares no base schedule"
        raise ValueError(msg)
    cheap = replace(base, fidelity="L0", epochs=1, batch_limit=375)
    dear = replace(base, fidelity="L1", epochs=5, batch_limit=375)
    return cheap, dear


def _tau(cheap: list[float], dear: list[float]) -> float | None:
    from scipy.stats import kendalltau

    statistic, _p_value = kendalltau(cheap, dear)
    value = float(statistic)  # type: ignore[arg-type] - scipy's stub returns object
    return value if math.isfinite(value) else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arms", default=",".join(ARMS))
    parser.add_argument("--task", default="mnist")
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args(argv)
    cheap_schedule, dear_schedule = _rungs(args.task, args.device)
    rows = []
    for credit in (arm.strip() for arm in args.arms.split(",")):
        coordinate = _coordinate(credit)
        legal, reason = _is_legal(coordinate, args.task)
        if not legal:
            print(f"{credit:18} refused: {str(reason)[:60]}")
            continue
        cheap = evaluate_cell(coordinate, cheap_schedule)
        dear = evaluate_cell(coordinate, dear_schedule)
        rows.append({
            "arm": credit,
            "cheap": cheap.metrics["val_acc"],
            "cheap_s": round(cheap.walltime_s, 1),
            "dear": dear.metrics["val_acc"],
            "dear_s": round(dear.walltime_s, 1),
        })
        print(
            f"{credit:18} L0/1ep {cheap.metrics['val_acc']:.4f} "
            f"({cheap.walltime_s:.1f}s)  L1/5ep {dear.metrics['val_acc']:.4f} "
            f"({dear.walltime_s:.1f}s)"
        )
    tau = _tau([row["cheap"] for row in rows], [row["dear"] for row in rows])
    best = max(rows, key=lambda row: row["cheap"]) if rows else None
    print(
        json.dumps(
            {
                "arms": rows,
                "tau": tau,
                "cheap_best": None if best is None else best["arm"],
                "dear_best": max(rows, key=lambda row: row["dear"])["arm"]
                if rows
                else None,
            },
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
