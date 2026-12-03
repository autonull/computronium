"""H4 Hyperband bracket over the cleared fixed-inverse credit (TODO116 P3).

The bracket reads one committed pre-registration, evaluates each arm through
``_measure`` at its rung's fidelity and epochs, writes one record and one
progress line per cell, and names the best configuration and its cost. A dry
run checks the schedule only; the real bracket is the cell.

Run::

    uv run python scripts/probes/batch_hyperband.py \
        --prereg configs/preregistrations/h4_fixed_inverse_feedback_scale.json \
        --device cuda

Exit codes: 0 completed, 2 budget-exhausted, 1 defect.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from computronium.experiment.evidence.store import RecordStore, StoreConfig
from computronium.experiment.execution.claim_box import (
    coordinate_for_box,
    schedule_for_box,
)
from computronium.experiment.execution.hyperband import (
    HyperbandArm,
    HyperbandBracket,
    run_bracket,
)
from computronium.experiment.execution.streams import progress_writer, record_sink
from computronium.experiment.sec_loop import _measure

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
OUT_PATH: Final = ROOT / "results" / "todo116" / "hyperband.json"
STORE_PATH: Final = ROOT / "experiments" / "todo116_hyperband.duckdb"
PROGRESS_PATH: Final = ROOT / "results" / "todo116" / "hyperband_progress.jsonl"


def _best_box(bracket: HyperbandBracket, name: str) -> dict[str, Any]:
    """The box the best arm declared, or an empty one for an unknown name."""
    for arm in bracket.arms:
        if arm.name == name:
            return dict(arm.box)
    return {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prereg", type=Path, required=True)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    parser.add_argument("--store", type=Path, default=STORE_PATH)
    parser.add_argument("--progress", type=Path, default=PROGRESS_PATH)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    data = json.loads(args.prereg.read_text(encoding="utf-8"))
    bracket = HyperbandBracket.from_dict(data)
    seed = int(data.get("seed", 0))
    metric = str(data.get("metric", "val_acc"))
    if args.dry_run:
        population = len(bracket.arms)
        worst_case = 0.0
        for rung in bracket.rungs:
            price = bracket.prices_s[rung.fidelity]
            worst_case += price * population
            print(
                f"{rung.fidelity}/{rung.epochs}: {population} arms at "
                f"{price:g} s each; promote "
                f"{bracket.promote_count(population)}"
            )
            population = bracket.promote_count(population)
        print(f"budget {bracket.budget_s:g} s; worst case {worst_case:g} s")
        return 0
    started = time.monotonic()
    progress = progress_writer(args.progress)
    args.store.parent.mkdir(parents=True, exist_ok=True)
    with RecordStore(StoreConfig(path=args.store)) as store:
        sink = record_sink(store)

        def evaluate(arm: HyperbandArm, fidelity: str, epochs: int) -> dict[str, Any]:
            coordinate = coordinate_for_box(arm.box)
            schedule = replace(
                schedule_for_box(arm.box, args.device),
                fidelity=fidelity,
                epochs=epochs,
                seed=seed,
            )
            measured = _measure(coordinate, schedule, sink=sink)
            progress({
                "arm": arm.name,
                "fidelity": fidelity,
                "epochs": epochs,
                "status": measured["status"],
                "val_acc": measured["val_acc"],
                "walltime_s": measured["walltime_s"],
                "record_id": measured.get("record_id"),
                "ts": time.time(),
            })
            return measured

        result = run_bracket(bracket, evaluate)
    best = result.best
    payload = {
        "created": datetime.now().astimezone().isoformat(),
        "claim": data.get("claim"),
        "knob": data.get("knob"),
        "metric": metric,
        "seed": seed,
        "bracket": bracket.to_dict(),
        "result": asdict(result),
        "best": (
            None
            if best is None
            else {
                "arm": best.arm,
                "box": _best_box(bracket, best.arm),
                "fidelity": best.fidelity,
                "epochs": best.epochs,
                "val_acc": best.val_acc,
            }
        ),
        "walltime_s": time.monotonic() - started,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
    print(
        f"hyperband {result.status}: best "
        f"{None if best is None else f'{best.arm} {best.fidelity} {best.val_acc}'} "
        f"spent {result.spent_s:.1f}/{bracket.budget_s:.1f} s; wrote {args.out}",
        flush=True,
    )
    return {"completed": 0, "budget-exhausted": 2, "defect": 1}[result.status]


if __name__ == "__main__":
    sys.exit(main())
