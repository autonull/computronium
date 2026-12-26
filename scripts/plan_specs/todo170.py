"""TODO170 declarative plan spec: valid bars, direction-gated contrasts, watchdogs."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import Coordinate
from computronium.measure.claims import margin_for
from computronium.measure.systems import arm, reference_system
from scripts.preflight import n_max_for

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from scripts.plan import PlanBuilder

PLAN_ID = "todo170"
PROTEINS_MAJORITY = 133 / 223
MUTAG_MAJORITY = 25 / 38
PROTEINS_BAR = 0.6009
MUTAG_BAR = 0.675
PLASTICITY_ARMS = ("rule_state", "substrate_coupled")
LEAD_D: tuple[tuple[str, str, str], ...] = (
    ("muon", "memristor_simulation", "t5_walltime_pilot_muon_memristor_simulation"),
    ("muon", "sequential_mnist", "t5_walltime_pilot_muon_sequential_mnist"),
    ("ortho_adam", "spiking_mnist", "t5_walltime_pilot_ortho_adam_spiking_mnist"),
)
T1_MARGIN = round(PROTEINS_BAR - PROTEINS_MAJORITY + 0.01, 6)
T3_MARGIN = round(MUTAG_BAR - MUTAG_MAJORITY + 0.01, 6)
T2_MARGIN_PROTEINS = max(margin_for("proteins"), 0.01)
T2_MARGIN_MUTAG = 0.03
T4_TASK = "copy_task"
T4_MARGIN = margin_for(T4_TASK)
T5_MARGIN = 0.01
T5_MAX_PILOT_S = 900.0


def _as_dict(system: Coordinate) -> dict[str, object]:
    return dict(system.to_dict())


def _schedule_free(ref: Coordinate) -> Coordinate:
    return replace(arm(ref, "update", "schedule_free"), params={**ref.params})


def _n_list(
    rows: Sequence[Mapping[str, object]],
    task: str,
    treat: Coordinate,
    ref: Coordinate,
    margin: float,
    *,
    cap: int,
) -> int:
    return int(
        n_max_for(rows, task, _as_dict(treat), _as_dict(ref), margin, cap=cap)[
            "per_list"
        ]
    )


def defect_seed() -> list[dict[str, object]]:
    return [
        {
            "id": "T170-00",
            "task": "toolchain",
            "system": "scripts/plan.py,scripts/contrasts.py,scripts/preflight.py,scripts/campaign.py",
            "symptom": "plan/contrast scripts forked per TODO; dead confirms still launched",
            "rung_reached": 0,
            "classification": "defect",
            "named_mechanism": "no generic spec-driven generator or declarative direction gate",
            "failing_test_path": "tests/integration/test_todo170_toolchain.py",
            "fix_plan": "scripts/plan.py + scripts/plan_specs/ + scripts/contrasts.py report + scripts/preflight.py + campaign requires",
            "verification_criterion": "locks green, TODO169 plan round-trips, gated confirm skipped on pilot failure",
            "cost": "0 rows",
            "status": "queued",
        },
        {
            "id": "G170-01",
            "task": "graph_classification,proteins",
            "system": "primary_pass_bar",
            "symptom": "proteins bar 0.5964 <= 133/223 majority 0.596413",
            "rung_reached": 0,
            "classification": "defect",
            "named_mechanism": "declared pass_bar without a majority/resolution check",
            "failing_test_path": "tests/integration/test_todo170_graph_bars.py",
            "fix_plan": "re-derive proteins bar 0.6009 strictly above majority; add test_graph_bars_above_majority.py and preflight gate",
            "verification_criterion": "positive control strictly above new bar; no constant-majority pass",
            "cost": "0 rows",
            "status": "queued",
        },
        {
            "id": "G170-02",
            "task": "proteins,graph_classification",
            "system": "update=schedule_free vs euclidean (credit=gradient)",
            "symptom": "C2 effect -0.0026, mde 0.0277 > 0.01 on MUTAG's 38-graph split",
            "rung_reached": 2,
            "classification": "coordinate_result",
            "named_mechanism": "38-graph ruler cannot resolve 0.01 at 10 paired seeds",
            "failing_test_path": "tests/integration/test_todo170_graph_bars.py",
            "fix_plan": "direction pilots on proteins (223 graphs) and MUTAG at declared 0.03 margin; requires gate",
            "verification_criterion": "powered verdict or parked clause with measured seed cost",
            "cost": "~40 rows",
            "status": "queued",
        },
        {
            "id": "G170-03",
            "task": "graph_classification,proteins",
            "system": "CAP-03 positive control",
            "symptom": "C3 adafactor step_size=0.05 positive control -0.1009, mde 0.1195",
            "rung_reached": 2,
            "classification": "coordinate_result",
            "named_mechanism": "control box selected on torch.manual_seed, not run_experiment seeding",
            "failing_test_path": "tests/integration/test_todo170_graph_bars.py",
            "fix_plan": "rung-2 control screen under harness seeder; frozen 3+3 confirm above bar",
            "verification_criterion": "positive control strictly above re-derived bar with mde <= declared margin",
            "cost": "~30 rows",
            "status": "queued",
        },
        {
            "id": "G170-04",
            "task": "split_mnist,copy_task",
            "system": "plasticity.rule_state,plasticity.substrate_coupled",
            "symptom": "C4 split_mnist val_acc ~0.999 for all arms; effect 0.0, mde 0.0002",
            "rung_reached": 0,
            "classification": "coordinate_result",
            "named_mechanism": "ruler ceiling; headroom absent",
            "failing_test_path": "tests/integration/test_todo170_toolchain.py",
            "fix_plan": "preflight headroom scan selects copy_task; 5+5 paired confirm vs null",
            "verification_criterion": "powered verdict or n_max on a ruler with headroom",
            "cost": "~36 rows",
            "status": "queued",
        },
        {
            "id": "G170-05",
            "task": "memristor_simulation,sequential_mnist,spiking_mnist",
            "system": "update=muon,update=ortho_adam",
            "symptom": "C6 confirms n=0 after 600 s watchdog; rows measured at 300-420 s",
            "rung_reached": 0,
            "classification": "coordinate_result",
            "named_mechanism": "600 s per-result instrument timeout vs measured pilot cost",
            "failing_test_path": "tests/integration/test_todo170_toolchain.py",
            "fix_plan": "1-row walltime pilot -> per-result timeout and stage watchdog 2x measured pilot -> frozen n_max confirm",
            "verification_criterion": "attributable verdict, n_max or watchdog with measured numbers",
            "cost": "~60 rows",
            "status": "queued",
        },
        {
            "id": "H170",
            "task": "hygiene",
            "system": "tests/integration/test_lazy_compiled_settle.py,computronium/ontology/dynamics/_dynamics.py",
            "symptom": "2 failing legacy locks",
            "rung_reached": 0,
            "classification": "defect",
            "named_mechanism": "unseeded torch.randn at test_lazy_compiled_settle.py:107; hand-written while loop at _dynamics.py:3828",
            "failing_test_path": "tests/property/test_rng_seed_lock.py,tests/property/test_settle_driver_lock.py",
            "fix_plan": "seed locally; route chunk loop through run_settle_loop",
            "verification_criterion": "both legacy locks green",
            "cost": "0 rows",
            "status": "queued",
        },
    ]


def contrasts(rows: Sequence[Mapping[str, object]]) -> dict[str, object]:
    gref = reference_system("graph_classification", device="cuda")
    pref = reference_system("proteins", device="cuda")
    return {
        "T0": {
            "tasks": ["graph_classification", "proteins"],
            "ruler": "bar > majority; margin >= max(margin_for, 1/resolution); reference ruler in [bar, 0.95]",
            "margin": None,
            "n_per_arm": 0,
            "stop": "preflight PASS / fix",
        },
        "T1": {
            "tasks": ["proteins"],
            "treatment": "CAP-03 positive control vs euclidean on re-derived bar",
            "reference": "euclidean",
            "ruler": "val_acc:maximize",
            "margin": T1_MARGIN,
            "n_per_arm": 6,
            "requires": {
                "pilot": "t1_control_screen_proteins",
                "min_effect": T1_MARGIN,
            },
            "stop": "verdict",
        },
        "T2": {
            "tasks": ["proteins", "graph_classification"],
            "treatment": "schedule_free + gradient (matched step size)",
            "reference": "euclidean + gradient",
            "ruler": "val_acc:maximize",
            "margin": {
                "proteins": T2_MARGIN_PROTEINS,
                "graph_classification": T2_MARGIN_MUTAG,
            },
            "n_per_arm": {
                t: _n_list(
                    rows,
                    t,
                    _schedule_free(ref),
                    ref,
                    T2_MARGIN_PROTEINS if t == "proteins" else T2_MARGIN_MUTAG,
                    cap=40,
                )
                for t, ref in (("proteins", pref), ("graph_classification", gref))
            },
            "requires": {
                "proteins": "t2_pilot_proteins",
                "graph_classification": "t2_pilot_mutag",
            },
            "stop": "direction pilot -> verdict / n_max / parked clause",
        },
        "T3": {
            "tasks": ["graph_classification"],
            "treatment": "rung-2 selected positive control (schedule_free) vs euclidean",
            "reference": "euclidean",
            "ruler": "val_acc:maximize",
            "margin": T3_MARGIN,
            "n_per_arm": 6,
            "requires": {"pilot": "t3_control_screen_mutag", "min_effect": T3_MARGIN},
            "stop": "verdict",
        },
        "T4": {
            "tasks": [T4_TASK],
            "treatment": list(PLASTICITY_ARMS),
            "reference": "null",
            "ruler": "val_acc:maximize (headroom scan)",
            "margin": T4_MARGIN,
            "n_per_arm": 10,
            "requires": {"pilot": "t4_headroom_pilot_copy_task", "min_effect": 0.0},
            "stop": "verdict / n_max",
        },
        "T5": {
            "tasks": [t for _, t, _ in LEAD_D],
            "treatment": [f"update={v}" for v, _, _ in LEAD_D],
            "reference": "euclidean",
            "ruler": "val_acc:maximize",
            "margin": T5_MARGIN,
            "n_per_arm": {
                t: _n_list(
                    rows,
                    t,
                    arm(reference_system(t, device="cuda"), "update", v),
                    reference_system(t, device="cuda"),
                    T5_MARGIN,
                    cap=50,
                )
                for v, t, _ in LEAD_D
            },
            "requires": {
                pilot: {"max_pilot_s": T5_MAX_PILOT_S} for _, _, pilot in LEAD_D
            },
            "stop": "verdict / n_max / watchdog",
        },
    }


def build(builder: PlanBuilder) -> dict[str, object]:
    rows = builder.rows
    gref = reference_system("graph_classification", device="cuda")
    pref = reference_system("proteins", device="cuda")

    # Rung 2: control stability screens under the run_experiment seeder.
    proteins_controls = [
        arm(pref, "credit", "score_function"),
        replace(
            arm(pref, "update", "mean_norm"),
            params={**pref.params, "update.step_size": 0.001},
        ),
        replace(
            arm(pref, "update", "adafactor"),
            params={**pref.params, "update.step_size": 0.001},
        ),
        pref,
    ]
    builder.add(
        "t1_control_screen_proteins",
        "proteins",
        proteins_controls,
        seeds=(0, 1, 2),
        hypothesis="T1-control-screen",
        note="rung 2: CAP-03 positive control screen under harness seeder",
    )
    mutag_controls = [
        _schedule_free(gref),
        replace(
            arm(gref, "update", "adafactor"),
            params={**gref.params, "update.step_size": 0.05},
        ),
        gref,
    ]
    builder.add(
        "t3_control_screen_mutag",
        "graph_classification",
        mutag_controls,
        seeds=(0, 1, 2),
        hypothesis="T3-control-screen",
        note="rung 2: MUTAG positive control screen under harness seeder",
    )

    # Rung 2: F1 graph direction pilots.
    sf_proteins, sf_mutag = _schedule_free(pref), _schedule_free(gref)
    builder.add(
        "t2_pilot_proteins",
        "proteins",
        [sf_proteins, pref],
        seeds=(0, 1),
        hypothesis="T2-F1-direction-proteins",
        note="direction pilot on 223-graph split; 0.01 resolution",
    )
    builder.add(
        "t2_pilot_mutag",
        "graph_classification",
        [sf_mutag, gref],
        seeds=(0, 1),
        hypothesis="T2-F1-direction-mutag",
        note="direction pilot on 38-graph split; declared 0.03 margin",
    )

    # Rung 2: CAP-06 headroom pilot on copy_task.
    cref = reference_system(T4_TASK, device="cuda")
    cnull = arm(cref, "plasticity", "null")
    t4_arms = [arm(cref, "plasticity", v) for v in PLASTICITY_ARMS] + [cnull]
    builder.add(
        "t4_headroom_pilot_copy_task",
        T4_TASK,
        t4_arms,
        seeds=(0, 1),
        hypothesis="T4-CAP06-headroom",
        note="rung 2: headroom task direction pilot on copy_task",
    )

    # Rung 0: one-row walltime pilots to derive per-result timeouts and watchdogs.
    for value, task, pilot_id in LEAD_D:
        ref = reference_system(task, device="cuda")
        builder.add(
            pilot_id,
            task,
            [arm(ref, "update", value)],
            seeds=(0,),
            hypothesis=f"T5-walltime-{value}-{task}",
            note="rung 0: 1-row walltime pilot for 2x timeout and stage watchdog",
        )

    # Direction-gated confirms.
    t1_treat = proteins_controls[0]
    builder.add(
        "t1_proteins_positive_control",
        "proteins",
        [t1_treat, pref],
        kind="confirm",
        confirm_seeds=builder.seeds(
            "t1_proteins_positive_control",
            "proteins",
            [t1_treat.cell_key(), pref.cell_key()],
            3,
        ),
        margin=T1_MARGIN,
        hypothesis="T1-CAP03-positive-control-proteins",
        note="CAP-03 positive control strictly above re-derived proteins bar",
        requires={
            "pilot": "t1_control_screen_proteins",
            "metric": "val_acc",
            "min_effect": T1_MARGIN,
        },
    )
    t3_treat = mutag_controls[0]
    builder.add(
        "t3_mutag_positive_control",
        "graph_classification",
        [t3_treat, gref],
        kind="confirm",
        confirm_seeds=builder.seeds(
            "t3_mutag_positive_control",
            "graph_classification",
            [t3_treat.cell_key(), gref.cell_key()],
            3,
        ),
        margin=T3_MARGIN,
        hypothesis="T3-CAP03-positive-control-mutag",
        note="MUTAG positive control strictly above majority bar",
        requires={
            "pilot": "t3_control_screen_mutag",
            "metric": "val_acc",
            "min_effect": T3_MARGIN,
        },
    )
    for task, treat, ref, margin, pilot_id in (
        ("proteins", sf_proteins, pref, T2_MARGIN_PROTEINS, "t2_pilot_proteins"),
        ("graph_classification", sf_mutag, gref, T2_MARGIN_MUTAG, "t2_pilot_mutag"),
    ):
        sid = f"t2_confirm_{task}"
        per_list = _n_list(rows, task, treat, ref, margin, cap=40)
        builder.add(
            sid,
            task,
            [treat, ref],
            kind="confirm",
            confirm_seeds=builder.seeds(
                sid, task, [treat.cell_key(), ref.cell_key()], per_list
            ),
            margin=margin,
            hypothesis=f"T2-F1-{task}",
            note=f"matched step size; n_max per_list={per_list}",
            requires={"pilot": pilot_id, "metric": "val_acc", "min_effect": 0.0001},
        )
    builder.add(
        "t4_copy_task_plasticity_evidence",
        T4_TASK,
        t4_arms,
        kind="confirm",
        confirm_seeds=builder.seeds(
            "t4_copy_task_plasticity_evidence",
            T4_TASK,
            [s.cell_key() for s in t4_arms],
            5,
        ),
        margin=T4_MARGIN,
        hypothesis="T4-CAP06-task-evidence",
        note="rule_state and substrate_coupled vs null on headroom ruler, 5+5 paired seeds",
        requires={
            "pilot": "t4_headroom_pilot_copy_task",
            "metric": "val_acc",
            "min_effect": 0.0,
        },
    )
    for value, task, pilot_id in LEAD_D:
        ref = reference_system(task, device="cuda")
        treat = arm(ref, "update", value)
        sid = f"t5_confirm_{value}_{task}"
        per_list = _n_list(rows, task, treat, ref, T5_MARGIN, cap=50)
        builder.add(
            sid,
            task,
            [treat, ref],
            kind="confirm",
            confirm_seeds=builder.seeds(
                sid, task, [treat.cell_key(), ref.cell_key()], per_list
            ),
            margin=T5_MARGIN,
            hypothesis=f"T5-{value}-{task}",
            note=f"2x measured pilot watchdog, n_max per_list={per_list}",
            requires={"pilot_walltime": pilot_id, "max_pilot_s": T5_MAX_PILOT_S},
        )

    return {
        "budget": {
            "pass0": 0,
            "pass1": 0,
            "pass2": 300,
            "pass3": 40,
            "pass4": 0,
            "total": 340,
        },
        "coverage": {"gate": "coverage", "results_budget": 5000, "workers": 4},
        "defect_queue": defect_seed(),
        "preregistered_contrasts": contrasts(rows),
    }
