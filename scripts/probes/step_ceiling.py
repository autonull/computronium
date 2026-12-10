"""The largest ``dynamics.step_size`` each settle survives at its base box (TODO119).

TODO118 left three gaps: ``energy_minimization``, ``instantaneous`` and
``lazy`` declare a numeric settle step with no measured ceiling, so
``STABILITY_CEILINGS`` has no row and the census names them every session.
This probe climbs the knob at the vision base box (L0, one epoch, full epoch
by default) and records the smallest value whose cell fails, so the ceiling
is measured, not invented. The largest value below the failure is the flat
point; a default at or above the ceiling is a defect. A dropped non-finite
auxiliary metric is recorded per point (``nonfinite``): a diverged settle
still trains, so its dropped keys are the only record of the divergence.

    uv run python scripts/probes/step_ceiling.py --device cuda
    uv run python scripts/probes/step_ceiling.py --dynamics lazy --values 0.1,1,10
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Final

from computronium.experiment.execution.primitive_census import (
    primitive_answers,
    stability_gaps,
)
from computronium.experiment.sec_ladder import LADDER_SEED, _run_point
from computronium.experiment.sec_loop import screen_coordinate
from computronium.experiment.sec_pilot import BASE_BOXES, base_schedule

from computronium.experiment.kernel.evaluate import evaluate_cell

ROOT: Final = Path(__file__).resolve().parents[2]
OUT_DIR: Final = ROOT / "results" / "todo119"
DEFAULT_VALUES: Final[tuple[float, ...]] = (0.01, 0.1, 0.5, 1.0, 2.0)


def _coordinate(dynamics: str, value: float) -> Any:
    """The vision base box with one settle step: the gap's own axis row."""
    base = BASE_BOXES["vision"]
    params: dict[str, object] = {**dict(base.base_coordinate or {})}
    params["dynamics"] = dynamics
    params["dynamics.step_size"] = value
    return screen_coordinate(params, "dynamics", dynamics, task_id=base.task_id)


def _schedule(task: str, device: str, batch_limit: int) -> Any:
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
        batch_limit=batch_limit,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dynamics",
        action="append",
        default=[],
        help="Dynamics to climb (default: every named gap)",
    )
    parser.add_argument(
        "--values",
        default=",".join(f"{value:g}" for value in DEFAULT_VALUES),
        help="Comma-separated step sizes, ascending",
    )
    parser.add_argument("--task", default="mnist", help="Cell task")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--batch-limit", type=int, default=0)
    parser.add_argument("--seed", type=int, default=LADDER_SEED)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    values = tuple(float(value) for value in args.values.split(","))
    gaps = stability_gaps(primitive_answers())
    named = tuple(dict.fromkeys(dynamics for dynamics, _ in gaps))
    dynamics_list = tuple(args.dynamics) or named
    out = args.out or OUT_DIR / "step_ceiling.json"
    schedule = _schedule(args.task, args.device, args.batch_limit)
    started = time.monotonic()
    rows: list[dict[str, Any]] = []
    captured: list[tuple[str, ...]] = [()]

    def _measure(coordinate: Any, schedule_: Any) -> Any:
        evaluation = evaluate_cell(coordinate, schedule_)
        captured[0] = evaluation.nonfinite_metrics
        return evaluation

    for dynamics in dynamics_list:
        print(f"dynamics {dynamics}", flush=True)
        for value in values:
            captured[0] = ()
            rung = _run_point(
                _measure,
                _coordinate(dynamics, value),
                schedule,
                1.0,
                value,
                args.seed,
            )
            rows.append({
                "dynamics": dynamics,
                "step_size": value,
                "status": rung.status,
                "val_acc": rung.val_acc,
                "walltime_s": rung.walltime_s,
                "reason": rung.reason,
                "nonfinite": list(captured[0]),
            })
            print(
                f"  step_size={value:<6g} {rung.status:9} "
                f"val_acc={rung.val_acc} ({rung.walltime_s:.1f} s) "
                f"nonfinite={list(captured[0])} {rung.reason or ''}",
                flush=True,
            )
    payload = {
        "rows": rows,
        "device": args.device,
        "task": args.task,
        "seed": args.seed,
        "batch_limit": args.batch_limit,
        "walltime_s": time.monotonic() - started,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print(f"wrote {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
