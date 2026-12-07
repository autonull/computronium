"""Pilot guard: a treatment knob must reach the cell's law (TODO115 P5 defect)."""

from __future__ import annotations

import pytest

from computronium.experiment.execution.claim_box import (
    coordinate_for_box,
    refuse_phantom_knob,
)

_BOX = {
    "substrate": "digital",
    "geometry": "feedforward",
    "dynamics": "instantaneous",
    "plasticity": "null",
    "credit": "target_inversion",
    "update": "euclidean",
    "geometry.hidden_dim": 128,
    "geometry.num_layers": 2,
    "credit.feedback_scale": 0.01,
    "update.step_size": 0.01,
    "task_id": "mnist",
}


def test_adaptive_feedback_without_the_learned_box_is_refused() -> None:
    """The settled P5 box measured the transpose twice: refuse it as a defect."""
    with pytest.raises(ValueError, match="adaptive_feedback"):
        refuse_phantom_knob(_BOX, "credit.adaptive_feedback", True)


def test_adaptive_feedback_is_read_once_the_learned_box_is_selected() -> None:
    """The adaptive rule lives inside the learned inverse's update."""
    refuse_phantom_knob(
        {**_BOX, "credit.learned_feedback": True},
        "credit.adaptive_feedback",
        True,
    )


def test_fixed_random_inverse_is_read_at_its_own_box() -> None:
    """The new mechanism's switch reaches the law it selects."""
    refuse_phantom_knob(_BOX, "credit.fixed_random_inverse", True)


def test_reconstruction_knobs_are_read_at_their_own_box() -> None:
    """The polar-reconstruction box reads its switch and the rank it keeps."""
    refuse_phantom_knob(_BOX, "credit.reconstruction_correction", True)
    refuse_phantom_knob(
        {**_BOX, "credit.reconstruction_correction": True},
        "credit.reconstruction_rank",
        16,
    )


def test_reconstruction_rank_is_a_phantom_without_the_switch() -> None:
    """A rank the walk does not read would measure the control twice."""
    with pytest.raises(ValueError, match="reconstruction_rank"):
        refuse_phantom_knob(_BOX, "credit.reconstruction_rank", 16)


def test_pc_alm_dual_scale_is_derived_from_the_dynamics() -> None:
    """The dual scale is one declaration: the dynamics' value reaches the law.

    P8 measured the defect: ``credit.beta`` at 0.05/0.5/5.0 produced
    byte-identical L0 cells, because the law reads the dynamics' scale. The
    box therefore names only ``dynamics.beta`` and composition derives the
    credit's value from it.
    """
    from computronium.experiment.kernel.compose import compose_configs
    from computronium.experiment.kernel.evaluate import task_shape

    box = {
        **_BOX,
        "dynamics": "pc_alm",
        "credit": "pc_alm",
        "dynamics.beta": 0.05,
    }
    coordinate = coordinate_for_box(box)
    config = compose_configs(
        coordinate=coordinate,
        geometry={"hidden_dim": 128, "num_layers": 2},
        input_shape=task_shape("mnist").input_shape,
        output_dim=10,
        param_budget=150000,
    )
    assert config.dynamics.beta == pytest.approx(0.05)
    assert config.credit.beta == pytest.approx(0.05)


def test_the_learned_switch_itself_is_read() -> None:
    """A switch is read at the box it selects, not at the box it leaves."""
    refuse_phantom_knob(_BOX, "credit.learned_feedback", True)
