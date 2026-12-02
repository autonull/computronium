"""Run the pre-registered rung-3 claims under their committed boxes (TODO114 H3).

A claim is fixed before the first seed: the registration names the metric, the
box, the minimum effect size and the seed floor. This runner reads one or more
committed registrations, runs the paired seeds at the box each file declares,
and writes one verdict per claim. Nothing is stopped early: every seed runs
before the interval is asked.

The treatment arm is the learned-inverse box's best ``feedback_lr``; the
control is the registered box's own default. A claim whose registration does
not match the treatment box is refused by name, never re-boxed.

Run::

    uv run python scripts/probes/batch_rung3_claims.py \
        --prereg configs/preregistrations/target_inversion_learned_inverse.json \
        --device cuda --parallel 2
    uv run python scripts/probes/batch_rung3_claims.py --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Final

from computronium.experiment.sec_loop import _box_summary, _coordinate, _measure
from computronium.experiment.sec_pilot import base_schedule
from computronium.validation.preregistration import (
    EffectSizeRegistration,
    paired_comparison,
)

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
OUT_PATH: Final = ROOT / "results" / "todo114" / "rung3_claims.json"
STORE_PATH: Final = ROOT / "experiments" / "todo114_rung3.duckdb"
TREATMENT_CLAIM: Final = "target_inversion"
TREATMENT_LR: Final = 0.5
AXIS_NAMES: Final = (
    "substrate",
    "geometry",
    "dynamics",
    "plasticity",
    "credit",
    "update",
)
PARAM_PREFIXES: Final = frozenset(AXIS_NAMES[1:])


def _params(box: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in box.items()
        if "." in key and key.partition(".")[0] in PARAM_PREFIXES
    }


def _coordinate_for(box: dict[str, Any], *, feedback_lr: float) -> Any:
    from computronium.experiment.kernel.evaluate import task_shape

    task = str(box["task_id"])
    coordinate = _coordinate(
        {axis: str(box[axis]) for axis in AXIS_NAMES},
        task_id=task,
        shape=task_shape(task),
    )
    return replace(
        coordinate,
        params={
            **_params(box),
            "credit.learned_feedback": True,
            "credit.feedback_lr": feedback_lr,
        },
    )


def _schedule(box: dict[str, Any], device: str):
    task = str(box["task_id"])
    base = base_schedule(task, device)
    if base is None:
        msg = f"{task} has no base box"
        raise ValueError(msg)
    return replace(
        base,
        fidelity=str(box["fidelity"]),
        epochs=int(box["epochs"]),
        seed=0,
        n_seeds=1,
        batch_limit=int(box["batch_limit"]),
        param_budget=int(box["param_budget"]),
        budget_id=str(box["budget_id"]),
    )


async def _run_claim(  # ruff: ignore[too-many-locals]
    registration: EffectSizeRegistration,
    device: str,
    treatment_lr: float,
    semaphore: asyncio.Semaphore,
) -> dict[str, Any]:
    box = registration.box or {}
    if str(box.get("credit")) != TREATMENT_CLAIM:
        return {
            "claim": registration.claim,
            "verdict": "refused",
            "reason": f"the claim names {box.get('credit')}, not {TREATMENT_CLAIM}",
        }
    schedule = _schedule(box, device)
    control = _coordinate_for(box, feedback_lr=float(box["credit.feedback_lr"]))
    treatment = _coordinate_for(box, feedback_lr=treatment_lr)
    started = time.monotonic()

    async def _one(coordinate: Any, seed: int, arm: str) -> dict[str, Any]:
        async with semaphore:
            cell = await asyncio.to_thread(
                _measure, coordinate, replace(schedule, seed=seed)
            )
        return {
            "arm": arm,
            "seed": seed,
            "status": cell["status"],
            "val_acc": cell["val_acc"],
            "walltime_s": cell["walltime_s"],
            "box": cell["box"],
            "reason": cell["reason"],
        }

    seeds = range(int(registration.min_seeds))
    cells = await asyncio.gather(*[
        _one(coordinate, seed, arm)
        for seed in seeds
        for arm, coordinate in (("control", control), ("treatment", treatment))
    ])
    controls = [cell for cell in cells if cell["arm"] == "control"]
    treatments = [cell for cell in cells if cell["arm"] == "treatment"]
    defects = [cell for cell in cells if cell["status"] != "measured"]
    if defects:
        return {
            "claim": registration.claim,
            "box": box,
            "cells": cells,
            "verdict": "defect",
            "stop_reason": f"{len(defects)} cell(s) did not measure",
            "walltime_s": time.monotonic() - started,
        }
    paired = paired_comparison(
        [float(cell["val_acc"] or 0.0) for cell in treatments],
        [float(cell["val_acc"] or 0.0) for cell in controls],
        seed=schedule.seed,
    )
    actual_box = _box_summary(control, schedule)
    mismatch = registration.box_mismatch(actual_box)
    verdict = (
        "claim"
        if mismatch is None and paired.passes_effect_size(registration, box=actual_box)
        else "coordinate"
    )
    return {
        "claim": registration.claim,
        "box": box,
        "treatment_lr": treatment_lr,
        "cells": cells,
        "effect": {
            "n": paired.n,
            "mean_diff": paired.mean_diff,
            "ci_lower": paired.ci_lower,
            "ci_upper": paired.ci_upper,
            "p_value": paired.p_value,
            "cohens_dz": paired.cohens_dz,
        },
        "verdict": verdict,
        "box_mismatch": mismatch,
        "stop_reason": (
            "fixed-n paired comparison completed at the registered box"
            if mismatch is None
            else f"the registered box disagrees with the run: {mismatch}"
        ),
        "walltime_s": time.monotonic() - started,
    }


async def _main_async(args: argparse.Namespace) -> int:
    registrations = [EffectSizeRegistration.load(path) for path in args.prereg]
    semaphore = asyncio.Semaphore(args.parallel)
    results = await asyncio.gather(*[
        _run_claim(registration, args.device, args.treatment_lr, semaphore)
        for registration in registrations
    ])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    for result in results:
        print(
            f"verdict={result['verdict']} claim={result['claim']}",
            flush=True,
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prereg",
        type=Path,
        nargs="+",
        required=True,
        help="Committed EffectSizeRegistration JSON files",
    )
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--parallel", type=int, default=2)
    parser.add_argument("--treatment-lr", type=float, default=TREATMENT_LR)
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    parser.add_argument("--store", type=Path, default=STORE_PATH)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.dry_run:
        for path in args.prereg:
            registration = EffectSizeRegistration.load(path)
            box = registration.box or {}
            print(
                f"{path.name}: {registration.claim} "
                f"n={registration.min_seeds} box={box.get('credit')} "
                f"lr={box.get('credit.feedback_lr')} -> {args.treatment_lr}"
            )
        return 0
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    sys.exit(main())
