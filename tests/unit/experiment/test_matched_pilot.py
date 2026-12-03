"""The matched pilot reports direction before the claim (TODO118 P1).

One seed per arm at L0/L1: a non-positive L1 direction is a coordinate, a
failed cell a defect, and both arms must be the boxes the pair declares.
"""

from __future__ import annotations

import json

import pytest

from scripts.probes import batch_claim_pilot as pilot

_TREATMENT = {
    "substrate": "digital",
    "geometry": "feedforward",
    "dynamics": "instantaneous",
    "plasticity": "null",
    "credit": "target_inversion",
    "update": "euclidean",
    "geometry.hidden_dim": 128,
    "geometry.num_layers": 2,
    "update.step_size": 0.01,
    "credit.feedback_scale": 0.01,
    "credit.fixed_random_inverse": True,
    "fidelity": "L2",
    "epochs": 20,
    "batch_limit": 0,
    "batch_size": 32,
    "steps_per_task": 0,
    "budget_id": "base-vision",
    "task_id": "mnist",
    "param_budget": 150000,
    "device": "cpu",
    "precision": "fp32",
    "num_workers": 0,
}

_CONTROL = {
    key: value for key, value in _TREATMENT.items() if not key.startswith("credit.")
} | {"credit": "gradient"}


def _fake(monkeypatch: pytest.MonkeyPatch, treatment: float, control: float):
    calls: list[str] = []

    def measure(coordinate, schedule):
        calls.append(coordinate.credit)
        value = treatment if coordinate.credit == "target_inversion" else control
        return {
            "val_acc": value,
            "walltime_s": 1.0,
            "status": "measured",
            "loss": 2.0,
            "replay_hash": "x",
            "box": {},
            "reason": None,
        }

    monkeypatch.setattr(pilot, "_measure", measure)
    return calls


def test_the_pilot_runs_each_box_at_its_own_credit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The treatment arm is target_inversion; the control arm is gradient."""
    calls = _fake(monkeypatch, treatment=0.9, control=0.3)
    row = pilot._run_level(_CONTROL, _TREATMENT, "L1", 5, 0, "cpu")
    assert calls == ["gradient", "target_inversion"]
    assert row["direction"] == pytest.approx(0.6)
    assert row["price_s"] == pytest.approx(2.0)


def test_a_changed_box_changes_the_treatment_coordinate() -> None:
    """A matched pair is two coordinates, not one box with an override."""
    from computronium.experiment.execution.claim_box import coordinate_for_box

    treated = coordinate_for_box(_TREATMENT)
    control = coordinate_for_box(_CONTROL)
    assert treated.credit == "target_inversion"
    assert control.credit == "gradient"
    assert treated.params["credit.fixed_random_inverse"] is True
    assert "credit.fixed_random_inverse" not in control.params


def _boxes(tmp_path):
    treatment = tmp_path / "treatment.json"
    control = tmp_path / "control.json"
    treatment.write_text(json.dumps(_TREATMENT), encoding="utf-8")
    control.write_text(json.dumps(_CONTROL), encoding="utf-8")
    return treatment, control


def test_a_non_positive_direction_is_a_coordinate(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pilot does not launch a claim the L1 direction refuses."""
    _fake(monkeypatch, treatment=0.2, control=0.5)
    treatment, control = _boxes(tmp_path)
    out = tmp_path / "pilot.json"
    code = pilot.main([
        "--treatment-box",
        str(treatment),
        "--control-box",
        str(control),
        "--device",
        "cpu",
        "--out",
        str(out),
    ])
    assert code == 2
    assert json.loads(out.read_text(encoding="utf-8"))["verdict"] == "coordinate"


def test_a_failed_cell_is_a_defect(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An execution fact in either arm refuses the claim."""

    def measure(coordinate, schedule):
        return {
            "val_acc": None,
            "walltime_s": 1.0,
            "status": "defect",
            "loss": None,
            "replay_hash": "x",
            "box": {},
            "reason": "NaN step",
        }

    monkeypatch.setattr(pilot, "_measure", measure)
    treatment, control = _boxes(tmp_path)
    out = tmp_path / "pilot.json"
    code = pilot.main([
        "--treatment-box",
        str(treatment),
        "--control-box",
        str(control),
        "--device",
        "cpu",
        "--out",
        str(out),
    ])
    assert code == 1
    assert json.loads(out.read_text(encoding="utf-8"))["verdict"] == "defect"


def test_the_dry_run_names_both_boxes(
    tmp_path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A dry run writes no cell; it names the pair and its price."""
    treatment, control = _boxes(tmp_path)
    code = pilot.main([
        "--treatment-box",
        str(treatment),
        "--control-box",
        str(control),
        "--dry-run",
    ])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["treatment_box"]["credit"] == "target_inversion"
    assert payload["control_box"]["credit"] == "gradient"
    assert payload["levels"] == ["L0", "L1"]
