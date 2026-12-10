"""Ladder the non-transpose target-inversion box (TODO114 H2).

W9 measured ``target_inversion`` on its transpose walk: the three
``feedback_scale`` rungs tied at chance, so the knob was priced and the
capability gap is the backward map, not the scale. This batch ladders the
learned-inverse box instead: ``learned_feedback=true`` regresses a per-layer
inverse from the settled activations, and ``feedback_lr`` is the rung.
The transpose walk at the W9 best scale is the matched control. The first
box whose best point clears the bar is the box H3 claims on.

Run::

    uv run python scripts/probes/batch_target_inversion_box.py --device cpu
    uv run python scripts/probes/batch_target_inversion_box.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from computronium.experiment.sec_loop import (
    _base_axes,
    _box_summary,
    _coordinate,
    _provenance,
    _screen_status,
)
from computronium.experiment.sec_pilot import BASE_BOXES, base_family, base_schedule

from computronium.experiment.evidence.store import RecordStore, StoreConfig
from computronium.experiment.kernel.evaluate import (
    EvaluationError,
    clears_task_bar,
    evaluate_cell,
    record_from_evaluation,
    task_pass_bar,
    task_shape,
)
from computronium.experiment.kernel.search_space import (
    _compose_rejection,
    compiled_void_rules,
    void_refusal,
)
from computronium.experiment.schema.seed_registries import seed_all_registries

if TYPE_CHECKING:
    from collections.abc import Mapping

    from computronium.experiment.schema.coordinate import Coordinate, Schedule

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
OUT_PATH: Final = ROOT / "results" / "todo114" / "target_inversion_box.json"
STORE_PATH: Final = ROOT / "experiments" / "todo114_target_inversion_box.duckdb"
TASK: Final = "mnist"
STEP_CAP: Final = 20
FACTORS: Final = (0.1, 1.0, 10.0)
FEEDBACK_LR: Final = 0.05
CONTROL_SCALE: Final = 0.01
DEFAULT_SEED: Final = 0
CONFIRM_SEED: Final = 2


def _batch_limit(task: str, step_cap: int | None) -> int:
    family = base_family(task)
    box = BASE_BOXES[family] if family is not None else None
    limit = box.batch_limit if box is not None else 0
    if step_cap is not None and (limit == 0 or limit > step_cap):
        return step_cap
    return limit


def _schedule(task: str, device: str, *, seed: int) -> Schedule:
    family = base_family(task)
    base = base_schedule(task, device)
    if base is None:
        msg = f"{task} has no base box"
        raise ValueError(msg)
    return replace(
        base,
        fidelity="L0",
        epochs=1,
        seed=seed,
        n_seeds=1,
        batch_limit=_batch_limit(task, STEP_CAP),
        param_budget=BASE_BOXES[family].param_budget if family is not None else 0,
        budget_id=f"todo114-{family}",
    )


def _coordinate_for(params: Mapping[str, Any]) -> Coordinate:
    coordinate = _coordinate(
        {**_base_axes(TASK), "credit": "target_inversion"},
        task_id=TASK,
        shape=task_shape(TASK),
    )
    return replace(coordinate, params={**coordinate.params, **params})


def _refusal(coordinate: Coordinate, task: str, param_budget: int) -> str | None:
    reason = void_refusal(compiled_void_rules(), coordinate, task)
    if reason is not None:
        return reason
    return _compose_rejection(coordinate, task, task_shape, param_budget)


def _run_cell(  # ruff: ignore[too-many-arguments]
    coordinate: Coordinate,
    run_id: str,
    device: str,
    *,
    seed: int,
) -> dict[str, Any]:
    schedule = _schedule(TASK, device, seed=seed)
    started = time.perf_counter()
    reason = _refusal(coordinate, TASK, schedule.param_budget)
    row: dict[str, Any] = {
        "task": TASK,
        "run_id": run_id,
        "params": coordinate.params,
        "status": "refused" if reason is not None else "measured",
        "reason": reason or "",
        "walltime_s": time.perf_counter() - started,
    }
    if reason is not None:
        return row
    try:
        evaluation = evaluate_cell(coordinate, schedule)
    except EvaluationError as exc:
        row.update(status="defect", reason=f"{exc.cause}: {exc}")
        return row
    except Exception as exc:  # ruff: ignore[blind-except] - one cell, never the batch
        row.update(status="defect", reason=f"{type(exc).__name__}: {exc}")
        return row
    bar = task_pass_bar(TASK)
    metric = bar.metric_key if bar is not None else "val_acc"
    row.update(
        status="measured",
        metric=metric,
        val_acc=evaluation.metrics.get(metric),
        bar_value=bar.value if bar is not None else None,
        clears_bar=(
            clears_task_bar(bar, evaluation.metrics) if bar is not None else None
        ),
        walltime_s=evaluation.walltime_s,
        record=record_from_evaluation(
            coordinate=coordinate,
            schedule=schedule,
            provenance=_provenance(
                TASK,
                _box_summary(coordinate, schedule),
                coordinate.measurement_key(schedule),
            ),
            evaluation=evaluation,
            status=_screen_status(),
            extra_payload={"track": "todo114-target-inversion-box"},
        ),
    )
    return row


def _store_row(store: RecordStore, row: dict[str, Any], created: set[str]) -> None:
    record = row.pop("record", None)
    if record is None:
        return
    run_id = getattr(record, "run_id", None)
    if run_id is not None and run_id not in created:
        store.create_run(run_id=run_id)
        created.add(run_id)
    store.append(record)
    row["record_id"] = record.record_id


def _best(rungs: list[dict[str, Any]]) -> dict[str, Any] | None:
    measured = [
        rung
        for rung in rungs
        if rung["status"] == "measured" and rung.get("val_acc") is not None
    ]
    return max(measured, key=lambda rung: rung["val_acc"]) if measured else None


def _verdict(
    rungs: list[dict[str, Any]], confirm: dict[str, Any] | None
) -> tuple[str, str | None]:
    best = _best(rungs)
    if any(rung["status"] == "defect" for rung in rungs):
        return "defect", "a ladder point raised"
    if best is None:
        return "refused", "the declared space refused every point"
    if confirm is not None and confirm.get("clears_bar"):
        return "clears", None
    measured = [
        rung
        for rung in rungs
        if rung["status"] == "measured" and rung.get("val_acc") is not None
    ]
    if len({rung["val_acc"] for rung in measured}) == 1:
        return "plateau", "every rung landed on one number"
    if best.get("clears_bar"):
        return "unconfirmed", "the best point did not reproduce at the pair"
    return "below-bar", "the best point is inside the bar"


def _box(params: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "box": dict(params),
        "rungs": [],
        "confirm": None,
        "best": None,
        "verdict": "unmeasured",
        "reason": None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    parser.add_argument("--store", type=Path, default=STORE_PATH)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    seed_all_registries()
    boxes = {
        "learned_inverse": _box({
            "credit.learned_feedback": True,
            "credit.feedback_scale": CONTROL_SCALE,
        }),
        "transpose": _box({
            "credit.learned_feedback": False,
            "credit.feedback_scale": CONTROL_SCALE,
        }),
    }
    if args.dry_run:
        for name, box in boxes.items():
            knob = "feedback_lr" if name == "learned_inverse" else "feedback_scale"
            default = FEEDBACK_LR if name == "learned_inverse" else CONTROL_SCALE
            for factor in FACTORS:
                print(f"{name} {knob}={default * factor}")
        return 0
    results: list[dict[str, Any]] = []
    created: set[str] = set()
    with RecordStore(StoreConfig(path=args.store)) as store:
        for name, box in boxes.items():
            learned = name == "learned_inverse"
            knob = "credit.feedback_lr" if learned else "credit.feedback_scale"
            default = FEEDBACK_LR if learned else CONTROL_SCALE
            for factor in FACTORS:
                value = default * factor
                coordinate = _coordinate_for({**box["box"], knob: value})
                row = _run_cell(
                    coordinate,
                    f"todo114-{name}-ladder-{factor}",
                    args.device,
                    seed=DEFAULT_SEED,
                )
                _store_row(store, row, created)
                box["rungs"].append({**row, "factor": factor, "value": value})
                print(
                    f"{name} {knob}={value:g} {row['status']} "
                    f"val_acc={row.get('val_acc')} bar={row.get('bar_value')}",
                    flush=True,
                )
            best = _best(box["rungs"])
            if best is not None:
                coordinate = _coordinate_for({
                    **box["box"],
                    knob: best["value"],
                })
                row = _run_cell(
                    coordinate,
                    f"todo114-{name}-confirm",
                    args.device,
                    seed=CONFIRM_SEED,
                )
                _store_row(store, row, created)
                box["confirm"] = row
            box["best"] = best
            verdict, reason = _verdict(box["rungs"], box["confirm"])
            box["verdict"], box["reason"] = verdict, reason
            print(f"{name}: {verdict} {reason or ''}", flush=True)
            results.append({"name": name, **box})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
