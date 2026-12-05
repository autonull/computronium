"""One L0/1-epoch box at one seed, in one process (TODO119 T6).

The 1-epoch ruler's own spread: the identical box at the same seed measured
0.9171 then 0.9082 in two processes (0.0089) on 2026-12-04, which is larger
than the 0.001-scale ordering a plateau ladder claims. This probe prints one
number per process so the spread is stated, not assumed; a difference below
it resolves nothing.

    uv run python scripts/probes/same_box_spread.py --device cpu
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import replace

from computronium.experiment.kernel.evaluate import evaluate_cell
from computronium.experiment.sec_ladder import LADDER_SEED
from computronium.experiment.sec_loop import screen_coordinate
from computronium.experiment.sec_pilot import BASE_BOXES, base_schedule


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", default="mnist", help="Cell task")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--seed", type=int, default=LADDER_SEED)
    args = parser.parse_args(argv)
    base = BASE_BOXES["vision"]
    coordinate = screen_coordinate(
        dict(base.base_coordinate or {}), "credit", "gradient", task_id=base.task_id
    )
    schedule = base_schedule(args.task, args.device)
    if schedule is None:
        msg = f"{args.task}: declares no base schedule"
        raise ValueError(msg)
    schedule = replace(schedule, fidelity="L0", epochs=1, seed=args.seed, n_seeds=1)
    started = time.monotonic()
    evaluation = evaluate_cell(coordinate, schedule)
    print(
        json.dumps(
            {
                "task": args.task,
                "fidelity": schedule.fidelity,
                "epochs": schedule.epochs,
                "seed": args.seed,
                "val_acc": evaluation.metrics.get("val_acc"),
                "walltime_s": time.monotonic() - started,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
