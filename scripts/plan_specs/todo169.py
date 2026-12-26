"""TODO169 declarative plan spec: capabilities, C1 family and LEAD-D."""

from __future__ import annotations

import math
import statistics
from dataclasses import replace
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import Coordinate
from computronium.measure.claims import margin_for, paired_stats
from computronium.measure.systems import (
    arm,
    coordinate_for,
    reference_system,
    ruler_for,
)
from scripts.analyze import _pairs

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from scripts.plan import PlanBuilder

PLAN_ID = "todo169"
CONTINUAL_TASKS = ("split_mnist", "permuted_mnist")
CONTINUAL_ARMS = (
    "lwf",
    "replay",
    "elastic_consolidation",
    "synaptic_intelligence",
)
PLASTICITY_ARMS = ("rule_state", "substrate_coupled")
LEAD_D: tuple[tuple[str, str, str, str], ...] = (
    ("muon", "memristor_simulation", "update", "muon"),
    ("muon", "sequential_mnist", "update", "muon"),
    ("ortho_adam", "spiking_mnist", "update", "ortho_adam"),
)
C1_MARGIN = 0.05
C6_MARGIN = 0.01
SI_LADDER = (0.1, 1.0, 10.0)
CAP07_LADDER = (0.001, 0.01, 0.1)
CAP06_LADDER = (0.001, 0.01, 0.1)
CAP03_LADDER = (0.001, 0.00316, 0.01)


def _as_dict(system: Coordinate) -> dict[str, object]:
    return dict(system.to_dict())


def _pepita_power_gate(rows: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Measure the existing pepita paired MDE before spending new seeds."""
    task = "char_ngram"
    group = [r for r in rows if r["task"] == task]
    ref = reference_system(task, device="cuda")
    treat = arm(ref, "credit", "pepita")
    stats = paired_stats(_pairs(group, _as_dict(treat), _as_dict(ref)))
    mde = stats["mde"]
    powered = mde is not None and mde <= 1.35
    return {
        "id": "PEPITA-POWER-GATE",
        "task": task,
        "system": "credit=pepita",
        "margin": 1.35,
        "n_pairs": stats["n"],
        "effect": stats["effect"],
        "mde": mde,
        "powered": powered,
        "decision": "park as powered exploratory coordinate result"
        if powered
        else "run C6 confirm with fresh seeds",
    }


def _n_max(
    rows: Sequence[Mapping[str, object]], task: str, value: str
) -> tuple[int, int]:
    """Preregistered n_max = clamp(ceil(7.85*(s/m)^2), 5, 50) and per-list size."""
    m = C6_MARGIN
    ref = reference_system(task, device="cuda")
    treat = arm(ref, "update", value)
    diffs = _pairs(
        [r for r in rows if r["task"] == task], _as_dict(treat), _as_dict(ref)
    )
    sd = statistics.stdev(diffs) if len(diffs) > 1 else 0.01
    n_max = max(5, min(50, math.ceil(7.85 * (sd / m) ** 2)))
    return n_max, max(3, math.ceil(n_max / 2))


def defect_seed() -> list[dict[str, object]]:
    return [
        {
            "id": "CAP-03",
            "task": "graph_classification",
            "system": "every_option_systems(graph_classification)",
            "symptom": "213/213 ok rows score 0.6578947368 = majority baseline = primary_pass_bar",
            "rung_reached": 0,
            "classification": "capability_gap",
            "named_mechanism": "primary_pass_bar equals the 38-graph MUTAG majority rate (gate defect), and LabelChannelSystem requires one label per input row rather than one per graph",
            "failing_test_path": "tests/integration/test_todo168_sec03.py",
            "fix_plan": "learnable graph label channel + broadcast alignment + re-derived pass bar strictly above majority; regenerate capability.json",
            "verification_criterion": "positive control strictly above new bar; label-channel credit composes; no constant-majority rows",
            "cost": "37 newly legal graph cells",
            "status": "queued",
        },
        {
            "id": "CAP-06",
            "task": "multiple",
            "system": "plasticity.rule_state,plasticity.substrate_coupled",
            "symptom": "two declared plasticity primitives unavailable in comp capabilities",
            "rung_reached": 0,
            "classification": "capability_gap",
            "named_mechanism": "RuleStatePlasticity has no modulate(); SubstrateCoupledPlasticity returns empty psi and never exposes substrate-owned sigma to the standard step",
            "failing_test_path": "tests/integration/test_todo168_sec06.py",
            "fix_plan": "implement modulate + sigma coupling; remove GAPS rows; add C73/C74 invariant tests; regenerate capability freeze",
            "verification_criterion": "0 unavailable primitives; 77/77 standalone parity; one-step fingerprint differs from null",
            "cost": "72 candidate entries",
            "status": "queued",
        },
        {
            "id": "CAP-07",
            "task": "split_mnist,permuted_mnist",
            "system": "update.lwf,update.replay",
            "symptom": "LwF/replay exist in core.continual but are absent from the 6-axis update path",
            "rung_reached": 0,
            "classification": "capability_gap",
            "named_mechanism": "6-axis boundary calls only consolidate/start_task; no previous-model logits or replay batches reach ParameterUpdate",
            "failing_test_path": "tests/integration/test_todo169_lwf_replay_update.py",
            "fix_plan": "ParameterUpdateConfig.lwf()/.replay(), @update_backend classes with declared CAPABILITY_FLAGS, seam wiring, _UPDATE_PRIMS rows and locks",
            "verification_criterion": "registry/export/wiring locks green; 5-arm matched continual family decided",
            "cost": "72 candidate entries",
            "status": "queued",
        },
        {
            "id": "TUNE-SI",
            "task": "split_mnist,permuted_mnist",
            "system": "update=synaptic_intelligence",
            "symptom": "SI harms retention at default si_lambda",
            "rung_reached": 0,
            "classification": "coordinate_result",
            "named_mechanism": "penalty axis untuned after SEC-02 numerical fix",
            "failing_test_path": "tests/integration/test_si_importance_bounded_at_small_delta.py",
            "fix_plan": "3-point si_lambda ladder, direction pilot, frozen confirm if direction clears 0.05; else park at default box",
            "verification_criterion": "C5 decided with mde <= 0.05 or parked box",
            "cost": "~56 rows",
            "status": "queued",
        },
        {
            "id": "LEAD-D",
            "task": "char_ngram,memristor_simulation,sequential_mnist,spiking_mnist",
            "system": "credit=pepita,update=muon,update=ortho_adam",
            "symptom": "pepita below margin; muon n=1; ortho_adam watchdog-cut",
            "rung_reached": 0,
            "classification": "coordinate_result",
            "named_mechanism": "unequal effort / 300s watchdog vs measured pilot cost",
            "failing_test_path": "tests/integration/test_todo168_sec05.py",
            "fix_plan": "power-gate existing pepita rows first; rungs 0-2 + 2x pilot watchdog with preregistered n_max",
            "verification_criterion": "C6 decided with mde <= 0.01 or powered-null park",
            "cost": "~64 rows",
            "status": "queued",
        },
    ]


def contrasts(
    rows: Sequence[Mapping[str, object]],
    *,
    graph_bar: float,
    graph_majority: float,
    si_lambda: float | None = None,
    c4_task: str | None = None,
) -> dict[str, object]:
    metric, direction, _ = ruler_for("graph_classification")
    _ = metric, direction
    return {
        "C1": {
            "tasks": list(CONTINUAL_TASKS),
            "treatment": list(CONTINUAL_ARMS),
            "reference": "euclidean",
            "ruler": ["avg_forgetting:minimize", "mean_final_acc:maximize"],
            "margin": C1_MARGIN,
            "n_per_arm": 10,
            "stop": "verdict / n_max",
        },
        "C2": {
            "tasks": ["graph_classification"],
            "treatment": "schedule_free + gradient (matched step size)",
            "reference": "euclidean + gradient",
            "ruler": "val_acc:maximize + log-variance ratio bootstrap CI",
            "margin": max(margin_for("graph_classification"), 0.01),
            "n_per_arm": 10,
            "stop": "verdict / n_max (after direction pilot)",
        },
        "C3": {
            "tasks": ["graph_classification"],
            "treatment": "CAP-03 positive control",
            "reference": "euclidean",
            "ruler": "val_acc:maximize",
            "margin": round(graph_bar - graph_majority + 0.01, 6),
            "n_per_arm": 6,
            "stop": "verdict",
        },
        "C4": {
            "tasks": [c4_task] if c4_task else [],
            "treatment": list(PLASTICITY_ARMS),
            "reference": "null",
            "ruler": "task ruler",
            "margin": margin_for(c4_task) if c4_task else None,
            "n_per_arm": 10,
            "stop": "verdict / n_max (after rung 2)",
        },
        "C5": {
            "tasks": list(CONTINUAL_TASKS),
            "treatment": f"synaptic_intelligence si_lambda={si_lambda}"
            if si_lambda is not None
            else "best si_lambda from ladder",
            "reference": "synaptic_intelligence (default si_lambda)",
            "ruler": ["avg_forgetting:minimize", "mean_final_acc:maximize"],
            "margin": C1_MARGIN,
            "n_per_arm": 10,
            "stop": "verdict / parked box",
        },
        "C6": {
            "tasks": [t for _, t, _, _ in LEAD_D],
            "treatment": [f"update={v}" for _, _, _, v in LEAD_D],
            "reference": "euclidean",
            "ruler": "val_acc:maximize",
            "margin": C6_MARGIN,
            "n_max": {t: _n_max(rows, t, v) for _, t, _, v in LEAD_D},
            "stop": "verdict / n_max / powered-null park",
        },
        "pepita_power_gate": _pepita_power_gate(rows),
    }


def build(builder: PlanBuilder) -> dict[str, object]:
    rows = builder.rows

    # Rung 0-2: CAP-06 plasticity primitives (one epoch then knob ladder).
    cap06_task = "split_mnist"
    ref = reference_system(cap06_task, device="cuda")
    null = arm(ref, "plasticity", "null")
    cap06_rung1 = [arm(ref, "plasticity", v) for v in PLASTICITY_ARMS] + [null]
    builder.add(
        "rung1_cap06_plasticity",
        cap06_task,
        cap06_rung1,
        seeds=(0,),
        epochs=1,
        hypothesis="CAP-06-rung1",
        note="rung 1: 1 epoch/1 seed on added plasticity primitives",
    )
    cap06_ladder: list[Coordinate] = [null]
    for value in PLASTICITY_ARMS:
        base = arm(ref, "plasticity", value)
        cap06_ladder.append(base)
        for step in CAP06_LADDER:
            cap06_ladder.append(
                replace(base, params={**base.params, "update.step_size": step})
            )
    builder.add(
        "rung2_cap06_ladder",
        cap06_task,
        cap06_ladder,
        seeds=(0, 1),
        hypothesis="CAP-06-rung2",
        note="3-point step_size ladder on rule_state and substrate_coupled",
    )

    # Rung 0-2: CAP-07 LwF/replay on both continual tasks.
    for task in CONTINUAL_TASKS:
        ref = reference_system(task, device="cuda")
        eu = arm(ref, "update", "euclidean")
        rung1 = [arm(ref, "update", v) for v in ("lwf", "replay")] + [eu]
        builder.add(
            f"rung1_cap07_{task}",
            task,
            rung1,
            seeds=(0,),
            epochs=1,
            hypothesis="CAP-07-rung1",
            note="rung 1: 1 epoch/1 seed on lwf and replay",
        )
        ladder: list[Coordinate] = [eu]
        for value in ("lwf", "replay"):
            base = arm(ref, "update", value)
            ladder.append(base)
            for step in CAP07_LADDER:
                ladder.append(
                    replace(base, params={**base.params, "update.step_size": step})
                )
        builder.add(
            f"rung2_cap07_{task}",
            task,
            ladder,
            seeds=(0, 1),
            hypothesis="CAP-07-rung2",
            note="3-point step_size ladder on lwf and replay",
        )

    # C1: matched 6-axis continual family (frozen at Pass 0).
    for task in CONTINUAL_TASKS:
        axes = {**reference_system(task, device="cuda").to_dict()}
        axes.update({"update": "euclidean", "plasticity": "null"})
        ref = coordinate_for(axes, task, device="cuda")
        arms = [arm(ref, "update", v) for v in CONTINUAL_ARMS] + [ref]
        hashes = [s.cell_key() for s in arms]
        seeds = builder.seeds(f"c1_family_{task}", task, hashes, 5)
        builder.add(
            f"c1_family_{task}",
            task,
            arms,
            kind="confirm",
            confirm_seeds=seeds,
            margin=C1_MARGIN,
            hypothesis="C1-matched-6axis-continual-family",
            note="5-arm matched box, 5+5 fresh paired seeds, 5 continual sub-tasks",
            continual_tasks=5,
        )

    # C6: LEAD-D with preregistered power-gate n_max (frozen at Pass 0).
    for value, task, _, _ in LEAD_D:
        ref = reference_system(task, device="cuda")
        treat = arm(ref, "update", value)
        _, per_list = _n_max(rows, task, value)
        hashes = [treat.cell_key(), ref.cell_key()]
        seeds = builder.seeds(f"c6_lead_d_{value}_{task}", task, hashes, per_list)
        builder.add(
            f"c6_lead_d_{value}_{task}",
            task,
            [treat, ref],
            kind="confirm",
            confirm_seeds=seeds,
            margin=C6_MARGIN,
            hypothesis=f"C6-{value}-{task}",
            note=f"2x measured pilot watchdog, n_max={_n_max(rows, task, value)[0]}",
        )

    # TUNE-SI: 3-point si_lambda ladder (direction pilot before C5).
    for task in CONTINUAL_TASKS:
        ref = reference_system(task, device="cuda")
        si = arm(ref, "update", "synaptic_intelligence")
        ladder = [si]
        for lam in SI_LADDER:
            ladder.append(replace(si, params={**si.params, "update.si_lambda": lam}))
        builder.add(
            f"tune_si_lambda_{task}",
            task,
            ladder,
            seeds=(0, 1),
            hypothesis="TUNE-SI-ladder",
            note="3-point si_lambda ladder, 2 paired seeds; exploration only",
        )

    # Pass 1 deferred stages: depend on the new graph bar, SI ladder and rung 2.
    c4_task = "split_mnist"
    si_lambda: float | None = None
    graph_bar = float(ruler_for("graph_classification")[2] or 0.0)
    graph_majority = 25 / 38
    if builder.phase == "pass1":
        # CAP-03 rung 0-2 on the learnable graph label channel.
        gref = reference_system("graph_classification", device="cuda")
        graph_bar = float(ruler_for("graph_classification")[2] or 0.0)
        graph_ladder: list[Coordinate] = [gref]
        for step in CAP03_LADDER:
            graph_ladder.append(
                replace(gref, params={**gref.params, "update.step_size": step})
            )
        builder.add(
            "rung2_cap03_graph_classification",
            "graph_classification",
            graph_ladder,
            seeds=(0, 1),
            hypothesis="CAP-03-rung2",
            note="rung 2: 3-point step_size ladder on learnable graph labels",
        )
        # C2 direction pilot + confirm; C3 positive control.
        sf = arm(gref, "update", "schedule_free")
        sf = replace(sf, params={**gref.params})
        builder.add(
            "c2_f1_graph_pilot",
            "graph_classification",
            [sf, gref],
            seeds=(0, 1),
            hypothesis="C2-F1-extension-pilot",
            note="direction pilot for F1 graph_classification extension",
        )
        hashes = [sf.cell_key(), gref.cell_key()]
        builder.add(
            "c2_f1_graph_confirm",
            "graph_classification",
            [sf, gref],
            kind="confirm",
            confirm_seeds=builder.seeds(
                "c2_f1_graph_confirm", "graph_classification", hashes, 5
            ),
            margin=max(margin_for("graph_classification"), 0.01),
            hypothesis="C2-F1-extension",
            note="matched step size, 5+5 fresh paired seeds",
        )
        pos_margin = round(graph_bar - graph_majority + 0.01, 6)
        positive = replace(
            arm(gref, "update", "adafactor"),
            params={**gref.params, "update.step_size": 0.05},
        )
        builder.add(
            "c3_cap03_positive_control",
            "graph_classification",
            [positive, gref],
            kind="confirm",
            confirm_seeds=builder.seeds(
                "c3_cap03_positive_control",
                "graph_classification",
                [positive.cell_key(), gref.cell_key()],
                3,
            ),
            margin=pos_margin,
            hypothesis="C3-CAP03-positive-control",
            note="positive control strictly above the re-derived bar",
        )
        # C4: task evidence for both plasticity primitives.
        pref = reference_system(c4_task, device="cuda")
        pnull = arm(pref, "plasticity", "null")
        c4_arms = [arm(pref, "plasticity", v) for v in PLASTICITY_ARMS] + [pnull]
        builder.add(
            "c4_plasticity_evidence",
            c4_task,
            c4_arms,
            kind="confirm",
            confirm_seeds=builder.seeds(
                "c4_plasticity_evidence",
                c4_task,
                [s.cell_key() for s in c4_arms],
                5,
            ),
            margin=margin_for(c4_task),
            hypothesis="C4-CAP06-task-evidence",
            note="rule_state and substrate_coupled vs null, 5+5 fresh paired seeds",
        )
        # C5: best si_lambda from the ladder vs default (preregistered 1.0).
        si_lambda = 1.0
        for task in CONTINUAL_TASKS:
            ref = reference_system(task, device="cuda")
            default = arm(ref, "update", "synaptic_intelligence")
            best = replace(
                default, params={**default.params, "update.si_lambda": si_lambda}
            )
            builder.add(
                f"c5_si_lambda_{task}",
                task,
                [best, default],
                kind="confirm",
                confirm_seeds=builder.seeds(
                    f"c5_si_lambda_{task}",
                    task,
                    [best.cell_key(), default.cell_key()],
                    5,
                ),
                margin=C1_MARGIN,
                hypothesis="C5-TUNE-SI",
                note="best si_lambda vs default, 5+5 fresh paired seeds, 5 continual sub-tasks",
                continual_tasks=5,
            )

    return {
        "budget": {
            "pass0": 0,
            "pass1": 0,
            "pass2": 550,
            "pass3": 60,
            "pass4": 0,
            "total": 610,
        },
        "coverage": {"gate": "coverage", "results_budget": 5000, "workers": 4},
        "defect_queue": defect_seed(),
        "preregistered_contrasts": contrasts(
            rows,
            graph_bar=graph_bar,
            graph_majority=graph_majority,
            si_lambda=si_lambda,
            c4_task=c4_task,
        ),
    }
