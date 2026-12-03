"""Both boxes of the matched claim are two composed cells (TODO118 P0).

The fixed inverse against `gradient` changes the declared base box, not a knob:
the pair is legitimate only if both boxes compose, the treatment reads its
switch, and the pair is not one box twice.
"""

from __future__ import annotations

import pytest

from computronium.experiment.execution.claim_box import (
    compose_box,
    coordinate_for_box,
    refuse_phantom_box,
)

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


def test_both_boxes_of_the_matched_pair_compose() -> None:
    """Rung 0 for the pair: each box is legal on its own."""
    assert compose_box(_TREATMENT).composed
    assert compose_box(_CONTROL).composed
    refuse_phantom_box(_CONTROL, _TREATMENT)


def test_the_treatment_law_reads_its_switch() -> None:
    """The fixed inverse is a declared read at its own box."""
    from computronium.experiment.sec_ladder import _law_reads

    reads = _law_reads(coordinate_for_box(_TREATMENT))
    assert reads is not None
    assert "fixed_random_inverse" in reads
    assert "feedback_scale" in reads


def test_the_control_law_reads_no_switch() -> None:
    """`gradient` reads no phase switch; it is the matched base arm."""
    from computronium.experiment.sec_ladder import _law_reads

    assert _law_reads(coordinate_for_box(_CONTROL)) == frozenset()


def test_the_same_box_twice_is_refused() -> None:
    """Two identical boxes would spend both arms on the control."""
    with pytest.raises(ValueError, match="same box"):
        refuse_phantom_box(_TREATMENT, _TREATMENT)


def test_a_control_box_the_space_refuses_is_refused() -> None:
    """A box the space refuses stops the pair at rung 0, by name."""
    with pytest.raises(ValueError, match="control box refused"):
        refuse_phantom_box({**_CONTROL, "credit.typo": 1.0}, _TREATMENT)


def test_a_switch_the_treated_law_does_not_read_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A differing knob the law does not read trains the control twice."""
    from computronium.experiment import sec_ladder

    monkeypatch.setattr(sec_ladder, "_law_reads", lambda _base: frozenset())
    with pytest.raises(ValueError, match="not read by"):
        refuse_phantom_box(_CONTROL, _TREATMENT)


def test_a_structural_switch_without_a_knob_is_allowed() -> None:
    """Changing the credit law is a mechanism box switch, not a phantom knob."""
    refuse_phantom_box(_CONTROL, {**_CONTROL, "geometry.hidden_dim": 256})
