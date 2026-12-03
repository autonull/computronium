"""Fidelity pilot: direction before a claim, at L0 and L1 (TODO115 P3).

A claim is expensive and fixed-n; a 20-step screen already selected the wrong
knob once (TODO114). This pilot runs one seed per arm at L0 (1 epoch) and L1
(5 epochs) over the same declared box, one epoch ladder step apart. It writes
the direction, the paired difference and the measured price. A non-positive
L1 direction is a coordinate: the claim is not launched.

Run from a census candidate::

    uv run python scripts/probes/batch_claim_pilot.py \
        --candidate results/todo115/claim_census.json --index 0 --device cpu

The candidate's ``box`` is the claim box (the pilot overrides only fidelity
and epochs). ``--box`` plus ``--knob``/``--treatment`` runs a hand-declared
box. Exit codes: 0 positive, 2 coordinate, 1 defect.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Final

from computronium.experiment.execution.claim_box import (
    coordinate_for_box,
    refuse_phantom_knob,
    schedule_for_box,
)
from computronium.experiment.sec_loop import _measure

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
OUT_DIR: Final = ROOT / "results" / "todo115"
LEVELS: Final = (("L0", 1), ("L1", 5))
DEFAULT_CLAIM_SEEDS: Final = 5


def _json_value(text: str) -> Any:
    """Read a knob value from the CLI as JSON when it parses, else as text."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _candidate_box(
    args: argparse.Namespace,
) -> tuple[dict[str, Any], str, Any, Any]:
    """The control box, its knob and the two values the pilot compares."""
    if args.candidate is not None:
        data = json.loads(args.candidate.read_text(encoding="utf-8"))
        cells = data.get("cells") or []
        if args.index is not None:
            data = cells[args.index]
        else:
            data = data.get("next_candidate") or cells[0]
        box = dict(data["box"])
        knob = str(data["knob"])
        treatment = data.get("value", data.get("best_value"))
        raw_control = data.get("control_value", box.get(knob))
    else:
        if args.box is None or args.knob is None or args.treatment is None:
            msg = "--box, --knob and --treatment are required without --candidate"
            raise SystemExit(msg)
        box = json.loads(args.box.read_text(encoding="utf-8"))
        box = dict(box.get("box", box))
        knob = str(args.knob)
        treatment = _json_value(args.treatment)
        raw_control = (
            _json_value(args.control) if args.control is not None else box.get(knob)
        )
    control = raw_control
    if control is None:
        box.pop(knob, None)
    else:
        box[knob] = control
    return box, knob, control, treatment


def _run_level(
    box: dict[str, Any],
    knob: str,
    control: Any,
    treatment: Any,
    level: str,
    epochs: int,
    seed: int,
    device: str,
) -> dict[str, Any]:
    schedule = replace(
        schedule_for_box(box, device),
        fidelity=level,
        epochs=epochs,
        seed=seed,
    )
    controls = coordinate_for_box(box)
    treated = coordinate_for_box(box, overrides={knob: treatment})
    measured: dict[str, dict[str, Any]] = {}
    for arm, coordinate in (("control", controls), ("treatment", treated)):
        measured[arm] = _measure(coordinate, schedule)
    control_acc = measured["control"]["val_acc"]
    treatment_acc = measured["treatment"]["val_acc"]
    direction = (
        None
        if control_acc is None or treatment_acc is None
        else float(treatment_acc) - float(control_acc)
    )
    price = sum(
        float(measured[arm]["walltime_s"] or 0.0) for arm in ("control", "treatment")
    )
    return {
        "level": level,
        "epochs": epochs,
        "control": measured["control"],
        "treatment": measured["treatment"],
        "direction": direction,
        "paired_difference": direction,
        "price_s": price,
        "cell_price_s": price / 2.0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--index", type=int)
    parser.add_argument("--box", type=Path)
    parser.add_argument("--knob")
    parser.add_argument("--treatment", type=str)
    parser.add_argument("--control", type=str)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--claim-seeds", type=int, default=DEFAULT_CLAIM_SEEDS)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    box, knob, control, treatment = _candidate_box(args)
    if control == treatment:
        msg = f"knob {knob}: control and treatment are the same value"
        raise SystemExit(msg)
    try:
        refuse_phantom_knob(box, knob, treatment)
    except ValueError as exc:
        print(f"defect: {exc}", file=sys.stderr)
        return 1
    name = (
        f"pilot_{box.get('credit', 'claim')}_"
        f"{knob.replace('.', '_')}_{str(treatment).replace('.', '_')}.json"
    )
    out = args.out or OUT_DIR / name
    if args.dry_run:
        print(
            json.dumps(
                {
                    "box": box,
                    "knob": knob,
                    "control_value": control,
                    "treatment_value": treatment,
                    "levels": [level for level, _ in LEVELS],
                    "out": str(out),
                },
                indent=2,
            )
        )
        return 0
    started = time.monotonic()
    levels = [
        _run_level(box, knob, control, treatment, level, epochs, args.seed, args.device)
        for level, epochs in LEVELS
    ]
    directions = {row["level"]: row["direction"] for row in levels}
    defects = [
        f"{row['level']}:{arm}"
        for row in levels
        for arm in ("control", "treatment")
        if row[arm]["status"] != "measured"
    ]
    l1 = directions["L1"]
    verdict = (
        "defect"
        if defects
        else ("positive" if l1 is not None and l1 > 0 else "coordinate")
    )
    claim_schedule = schedule_for_box(box, args.device)
    from computronium.experiment.schema.registries import claim_price_seconds

    pilot_cell_price = float(levels[-1]["cell_price_s"])
    pilot_epochs = LEVELS[-1][1]
    claim_price = claim_price_seconds(
        pilot_cell_price,
        pilot_epochs=pilot_epochs,
        claim_epochs=claim_schedule.epochs,
        arms=2,
        seeds=args.claim_seeds,
    )
    payload = {
        "claim_box": box,
        "box": box,
        "knob": knob,
        "control_value": control,
        "treatment_value": treatment,
        "seed": args.seed,
        "levels": levels,
        "direction_l0": directions["L0"],
        "direction_l1": l1,
        "verdict": verdict,
        "defects": defects,
        "price_s": {row["level"]: row["price_s"] for row in levels},
        "claim_fidelity": claim_schedule.fidelity,
        "claim_epochs": claim_schedule.epochs,
        "claim_price_s": claim_price,
        "claim_seeds": args.claim_seeds,
        "walltime_s": time.monotonic() - started,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print(
        f"pilot {knob}={treatment!s} vs "
        f"{'default' if control is None else f'{control!s}'} "
        f"L0={directions['L0']} L1={l1} -> {verdict}; wrote {out}",
        flush=True,
    )
    return {"positive": 0, "coordinate": 2, "defect": 1}[verdict]


if __name__ == "__main__":
    sys.exit(main())
