"""Confirm the unconfirmed ladders at their best point (TODO114 H1).

W9 ladders closed P3's gaps, but an unconfirmed best point is a coordinate:
the best rung cleared the bar and the confirmation seed did not reproduce it.
This batch launches one fresh confirmation seed per unconfirmed ladder at the
best point, writes the cell to the corpus, and records the verdict.

A confirmation seed is not a claim. It asks whether the best number is
reproducible at a new seed; a clear is ``confirmed``, a miss is
``unconfirmed``, and an inert knob is ``plateau``. The claim box is H3, at
``n_max`` with paired seeds.

Run::

    uv run python scripts/probes/batch_ladder_confirm.py --device cpu
    uv run python scripts/probes/batch_ladder_confirm.py --dry-run
    uv run python scripts/probes/batch_ladder_confirm.py --only eligibility_prop
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from computronium.experiment.evidence.store import RecordStore, StoreConfig
from computronium.experiment.sec_loop import (
    _base_axes,
    _box_summary,
    _coordinate,
    _provenance,
    _screen_status,
)
from computronium.experiment.sec_pilot import BASE_BOXES, base_family, base_schedule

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
W9_PATH: Final = ROOT / "results" / "todo112" / "w9_ladders.json"
OUT_PATH: Final = ROOT / "results" / "todo114" / "ladder_confirm.json"
STORE_PATH: Final = ROOT / "experiments" / "todo114_ladder_confirm.duckdb"
STEP_CAP: Final = 20
DEFAULT_SEED: Final = 2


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


def _refusal(coordinate: Coordinate, task: str, param_budget: int) -> str | None:
    reason = void_refusal(compiled_void_rules(), coordinate, task)
    if reason is not None:
        return reason
    return _compose_rejection(coordinate, task, task_shape, param_budget)


def _coordinate_for(record: Mapping[str, Any], seed: int) -> Coordinate | None:
    """The best-point coordinate a W9 ladder record names, or ``None``."""
    best = record.get("best")
    knob = record.get("knob")
    if best is None or knob is None:
        return None
    task = str(record["task"])
    axis = str(record["axis"])
    primitive = str(record["primitive"]).rsplit(".", 1)[-1]
    coordinate = _coordinate(
        {**_base_axes(task), axis: primitive},
        task_id=task,
        shape=task_shape(task),
    )
    return replace(
        coordinate,
        params={**coordinate.params, str(knob): float(best["value"])},
    )


def _run_cell(  # ruff: ignore[too-many-arguments]
    coordinate: Coordinate,
    task: str,
    run_id: str,
    device: str,
    *,
    seed: int,
) -> dict[str, Any]:
    schedule = _schedule(task, device, seed=seed)
    started = time.perf_counter()
    reason = _refusal(coordinate, task, schedule.param_budget)
    row: dict[str, Any] = {
        "task": task,
        "run_id": run_id,
        "credit": coordinate.credit,
        "geometry": coordinate.geometry,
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
    bar = task_pass_bar(task)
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
                task,
                _box_summary(coordinate, schedule),
                coordinate.measurement_key(schedule),
            ),
            evaluation=evaluation,
            status=_screen_status(),
            extra_payload={"track": "todo114-ladder-confirm"},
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


def _confirm(
    record: Mapping[str, Any], seed: int, device: str
) -> dict[str, Any] | None:
    coordinate = _coordinate_for(record, seed)
    if coordinate is None:
        return None
    task = str(record["task"])
    run_id = f"todo114-confirm-{record['primitive'].rsplit('.', 1)[-1]}-{seed}"
    return {
        "source": record,
        "cell": _run_cell(coordinate, task, run_id, device, seed=seed),
    }


def _verdict(cell: Mapping[str, Any], best: Mapping[str, Any]) -> str:
    if cell.get("status") != "measured" or cell.get("val_acc") is None:
        return "defect" if cell.get("status") == "defect" else "unmeasured"
    if cell.get("clears_bar"):
        return "confirmed"
    if float(cell["val_acc"]) == float(best["val_acc"]):
        return "plateau"
    return "unconfirmed"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--only", nargs="+", help="Primitive names to confirm")
    parser.add_argument("--out", type=Path, default=OUT_PATH)
    parser.add_argument("--store", type=Path, default=STORE_PATH)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    seed_all_registries()
    records = json.loads(W9_PATH.read_text(encoding="utf-8"))
    pending = [
        record
        for record in records
        if record.get("kind") == "ladder"
        and not record.get("confirmed")
        and record.get("best") is not None
        and (not args.only or record["primitive"].rsplit(".", 1)[-1] in set(args.only))
    ]
    if args.dry_run:
        for record in pending:
            print(
                f"{record['primitive']} {record['task']} "
                f"knob={record['knob']}={record['best']['value']} "
                f"best={record['best']['val_acc']:.4f} seed={args.seed}"
            )
        return 0
    results: list[dict[str, Any]] = []
    created: set[str] = set()
    with RecordStore(StoreConfig(path=args.store)) as store:
        for record in pending:
            confirmed = _confirm(record, args.seed, args.device)
            if confirmed is None:
                continue
            cell = confirmed["cell"]
            _store_row(store, cell, created)
            verdict = _verdict(cell, record["best"])
            result = {
                "primitive": record["primitive"],
                "task": record["task"],
                "knob": record["knob"],
                "best": record["best"],
                "seed": args.seed,
                "cell": cell,
                "verdict": verdict,
            }
            results.append(result)
            print(
                f"{record['primitive']} {record['task']} "
                f"seed={args.seed} val_acc={cell.get('val_acc')} "
                f"bar={cell.get('bar_value')} -> {verdict}",
                flush=True,
            )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
