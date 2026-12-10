"""TODO112 C1–C4 — coverage completion at the family base box; W9 ladders.

C1 samples the six credits A6 never reached (``eligibility_prop``,
``homeostatic``, ``local_supervision``, ``pc_alm``, ``pepita``, ``surrogate``)
against the five coverage families (rl, sequence, lm, graph, continual). C2
completes the update map: ``bayesian_online`` and ``natural_gradient`` across
``credit ∈ {gradient, pc_alm}``, ``geometry ∈ {feedforward, recurrent}`` and the
three A7 tasks (mnist, iris, wine). C3 completes the plasticity pairs:
``plasticity ∈ {closed_form_ridge, fast_weights, temporal_psi}`` ×
``credit ∈ {hybrid, gradient}`` on mnist/copy_task. C4 locates the graph bar:
gradient × cora at L1, 20 epochs, three seeds.

W9 closes the P3 ladder gaps: a 3-point ladder on the primitive's own declared
knob (``sec_ladder.ladder_knob``) plus one confirmation seed at the best point,
for every credit P3 lists without a record. ``zeroth_order`` and
``unbiased_rtrl`` carry a declared cost ceiling instead of a timeout: one
optimizer step, measured against ``W9_CEILING_S``.

Rung 0 only: one epoch, one seed, the family's declared base box
(``sec_pilot.BASE_BOXES``). A refusal is printed, never trained; a below-bar
value is a coordinate result, not a defect. Each measured cell is appended to
its own DuckDB store so the viability table is re-readable.

Measured 2026-12-01: C1 30 cells in 123 s on CPU; C2 24 cells in 309 s at a
20-step cap on one CUDA device; C3 12 cells at the same cap. Walltime is
printed, never recorded.

**The device rung is the reference: W9 and P4 run on CPU.** A CUDA cell
attaches the algorithm kernel rung, whose one-batch parity probe passes while
its step diverges (D14, mnist gradient 0.0775 vs the CPU's 0.9099 over one
epoch). A screen's number must come from the rung that trains, so these blocks
declare CPU; the CUDA rung is a separate measurement with its own lock.

Run:
    uv run python scripts/probes/todo112_coverage_sweep.py --block c1
    uv run python scripts/probes/todo112_coverage_sweep.py --block c2
    uv run python scripts/probes/todo112_coverage_sweep.py --block c3
    uv run python scripts/probes/todo112_coverage_sweep.py --block w9
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from computronium.experiment.sec_deep_dive import LADDER_FACTORS
from computronium.experiment.sec_ladder import ladder_knob, replay_hash, spec_axis
from computronium.experiment.sec_loop import (
    _base_axes,
    _coordinate,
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
from computronium.experiment.schema import RunSpec
from computronium.experiment.schema.coordinate import (
    Coordinate,
    DataOrigin,
    Provenance,
    Schedule,
)
from computronium.experiment.schema.run_spec import Fidelity
from computronium.experiment.schema.seed_registries import seed_all_registries

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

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

# W9 closes P3: a 3-point ladder on the primitive's declared knob at the box
# the credit's own law admits, plus one confirmation seed at the best point.
# The cap is the same declared screen as C2/C3: a viability ladder, not the
# claim box (a claim lives at L1, P4).
W9_STEP_CAP = 20
W9_CONFIRM_SEED = 1
#: One optimizer step's declared ceiling. A primitive whose step costs more is
#: ``over-ceiling`` by a number, never a timeout with no ruler.
W9_CEILING_S = 60.0
#: The gap credits and the box their own law admits (P3). ``surrogate`` reads a
#: routing gate; the sequence credits read (time, batch, input).
W9_LADDER_BOXES: dict[str, tuple[str, str, dict[str, str]]] = {
    "target_inversion": ("credit", "mnist", {}),
    "surrogate": ("credit", "mnist", {"geometry": "routing"}),
    "natural_gradient": ("update", "mnist", {}),
    "eligibility_prop": ("credit", "delayed_cue", {}),
    "rtrl_reference": ("credit", "delayed_cue", {}),
}
#: The two credits A7 timed out on: a cost ceiling, not a ladder.
W9_CEILING_BOXES: dict[str, tuple[str, str, dict[str, str]]] = {
    "zeroth_order": ("credit", "mnist", {}),
    "unbiased_rtrl": ("credit", "delayed_cue", {}),
}
W9_LADDER_PATH = ROOT / "results" / "todo112" / "w9_ladders.json"
W9_STORE = ROOT / "experiments" / "todo112_w9.duckdb"

# P4 stakes the second SEC rung: on a family where a non-gradient credit is
# viable, does that credit reach within the pre-registered factor of the
# gradient reference *at the same box*, without buying it with unbounded effort?
# The factor and the effort bound are committed here, before the first seed.
P4_CREDITS: tuple[str, ...] = ("gradient", "pepita", "hybrid", "forward_tangent")
P4_TASKS: tuple[str, ...] = ("copy_task", "mnist")
P4_SEEDS: tuple[int, ...] = (0, 1, 2)
P4_ACCURACY_FACTOR = 1.10
P4_EFFORT_FACTOR = 1.50
P4_LADDER_PATH = ROOT / "results" / "todo112" / "p4_rung.json"
P4_STORE = ROOT / "experiments" / "todo112_p4.duckdb"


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
    fidelity: Fidelity = "L0",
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
    fidelity: Fidelity = "L0",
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


def _w9_spec_id(axis: str, name: str) -> str:
    """The census's own primitive id for one axis primitive: one source of ids."""
    from computronium.experiment.sec_census import build_census

    for entry in build_census():
        if entry.axis == axis and entry.name == name:
            return entry.id
    msg = f"{axis}/{name} is not a declared primitive"
    raise ValueError(msg)


def _w9_coordinate(
    task: str, axis: str, name: str, overrides: dict[str, str]
) -> Coordinate:
    """The box a gap credit's own law admits, as the family base box declares it.

    The primitive's own axis carries its name: a box that leaves the axis at the
    family default (``credit=gradient``) ladders the wrong primitive.
    """
    axes = {**_base_axes(task), **overrides, axis: name}
    return _coordinate(axes, task_id=task, shape=task_shape(task))


def _w9_points(
    spec_id: str, coordinate: Coordinate
) -> tuple[tuple[str, float] | None, tuple[tuple[float, Coordinate], ...]]:
    """The credit's declared knob and its three rungs, or no knob.

    ``ladder_knob`` is the repo's one source of which knob a primitive can
    carry: it withdraws a field the law declares it does not read, so three
    identical numbers on an unwired knob are not a ladder.
    """
    knob = ladder_knob(spec_id, coordinate, spec_axis(spec_id))
    if knob is None:
        return None, ()
    key, default = knob
    return (key, default), tuple(
        (
            factor,
            replace(coordinate, params={**coordinate.params, key: default * factor}),
        )
        for factor in LADDER_FACTORS
    )


def _rung(factor: float, value: float, row: dict[str, Any]) -> dict[str, Any]:
    """One point of the ladder, as the record carries it."""
    return {
        "factor": factor,
        "value": value,
        "status": row["status"],
        "val_acc": row.get("metric_value"),
        "walltime_s": row.get("walltime_s"),
        "reason": row.get("reason") or None,
    }


def _best_rung(rungs: list[dict[str, Any]]) -> dict[str, Any] | None:
    measured = [
        rung
        for rung in rungs
        if rung["status"] == "measured" and rung["val_acc"] is not None
    ]
    return max(measured, key=lambda rung: rung["val_acc"]) if measured else None


def _clears(bar: Any, rung: dict[str, Any] | None) -> bool:
    """Whether one rung's value clears the task bar in the bar's direction."""
    if bar is None or rung is None or rung["val_acc"] is None:
        return False
    return clears_task_bar(bar, {bar.metric_key: rung["val_acc"]})


def _is_plateau(rungs: list[dict[str, Any]]) -> bool:
    """Whether every measured rung landed on one number: the knob never bound."""
    measured = [
        rung
        for rung in rungs
        if rung["status"] == "measured" and rung["val_acc"] is not None
    ]
    return len(measured) > 1 and len({rung["val_acc"] for rung in measured}) == 1


def _ladder_record(
    spec_id: str,
    task: str,
    knob: tuple[str, float] | None,
    rungs: list[dict[str, Any]],
    confirm: dict[str, Any] | None,
    bar: Any,
) -> dict[str, Any]:
    """One credit's ladder record: the rungs, the best point and the verdict.

    A best point is not a claim: ``clears`` needs the confirmation seed too. A
    ladder whose three rungs landed on one number is a ``plateau`` -- the cell
    clears or misses the bar, but the knob it was swept on did not move it.
    """
    best = _best_rung(rungs)
    plateau = _is_plateau(rungs)
    confirmed = _clears(bar, confirm)
    if any(rung["status"] == "defect" for rung in rungs):
        verdict, reason = "defect", "a ladder point raised"
    elif knob is None:
        verdict, reason = "no-knob", "the credit law declares no ladder knob"
    elif best is None:
        verdict, reason = "refused", "the declared space refused every point"
    elif plateau and not confirmed:
        verdict, reason = "plateau", "every rung landed on one number"
    elif confirmed:
        verdict, reason = "clears", None
    elif _clears(bar, best):
        verdict, reason = "unconfirmed", "the best point did not reproduce at the pair"
    else:
        verdict, reason = "below-bar", "the best point is inside the bar"
    record: dict[str, Any] = {
        "kind": "ladder",
        "primitive": spec_id,
        "axis": spec_axis(spec_id),
        "task": task,
        "knob": None if knob is None else knob[0],
        "default": None if knob is None else knob[1],
        "rungs": rungs,
        "confirm": confirm,
        "best": best,
        "verdict": verdict,
        "reason": reason,
        "plateau": plateau,
        "confirmed": confirmed,
        "runs": len(rungs) + (1 if confirm is not None else 0),
    }
    record["replay"] = replay_hash(record)
    return record


def _run_w9(args: argparse.Namespace) -> list[dict[str, Any]]:
    """Run the P3 ladders and the two cost ceilings, one record per credit."""
    records: list[dict[str, Any]] = []
    stamp = int(time.time())
    with RecordStore(StoreConfig(path=W9_STORE)) as store:
        runs: dict[str, str] = {}
        for name, (axis, task, overrides) in W9_LADDER_BOXES.items():
            spec_id = _w9_spec_id(axis, name)
            coordinate = _w9_coordinate(task, axis, name, overrides)
            knob, points = _w9_points(spec_id, coordinate)
            print(f"\nladder {name} on {task} knob={knob}", flush=True)
            if args.dry_run:
                schedule = _schedule(task, args.device, W9_STEP_CAP)
                for factor, point in points:
                    reason = _refusal(point, task, schedule.param_budget)
                    print(
                        f"  point {factor:g} {'refused' if reason else 'legal'}"
                        f" {reason or ''}"
                    )
                continue
            bar = task_pass_bar(task)
            rungs: list[dict[str, Any]] = []
            for factor, point in points:
                run_id = f"todo112-w9-{name}-ladder-{stamp}"
                row = _run_cell(
                    point,
                    task,
                    run_id,
                    args.device,
                    W9_STEP_CAP,
                    seed=0,
                    fidelity="L0",
                    epochs=1,
                )
                _store_row(
                    store,
                    row,
                    args.device,
                    runs,
                    W9_STEP_CAP,
                    seed=0,
                    fidelity="L0",
                    epochs=1,
                )
                _print_row(row)
                rungs.append(
                    _rung(
                        factor,
                        0.0 if knob is None else knob[1] * factor,
                        row,
                    )
                )
            best = _best_rung(rungs)
            confirm = None
            if best is not None:
                run_id = f"todo112-w9-{name}-confirm-{stamp}"
                point = replace(
                    coordinate,
                    params={**coordinate.params, knob[0]: best["value"]}
                    if knob is not None
                    else coordinate.params,
                )
                row = _run_cell(
                    point,
                    task,
                    run_id,
                    args.device,
                    W9_STEP_CAP,
                    seed=W9_CONFIRM_SEED,
                    fidelity="L0",
                    epochs=1,
                )
                _store_row(
                    store,
                    row,
                    args.device,
                    runs,
                    W9_STEP_CAP,
                    seed=W9_CONFIRM_SEED,
                    fidelity="L0",
                    epochs=1,
                )
                _print_row(row)
                confirm = _rung(1.0, best["value"], row)
            record = _ladder_record(spec_id, task, knob, rungs, confirm, bar)
            records.append(record)
            print(
                f"  {record['verdict']}: best={None if record['best'] is None else round(record['best']['val_acc'], 4)}"
                f" bar={None if bar is None else round(bar.value, 4)}"
                f" confirmed={record['confirmed']}",
                flush=True,
            )
        for name, (axis, task, overrides) in W9_CEILING_BOXES.items():
            spec_id = _w9_spec_id(axis, name)
            coordinate = _w9_coordinate(task, axis, name, overrides)
            print(f"\nceiling {name} on {task} ceiling={W9_CEILING_S}s", flush=True)
            if args.dry_run:
                continue
            run_id = f"todo112-w9-{name}-ceiling-{stamp}"
            row = _run_cell(
                coordinate,
                task,
                run_id,
                args.device,
                1,
                seed=0,
                fidelity="L0",
                epochs=1,
            )
            _store_row(
                store, row, args.device, runs, 1, seed=0, fidelity="L0", epochs=1
            )
            _print_row(row)
            measured = row.get("walltime_s")
            walltime = (
                float(measured)
                if measured is not None and row["status"] == "measured"
                else None
            )
            record = {
                "kind": "ceiling",
                "primitive": spec_id,
                "axis": spec_axis(spec_id),
                "task": task,
                "steps": 1,
                "ceiling_s": W9_CEILING_S,
                "walltime_s": walltime,
                "status": row["status"],
                "reason": row.get("reason") or None,
                "verdict": (
                    "unmeasured"
                    if walltime is None
                    else "within-ceiling"
                    if walltime <= W9_CEILING_S
                    else "over-ceiling"
                ),
            }
            records.append(record)
            print(
                f"  {record['verdict']}: {walltime}s for 1 step"
                f" (ceiling {W9_CEILING_S}s) {record['reason'] or ''}",
                flush=True,
            )
    if not args.dry_run:
        W9_LADDER_PATH.parent.mkdir(parents=True, exist_ok=True)
        W9_LADDER_PATH.write_text(json.dumps(records, indent=1), encoding="utf-8")
    return records


def _p4_cells() -> Iterator[tuple[str, str, Coordinate, int]]:
    """Every credit on the same declared box, one coordinate per seed.

    ``_coordinate`` is the one source of the box: swapping only the credit
    keeps the reference and the arm at the same axes and params, which is the
    comparison the second rung reads.
    """
    for task in P4_TASKS:
        axes = _base_axes(task)
        for credit in P4_CREDITS:
            coordinate = _coordinate(
                {**axes, "credit": credit}, task_id=task, shape=task_shape(task)
            )
            for seed in P4_SEEDS:
                yield credit, task, coordinate, seed


def _p4_verdict(
    row: dict[str, Any], reference: Mapping[str, Any] | None
) -> dict[str, Any]:
    """One credit's rung verdict against the reference at the same box.

    ``within-factor`` is the pre-registered claim: accuracy within
    ``P4_ACCURACY_FACTOR`` of the reference and effort within
    ``P4_EFFORT_FACTOR`` of it. A credit that misses either bound is a
    coordinate result, and a credit that clears the bar on fewer than two
    seeds is a defect probe -- not an algorithm verdict.
    """
    acc, walltime = row["val_acc"], row["walltime_s"]
    if acc is None or walltime is None or reference is None:
        return {**row, "verdict": "unmeasured", "accuracy_ratio": None}
    reference_acc, reference_time = reference["val_acc"], reference["walltime_s"]
    accuracy_ratio = reference_acc / acc if acc > 0 else None
    effort_ratio = walltime / reference_time if reference_time else None
    match row["clears"], accuracy_ratio, effort_ratio:
        case clears, _, _ if clears < 2:
            verdict = "defect-probe"
        case _, None, _:
            verdict = "below-factor"
        case _, ratio, _ if ratio > P4_ACCURACY_FACTOR:
            verdict = "below-factor"
        case _, _, effort if effort is not None and effort > P4_EFFORT_FACTOR:
            verdict = "over-effort"
        case _:
            verdict = "within-factor"
    return {
        **row,
        "verdict": verdict,
        "accuracy_ratio": accuracy_ratio,
        "effort_ratio": effort_ratio,
    }


def _p4_summary(cells: list[dict[str, Any]], task: str, credit: str) -> dict[str, Any]:
    """The mean over a credit's seeds: one seed is a cell, not a rung.

    A defect cell carries no number: the mean is read over the seeds that
    measured, and the row keeps their count so a blocked box cannot look
    like a mean over three.
    """
    measured = [cell for cell in cells if cell["status"] == "measured"]
    fields = ("val_acc", "walltime_s")
    mean = {
        field: (
            sum(cell[field] for cell in measured) / len(measured) if measured else None
        )
        for field in fields
    }
    return {
        "task": task,
        "credit": credit,
        "seeds": [cell["seed"] for cell in cells],
        "val_acc": mean["val_acc"],
        "walltime_s": mean["walltime_s"],
        "clears": sum(cell["clears"] for cell in cells),
        "measured": len(measured),
        "defects": sum(1 for cell in cells if cell["status"] == "defect"),
    }


def _run_p4(args: argparse.Namespace) -> list[dict[str, Any]]:
    """Run the second SEC rung: four credits, one box, three seeds."""
    rows: list[dict[str, Any]] = []
    stamp = int(time.time())
    with RecordStore(StoreConfig(path=P4_STORE)) as store:
        runs: dict[str, str] = {}
        for credit, task, coordinate, seed in _p4_cells():
            schedule = _schedule(task, args.device, seed=seed)
            reason = _refusal(coordinate, task, schedule.param_budget)
            row: dict[str, Any] = {
                "task": task,
                "credit": credit,
                "seed": seed,
                "status": "refused" if reason is not None else "measured",
                "clears": 0,
                "reason": reason or "",
            }
            print(f"{task:12} {credit:18} seed={seed} {row['status']}", flush=True)
            if reason is None and not args.dry_run:
                run_id = f"todo112-p4-{task}-{credit}-{seed}-{stamp}"
                measured = _run_cell(
                    coordinate, task, run_id, args.device, None, seed=seed
                )
                _store_row(store, measured, args.device, runs, None, seed=seed)
                _print_row(measured)
                row.update(
                    status=measured["status"],
                    val_acc=measured.get("metric_value"),
                    walltime_s=measured.get("walltime_s"),
                    clears=1 if measured.get("clears_bar") else 0,
                    reason=measured.get("reason") or "",
                )
            rows.append(row)
    if args.dry_run:
        return rows
    by_credit = {
        (task, credit): _p4_summary(cells, task, credit)
        for task in P4_TASKS
        for credit in P4_CREDITS
        for cells in [
            [row for row in rows if (row["task"], row["credit"]) == (task, credit)]
        ]
    }
    records = []
    for task in P4_TASKS:
        reference = by_credit[task, "gradient"]
        if reference["defects"]:
            # The reference itself raised: the rung has no ruler on this task,
            # so the whole task is blocked by the reference's defect string.
            records.extend(
                {
                    "task": task,
                    "credit": credit,
                    "verdict": "blocked",
                    "reason": "the reference raised on this task",
                    "accuracy_ratio": None,
                }
                for credit in P4_CREDITS
                if credit != "gradient"
            )
            print(f"{task:12} blocked: the reference raised", flush=True)
            continue
        for credit in P4_CREDITS:
            if credit == "gradient":
                continue
            record = _p4_verdict(by_credit[task, credit], reference)
            records.append(record)
            print(
                f"{task:12} {credit:18} {record['verdict']:14} "
                f"acc={record['val_acc']} ratio={record['accuracy_ratio']} "
                f"effort={record['effort_ratio']} clears={record['clears']}",
                flush=True,
            )
    P4_LADDER_PATH.parent.mkdir(parents=True, exist_ok=True)
    P4_LADDER_PATH.write_text(json.dumps(records, indent=1), encoding="utf-8")
    return records


def _run_cell(
    coordinate: Coordinate,
    task: str,
    run_id: str,
    device: str,
    step_cap: int | None = None,
    *,
    seed: int = 0,
    fidelity: Fidelity = "L0",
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
    fidelity: Fidelity = "L0",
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
        "--block",
        choices=["c1", "c2", "c3", "c4", "w9", "p4", "all"],
        default="all",
    )
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args(argv)
    seed_all_registries()

    blocks = (
        ["c1", "c2", "c3", "c4", "w9", "p4"] if args.block == "all" else [args.block]
    )
    for block in blocks:
        if block == "p4":
            started = time.perf_counter()
            records = _run_p4(args)
            if not args.dry_run:
                kinds = Counter(record["verdict"] for record in records)
                print(
                    f"\np4: {len(records)} record(s), {dict(kinds)}, "
                    f"{time.perf_counter() - started:.1f}s"
                )
            continue
        if block == "w9":
            started = time.perf_counter()
            records = _run_w9(args)
            if not args.dry_run:
                kinds = Counter(record["verdict"] for record in records)
                print(
                    f"\nw9: {len(records)} record(s), {dict(kinds)}, "
                    f"{time.perf_counter() - started:.1f}s"
                )
            continue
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
