"""Where one cell's second goes: loader, train step, or validation (TODO120 P1).

Profiled 2026-12-05 at the vision base box (L0, 1 epoch, 375 batches, CPU,
`num_workers=0`): 8.5 s walltime, of which the torchvision loader's
`__getitem__` + `ToTensor` is 7.3 s (32k samples), the train step 2.8 s and
the validation pass 2.8 s. The cell's cost is the data path, not a kernel:
optimizing the settle before the loader would move 3% of the second.

    uv run python scripts/probes/cell_profile.py --workers 0 --profile
    uv run python scripts/probes/cell_profile.py --workers 2
"""

from __future__ import annotations

import argparse
import cProfile
import io
import json
import pstats
import time
from dataclasses import replace

from computronium.experiment.sec_loop import screen_coordinate
from computronium.experiment.sec_pilot import BASE_BOXES, base_schedule

from computronium.experiment.kernel.evaluate import evaluate_cell
from computronium.experiment.schema.coordinate import Coordinate, Schedule


def _coordinate(credit: str) -> Coordinate:
    base = BASE_BOXES["vision"]
    return screen_coordinate(
        dict(base.base_coordinate or {}), "credit", credit, task_id=base.task_id
    )


def _schedule(task: str, device: str, workers: int) -> Schedule:
    base = base_schedule(task, device)
    if base is None:
        msg = f"{task}: declares no base schedule"
        raise ValueError(msg)
    return replace(base, num_workers=workers)


def _split(stats: pstats.Stats) -> list[dict[str, object]]:
    records = getattr(stats, "stats")  # ruff: ignore[get-attr-with-constant] - pstats' map, absent from the stubs
    ranked = sorted(
        ((call[3], func) for func, call in records.items() if call[3]),
        reverse=True,
    )
    return [
        {
            "function": f"{func[2]} {func[0].rsplit('/', 1)[-1]}:{func[1]}",
            "cumtime_s": round(cum, 2),
        }
        for cum, func in ranked[:8]
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credit", default="gradient")
    parser.add_argument("--task", default="mnist")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--profile", action="store_true")
    args = parser.parse_args(argv)
    coordinate = _coordinate(args.credit)
    schedule = _schedule(args.task, args.device, args.workers)
    evaluate_cell(coordinate, schedule)
    started = time.perf_counter()
    if not args.profile:
        evaluation = evaluate_cell(coordinate, schedule)
        print(
            json.dumps({
                "credit": args.credit,
                "workers": args.workers,
                "val_acc": evaluation.metrics.get("val_acc"),
                "walltime_s": round(time.perf_counter() - started, 2),
            })
        )
        return 0
    profile = cProfile.Profile()
    profile.enable()
    evaluation = evaluate_cell(coordinate, schedule)
    profile.disable()
    stats = pstats.Stats(profile, stream=io.StringIO())
    print(
        json.dumps(
            {
                "credit": args.credit,
                "workers": args.workers,
                "val_acc": evaluation.metrics.get("val_acc"),
                "walltime_s": round(time.perf_counter() - started, 2),
                "split": _split(stats),
            },
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
