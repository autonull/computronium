"""TODO112 C1/C2/C3 — coverage completion at the family base box.

C1 samples the six credits A6 never reached (``eligibility_prop``,
``homeostatic``, ``local_supervision``, ``pc_alm``, ``pepita``, ``surrogate``)
against the five coverage families (rl, sequence, lm, graph, continual). C2
completes the update map: ``bayesian_online`` and ``natural_gradient`` across
``credit ∈ {gradient, pc_alm}``, ``geometry ∈ {feedforward, recurrent}`` and the
three A7 tasks (mnist, iris, wine). C3 completes the plasticity pairs:
``plasticity ∈ {closed_form_ridge, fast_weights, temporal_psi}`` ×
``credit ∈ {hybrid, gradient}`` on mnist/copy_task. C4 locates the graph bar:
gradient × cora at L1, 20 epochs, three seeds.

Rung 0 only: one epoch, one seed, the family's declared base box
(``sec_pilot.BASE_BOXES``). A refusal is printed, never trained; a below-bar
value is a coordinate result, not a defect. Each measured cell is appended to
its own DuckDB store so the viability table is re-readable.

Measured 2026-12-01: C1 30 cells in 123 s on CPU; C2 24 cells in 309 s at a
20-step cap on one CUDA device; C3 12 cells at the same cap. Walltime is
printed, never recorded.

Run:
    uv run python scripts/probes/todo112_coverage_sweep.py --block c1
    uv run python scripts/probes/todo112_coverage_sweep.py --block c2
    uv run python scripts/probes/todo112_coverage_sweep.py --block c3
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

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
from computronium.experiment.schema import RunSpec
from computronium.experiment.schema.coordinate import (
    Coordinate,
    DataOrigin,
    Provenance,
    Schedule,
)
from computronium.experiment.schema.seed_registries import seed_all_registries
from computronium.experiment.sec_loop import (
    _base_axes,
    _coordinate,
    _screen_status,
)
from computronium.experiment.sec_pilot import BASE_BOXES, base_family, base_schedule

if TYPE_CHECKING:
    from collections.abc import Iterator

__all__ = ["main"]

ROOT = Path(__file__).resolve().parents[2]
C1_STORE = ROOT / "experiments" / "todo112_c1.duckdb"
C2_STORE = ROOT / "experiments" / "todo112_c2.duckdb"
C3_STORE = ROOT / "experiments" / "todo112_c3.duckdb"
C4_STORE = ROOT / "experiments" / "todo112_c4.duckdb"

C1_CREDITS: tuple[str, ...] = (
    "eligibility_prop",
    "homeostatic",
    "local_supervision",
    "pc_alm",
    "pepita",
    "surrogate",
)
C1_FAMILIES: tuple[str, ...] = (
    "rl",
    "sequence",
    "lm",
    "graph",
    "continual",
)

C2_UPDATES: tuple[str, ...] = ("bayesian_online", "natural_gradient")
C2_CREDITS: tuple[str, ...] = ("gradient", "pc_alm")
C2_GEOMETRIES: tuple[str, ...] = ("feedforward", "recurrent")
C2_TASKS: tuple[str, ...] = ("mnist", "iris", "wine")
# C2 is a viability screen, not a claim: 20 optimizer steps per cell keeps
# ``bayesian_online``/``natural_gradient`` from spending the family box's
# 375-step MNIST budget on one row. The cap is on the schedule, so the
# record says which box it measured.
C2_STEP_CAP = 20

C3_PLASTICITIES: tuple[str, ...] = (
    "closed_form_ridge",
    "fast_weights",
    "temporal_psi",
)
C3_CREDITS: tuple[str, ...] = ("hybrid", "gradient")
C3_TASKS: tuple[str, ...] = ("mnist", "copy_task")

# C4 locates the graph bar at the fidelity where a graph claim is read:
# L1, 20 epochs, three seeds. It is a coordinate result, not a defect sweep.
C4_SEEDS: tuple[int, ...] = (0, 1, 2)
C4_EPOCHS = 20
C4_FIDELITY = "L1"
# C3 is the same viability screen as C2; fast_weights needs a settling
# dynamics (instantaneous is a declared void pair), so its box uses
# energy_minimization and says so in the row.
C3_STEP_CAP = 20


def _family_task(family: str) -> str:
    return BASE_BOXES[family].task_id


def _batch_limit(task: str, step_cap: int | None) -> int:
    family = base_family(task)
    box = BASE_BOXES[family] if family is not None else None
    limit = box.batch_limit if box is not None else 0
    if step_cap is not None and (limit == 0 or limit > step_cap):
        return step_cap
    return limit


def _schedule(
    task: str,
    device: str,
    step_cap: int | None = None,
    *,
    seed: int = 0,
    fidelity: str = "L0",
    epochs: int = 1,
) -> Schedule:
    family = base_family(task)
    base = base_schedule(task, device)
    if base is None:
        msg = f"{task} has no base box"
        raise ValueError(msg)
    return replace(
        base,
        fidelity=fidelity,
        epochs=epochs,
        seed=seed,
        n_seeds=1,
        batch_limit=_batch_limit(task, step_cap),
        param_budget=BASE_BOXES[family].param_budget if family is not None else 0,
        budget_id=f"todo112-{family}",
    )


def _spec(
    task: str,
    device: str,
    step_cap: int | None = None,
    *,
    seed: int = 0,
    fidelity: str = "L0",
    epochs: int = 1,
) -> RunSpec:
    family = base_family(task)
    box = BASE_BOXES[family] if family is not None else None
    return RunSpec(
        profile="todo112-coverage",
        task=task,
        fidelity=fidelity,
        seed=seed,
        n_seeds=1,
        epochs=epochs,
        batch_limit=_batch_limit(task, step_cap),
        param_budget=box.param_budget if box is not None else 0,
        device=device,
        budget_seconds=1800,
    )


def _provenance(
    run_id: str, task: str, coordinate: Coordinate, schedule: Schedule
) -> Provenance:
    return Provenance(
        env={"task": task, "fidelity": schedule.fidelity},
        dataset=task,
        dataset_version="1.0",
        code_sha=coordinate.measurement_key(schedule),
        policy=run_id,
        links={"run_id": run_id},
        data_origin=DataOrigin.EXPLORATION,
    )


def _refusal(coordinate: Coordinate, task: str, param_budget: int) -> str | None:
    reason = void_refusal(compiled_void_rules(), coordinate, task)
    if reason is not None:
        return reason
    return _compose_rejection(coordinate, task, task_shape, param_budget)


def _c1_cells() -> Iterator[tuple[str, str, Coordinate, int]]:
    for family in C1_FAMILIES:
        task = _family_task(family)
        axes = _base_axes(task)
        for credit in C1_CREDITS:
            coordinate = _coordinate(
                {**axes, "credit": credit},
                task_id=task,
                shape=task_shape(task),
            )
            yield family, task, coordinate, 0


def _c2_cells() -> Iterator[tuple[str, str, Coordinate, int]]:
    for task in C2_TASKS:
        axes = _base_axes(task)
        for geometry in C2_GEOMETRIES:
            for credit in C2_CREDITS:
                for update in C2_UPDATES:
                    # The pc_alm credit is declared only with pc_alm dynamics;
                    # the sweep gives it the dynamics its contract names.
                    dynamics = "pc_alm" if credit == "pc_alm" else axes["dynamics"]
                    coordinate = _coordinate(
                        {
                            **axes,
                            "geometry": geometry,
                            "dynamics": dynamics,
                            "credit": credit,
                            "update": update,
                        },
                        task_id=task,
                        shape=task_shape(task),
                    )
                    yield task, task, coordinate, 0


def _c3_cells() -> Iterator[tuple[str, str, Coordinate, int]]:
    for task in C3_TASKS:
        axes = _base_axes(task)
        for plasticity in C3_PLASTICITIES:
            for credit in C3_CREDITS:
                dynamics = (
                    "energy_minimization"
                    if plasticity == "fast_weights"
                    else axes["dynamics"]
                )
                coordinate = _coordinate(
                    {
                        **axes,
                        "dynamics": dynamics,
                        "plasticity": plasticity,
                        "credit": credit,
                    },
                    task_id=task,
                    shape=task_shape(task),
                )
                yield f"{task}-{plasticity}", task, coordinate, 0


def _c4_cells() -> Iterator[tuple[str, str, Coordinate, int]]:
    task = "cora"
    axes = _base_axes(task)
    for seed in C4_SEEDS:
        coordinate = _coordinate(axes, task_id=task, shape=task_shape(task))
        yield f"cora-seed{seed}", task, coordinate, seed


def _run_cell(
    coordinate: Coordinate,
    task: str,
    run_id: str,
    device: str,
    step_cap: int | None = None,
    *,
    seed: int = 0,
    fidelity: str = "L0",
    epochs: int = 1,
) -> dict[str, Any]:
    family = base_family(task) or task
    schedule = _schedule(
        task,
        device,
        step_cap,
        seed=seed,
        fidelity=fidelity,
        epochs=epochs,
    )
    started = time.perf_counter()
    reason = _refusal(coordinate, task, schedule.param_budget)
    row: dict[str, Any] = {
        "family": family,
        "task": task,
        "run_id": run_id,
        "credit": coordinate.credit,
        "geometry": coordinate.geometry,
        "update": coordinate.update,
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
    except Exception as exc:  # ruff: ignore[blind-except] - one cell, never the sweep
        row.update(status="defect", reason=f"{type(exc).__name__}: {exc}")
        return row
    bar = task_pass_bar(task)
    metric = bar.metric_key if bar is not None else "val_acc"
    row.update(
        status="measured",
        metric=metric,
        metric_value=evaluation.metrics.get(metric),
        bar_value=bar.value if bar is not None else None,
        clears_bar=(
            clears_task_bar(bar, evaluation.metrics) if bar is not None else None
        ),
        loss=evaluation.metrics.get("loss"),
        param_count=evaluation.param_count,
        walltime_s=evaluation.walltime_s,
    )
    row["record"] = record_from_evaluation(
        coordinate=coordinate,
        schedule=schedule,
        provenance=_provenance(run_id, task, coordinate, schedule),
        evaluation=evaluation,
        status=_screen_status(),
        extra_payload={"track": "todo112-coverage", "family": family},
    )
    return row


def _print_row(row: dict[str, Any]) -> None:
    value = row.get("metric_value")
    number = "-" if value is None else f"{value:.4f}"
    metric = row.get("metric", "val_acc")
    bar = row.get("bar_value")
    ruler = "" if bar is None else f" bar={bar:.4f}"
    print(
        f"{row['family']:10} {row['task']:16} {row['credit']:20} "
        f"{row['geometry']:16} {row['update']:18} {row['status']:9} "
        f"{metric}={number:8}{ruler:16} {row.get('reason', '')}",
        flush=True,
    )


def _store_row(
    store: RecordStore,
    row: dict[str, Any],
    device: str,
    runs: dict[str, str],
    step_cap: int | None,
    *,
    seed: int = 0,
    fidelity: str = "L0",
    epochs: int = 1,
) -> None:
    """Append one measured row immediately; a long sweep is a checkpoint."""
    record = row.pop("record", None)
    if record is None:
        return
    run_id = row["run_id"]
    if run_id not in runs:
        runs[run_id] = store.create_run(
            run_id=run_id,
            spec=_spec(
                row["task"],
                device,
                step_cap,
                seed=seed,
                fidelity=fidelity,
                epochs=epochs,
            ),
        )
    store.append(record)
    row["record_id"] = record.record_id


def _summary(block: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    measured = [row for row in rows if row["status"] == "measured"]
    return {
        "block": block,
        "cells": len(rows),
        "measured": len(measured),
        "refused": sum(1 for row in rows if row["status"] == "refused"),
        "defects": sum(1 for row in rows if row["status"] == "defect"),
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--block", choices=["c1", "c2", "c3", "c4", "all"], default="all"
    )
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args(argv)
    seed_all_registries()

    blocks = ["c1", "c2", "c3", "c4"] if args.block == "all" else [args.block]
    for block in blocks:
        match block:
            case "c1":
                cells = _c1_cells()
                store_path = C1_STORE
                step_cap = None
                fidelity, epochs = "L0", 1
            case "c2":
                cells = _c2_cells()
                store_path = C2_STORE
                step_cap = C2_STEP_CAP
                fidelity, epochs = "L0", 1
            case "c3":
                cells = _c3_cells()
                store_path = C3_STORE
                step_cap = C3_STEP_CAP
                fidelity, epochs = "L0", 1
            case _:
                cells = _c4_cells()
                store_path = C4_STORE
                step_cap = None
                fidelity, epochs = C4_FIDELITY, C4_EPOCHS
        rows: list[dict[str, Any]] = []
        stamp = int(time.time())
        started = time.perf_counter()
        with RecordStore(StoreConfig(path=store_path)) as store:
            runs: dict[str, str] = {}
            for family, task, coordinate, seed in cells:
                schedule = _schedule(
                    task,
                    args.device,
                    step_cap,
                    seed=seed,
                    fidelity=fidelity,
                    epochs=epochs,
                )
                if args.dry_run:
                    reason = _refusal(coordinate, task, schedule.param_budget)
                    print(
                        f"{family:14} {task:16} {coordinate.credit:20} "
                        f"{coordinate.geometry:16} {coordinate.update:18} "
                        f"{'refused' if reason else 'legal'} {reason or ''}"
                    )
                    continue
                run_id = f"todo112-{block}-{task}-{seed}-{stamp}"
                row = _run_cell(
                    coordinate,
                    task,
                    run_id,
                    args.device,
                    step_cap,
                    seed=seed,
                    fidelity=fidelity,
                    epochs=epochs,
                )
                _store_row(
                    store,
                    row,
                    args.device,
                    runs,
                    step_cap,
                    seed=seed,
                    fidelity=fidelity,
                    epochs=epochs,
                )
                rows.append(row)
                _print_row(row)
        if args.dry_run:
            continue
        summary = _summary(block, rows)
        summary["walltime_s"] = time.perf_counter() - started
        if args.summary is not None:
            args.summary.write_text(json.dumps(summary, indent=1), encoding="utf-8")
        print(
            f"\n{block}: {summary['measured']}/{summary['cells']} measured, "
            f"{summary['refused']} refused, {summary['defects']} defects, "
            f"{summary['walltime_s']:.1f}s"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
