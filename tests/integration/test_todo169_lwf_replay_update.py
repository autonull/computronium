"""CAP-07: LwF and replay live on the 6-axis update path with declared flags."""

from __future__ import annotations

import json
from pathlib import Path

from computronium.core.continual import CONTINUAL_CAPABILITIES
from computronium.experiment.schema.coordinate import Schedule
from computronium.measure.claims import margin_for
from computronium.measure.runner import run_experiment
from computronium.measure.systems import arm, reference_system, refusal_for
from computronium.ontology.update import ParameterUpdateConfig, update_from_config

TASK = "split_mnist"


def test_config_factories_dispatch_to_declared_backends() -> None:
    for name, flag in (("lwf", "lwf_distillation"), ("replay", "replay_buffer")):
        cfg = getattr(ParameterUpdateConfig, name)()
        assert cfg.update_type == name
        backend = update_from_config(cfg)
        assert flag in backend.CAPABILITY_FLAGS
        assert backend.CAPABILITY_FLAGS <= CONTINUAL_CAPABILITIES


def test_6_axis_space_accepts_lwf_and_replay() -> None:
    ref = reference_system(TASK, device="cuda")
    for name in ("lwf", "replay"):
        coordinate = arm(ref, "update", name)
        assert refusal_for(coordinate, TASK, device="cuda") is None


def test_continual_seam_runs_both_backends() -> None:
    ref = reference_system(TASK, device="cuda")
    for name in ("lwf", "replay"):
        coordinate = arm(ref, "update", name)
        result = run_experiment(
            coordinate,
            Schedule(
                fidelity="L1",
                seed=0,
                n_seeds=1,
                epochs=1,
                batch_limit=2,
                budget_id="L1_measure",
                task_id=TASK,
                batch_size=32,
                param_budget=50_000,
                device="cuda",
                continual_tasks=2,
            ),
        )
        assert result.status == "ok", (name, result.error)
        assert result.metrics.get("val_acc") is not None
        assert margin_for(TASK) >= 0.01


def test_continual_confirm_stages_declare_subtask_count() -> None:
    from scripts.campaign import _argv

    plan = json.loads(
        Path("results/plan/todo169/preregistration.json").read_text(encoding="utf-8")
    )
    stages = {
        s["id"]: s
        for s in plan["stages"]
        if s["id"].startswith(("c1_family_", "c5_si_lambda_"))
    }
    assert len(stages) == 4
    for sid, stage in stages.items():
        assert stage["continual_tasks"] == 5, sid
        argv = _argv(stage, Path("results/exp"))
        assert argv[argv.index("--continual-tasks") + 1] == "5", sid
