"""Run the pre-registered rung-3 claims under their committed boxes (TODO114 H3).

A claim is fixed before the first seed: the registration names the metric, the
box, the minimum effect size and the seed floor. This runner reads one or more
committed registrations, runs the paired seeds at the box each file declares,
and writes one verdict per claim. Nothing is stopped early: every seed runs
before the interval is asked.

Every cell is written twice as it finishes (TODO115 P2): once as the record the
evaluation produced, and once as a JSONL progress line. A long run with one end
line is not a record.

The treatment arm is the registered box plus ``--knob``/``--treatment``; the
control is the registered box's own value. A claim whose registration does
not match the treatment box is refused by name, never re-boxed. A claim that
passes ``--pilot`` must read a positive L1 direction from that file first.

Run::

    uv run python scripts/probes/batch_rung3_claims.py \
        --prereg configs/preregistrations/target_inversion_learned_inverse.json \
        --pilot results/todo115/pilot_target_inversion.json \
        --device cuda --parallel 2
    uv run python scripts/probes/batch_rung3_claims.py --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from computronium.experiment.evidence.store import RecordStore, StoreConfig
from computronium.experiment.execution.claim_box import (
    coordinate_for_box,
    schedule_for_box,
)
from computronium.experiment.sec_loop import _box_summary, _measure
from computronium.validation.preregistration import (
    EffectSizeRegistration,
    paired_comparison,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from computronium.experiment.schema.record import Record

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
OUT_PATH: Final = ROOT / "results" / "todo115" / "rung3_claims.json"
STORE_PATH: Final = ROOT / "experiments" / "todo115_rung3.duckdb"
PROGRESS_PATH: Final = ROOT / "results" / "todo115" / "rung3_claim_progress.jsonl"


def _coordinate_for(box: dict[str, Any], *, knob: str, value: Any) -> Any:
    return coordinate_for_box(box, overrides={knob: value})


def _schedule(box: dict[str, Any], device: str) -> Any:
    return schedule_for_box(box, device)


def _json_value(text: str) -> Any:
    """Read a knob value from the CLI as JSON when it parses, else as text."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _progress_writer(path: Path) -> Callable[[dict[str, Any]], None]:
    """Append one line per finished cell, flushed before the next cell starts."""
    lock = threading.Lock()

    def write(line: dict[str, Any]) -> None:
        with lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(line, default=str) + "\n")
                handle.flush()

    return write


def _store_sink(store: RecordStore) -> Callable[[Record], None]:
    """Write the record a cell produced, creating its run once."""
    created: set[str] = set()
    lock = threading.Lock()

    def sink(record: Record) -> None:
        with lock:
            if record.run_id not in created:
                if store.query_run(record.run_id) is None:
                    store.create_run(run_id=record.run_id)
                created.add(record.run_id)
            store.append(record)

    return sink


def _summary(values: list[float]) -> dict[str, float]:
    return {
        "mean": sum(values) / len(values),
        "min": min(values),
        "max": max(values),
        "spread": max(values) - min(values),
    }


def _pilot_refusal(
    pilot: Mapping[str, Any], registration: EffectSizeRegistration
) -> str | None:
    """Why a pilot does not authorise the claim, or ``None`` when it does."""
    direction = float(pilot.get("direction_l1", pilot.get("direction", 0.0)))
    if pilot.get("verdict") != "positive" or direction <= 0:
        return (
            "the fidelity pilot reports no positive L1 direction "
            f"(direction_l1={direction:+.4f}); record a coordinate, do not claim"
        )
    declared = registration.box or {}
    for key, value in (pilot.get("box") or {}).items():
        if key in declared and declared[key] != value:
            return (
                "the pilot box disagrees with the registration: "
                f"{key}: pilot {value!r}, registered {declared[key]!r}"
            )
    return None


async def _run_claim(  # ruff: ignore[too-many-locals]
    registration: EffectSizeRegistration,
    device: str,
    semaphore: asyncio.Semaphore,
    *,
    knob: str,
    treatment: Any,
    credit: str | None = None,
    sink: Callable[[Record], None] | None = None,
    progress: Callable[[dict[str, Any]], None] | None = None,
    pilot: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    box = registration.box or {}
    if credit is not None and str(box.get("credit")) != credit:
        return {
            "claim": registration.claim,
            "verdict": "refused",
            "reason": f"the claim names {box.get('credit')}, not {credit}",
        }
    if pilot is not None:
        refusal = _pilot_refusal(pilot, registration)
        if refusal is not None:
            return {
                "claim": registration.claim,
                "box": box,
                "verdict": "coordinate",
                "stop_reason": refusal,
            }
    schedule = _schedule(box, device)
    control = coordinate_for_box(box)
    treated = _coordinate_for(box, knob=knob, value=treatment)
    started = time.monotonic()

    async def _one(coordinate: Any, seed: int, arm: str) -> dict[str, Any]:
        async with semaphore:
            cell = await asyncio.to_thread(
                _measure,
                coordinate,
                replace(schedule, seed=seed),
                sink=sink,
            )
        line = {
            "claim": registration.claim,
            "arm": arm,
            "seed": seed,
            "status": cell["status"],
            "val_acc": cell["val_acc"],
            "walltime_s": cell["walltime_s"],
            "record_id": cell.get("record_id"),
            "ts": time.time(),
        }
        if progress is not None:
            progress(line)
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
        for arm, coordinate in (("control", control), ("treatment", treated))
    ])
    controls = [cell for cell in cells if cell["arm"] == "control"]
    treatments = [cell for cell in cells if cell["arm"] == "treatment"]
    defects = [cell for cell in cells if cell["status"] != "measured"]
    if defects:
        return {
            "claim": registration.claim,
            "box": box,
            "cells": len(cells),
            "cells_detail": cells,
            "verdict": "defect",
            "stop_reason": f"{len(defects)} cell(s) did not measure",
            "walltime_s": time.monotonic() - started,
        }
    control_values = [float(cell["val_acc"] or 0.0) for cell in controls]
    treatment_values = [float(cell["val_acc"] or 0.0) for cell in treatments]
    paired = paired_comparison(
        treatment_values,
        control_values,
        seed=schedule.seed,
    )
    actual_box = _box_summary(control, schedule)
    mismatch = registration.box_mismatch(actual_box)
    verdict = (
        "claim"
        if mismatch is None and paired.passes_effect_size(registration, box=actual_box)
        else "coordinate"
    )
    control_summary = _summary(control_values)
    treatment_summary = _summary(treatment_values)
    return {
        "claim": registration.claim,
        "box": box,
        "knob": knob,
        "treatment_value": treatment,
        "cells": len(cells),
        "cells_detail": cells,
        "seed_spread": max(control_summary["spread"], treatment_summary["spread"]),
        "min": min(control_summary["min"], treatment_summary["min"]),
        "max": max(control_summary["max"], treatment_summary["max"]),
        "control": control_summary,
        "treatment": treatment_summary,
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
    pilot = (
        None
        if args.pilot is None
        else json.loads(args.pilot.read_text(encoding="utf-8"))
    )
    semaphore = asyncio.Semaphore(args.parallel)
    progress = _progress_writer(args.progress)
    args.store.parent.mkdir(parents=True, exist_ok=True)
    with RecordStore(StoreConfig(path=args.store)) as store:
        sink = _store_sink(store)
        results = await asyncio.gather(*[
            _run_claim(
                registration,
                args.device,
                semaphore,
                knob=args.knob,
                treatment=_json_value(args.treatment),
                credit=args.credit,
                sink=sink,
                progress=progress,
                pilot=pilot,
            )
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
    parser.add_argument("--knob", required=True, help="Declared knob to vary")
    parser.add_argument(
        "--treatment",
        required=True,
        help="Treatment value, read as JSON when it parses",
    )
    parser.add_argument("--credit", help="Require this credit, refute another")
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    parser.add_argument("--store", type=Path, default=STORE_PATH)
    parser.add_argument("--progress", type=Path, default=PROGRESS_PATH)
    parser.add_argument(
        "--pilot",
        type=Path,
        help="Fidelity pilot JSON; the claim refuses when its L1 direction is <=0",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.dry_run:
        treatment = _json_value(args.treatment)
        for path in args.prereg:
            registration = EffectSizeRegistration.load(path)
            box = registration.box or {}
            print(
                f"{path.name}: {registration.claim} "
                f"n={registration.min_seeds} box={box.get('credit')} "
                f"{args.knob}={box.get(args.knob)!r} -> {treatment!r}"
            )
        return 0
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    sys.exit(main())
