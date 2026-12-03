"""Rung 0 is composition: the space refuses a bad box by its own rule (TODO117 P2).

Measured 2026-12-02/03: a hand-declared box composed ``pc_alm`` credit on
``instantaneous`` dynamics (no update), a mistyped knob was filtered silently,
and ``for_axis`` dropped a box key the selected primitive does not accept.
"""

from __future__ import annotations

from computronium.experiment.execution.claim_box import compose_box

_BOX = {
    "substrate": "digital",
    "geometry": "feedforward",
    "dynamics": "instantaneous",
    "plasticity": "null",
    "credit": "target_inversion",
    "update": "euclidean",
    "geometry.hidden_dim": 128,
    "geometry.num_layers": 2,
    "update.step_size": 0.01,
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


def _box(**overrides: object) -> dict[str, object]:
    return {**_BOX, **overrides}


def test_the_d27_pair_is_refused_by_the_space_rule() -> None:
    """The D27 box (pc_alm credit on instantaneous dynamics) is a refusal."""
    composition = compose_box(_box(credit="pc_alm"))
    assert composition.status == "refused"
    assert composition.reason is not None
    assert "pc_alm_credit_dynamics" in composition.reason


def test_a_key_the_selected_primitive_filters_is_reported_not_refused() -> None:
    """A family base's structural key is filtered by ``for_axis`` and reported.

    The census's health sweep found the stricter rule refused every family
    base box that carries ``geometry.input_hw`` for a geometry primitive that
    does not accept it: a filtered key is not a retired knob.
    """
    composition = compose_box(_box(credit="gradient", **{"credit.credit_norm": "rms"}))
    assert composition.composed
    assert composition.dropped == ("credit.credit_norm",)
    assert composition.reason is None


def test_a_key_no_active_spec_carries_is_refused() -> None:
    """A retired or mistyped knob is dropped, not ignored."""
    composition = compose_box(_box(**{"credit.betas": 0.5}))
    assert composition.status == "refused"
    assert composition.unknown == ("credit.betas",)
    assert composition.reason is not None
    assert "credit.betas" in composition.reason


def test_a_derived_knob_is_printed_with_its_source() -> None:
    """PC-ALM's dual scale has one declaration; rung 0 prints the derived one."""
    composition = compose_box(
        _box(
            dynamics="pc_alm",
            credit="pc_alm",
            **{"dynamics.beta": 0.05},
        )
    )
    assert composition.status == "composed"
    assert composition.derived == (("credit.beta", "dynamics.beta", 0.05),)


def test_a_box_that_names_both_dual_scales_is_refused() -> None:
    """A second declaration the validator refuses is a refusal, not a warning."""
    composition = compose_box(
        _box(
            dynamics="pc_alm",
            credit="pc_alm",
            **{"dynamics.beta": 0.05, "credit.beta": 0.1},
        )
    )
    assert composition.status == "refused"
    assert composition.reason is not None
    assert "declared twice" in composition.reason


def test_the_shipped_box_composes() -> None:
    """A shipped claim box is a box the declared space permits."""
    import json
    from pathlib import Path

    data = json.loads(
        Path("configs/candidate_boxes/todo115_pc_alm_beta.json").read_text(
            encoding="utf-8"
        )
    )
    assert compose_box(dict(data.get("box", data))).composed
