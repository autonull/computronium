"""Rung 0: the declared space refuses a class law on a continuous target."""

from __future__ import annotations

import pytest

from computronium.lab.cell import CellSpec
from computronium.lab.rungs import compatibility_rule, wiring
from computronium.lab.space import Box


@pytest.mark.timeout(300)
def test_a_class_law_is_refused_on_a_continuous_target() -> None:
    """R8: `closed_form_ridge` reads a one-hot target; `pendulum_state` has none."""
    spec = CellSpec(
        box=Box(plasticity="closed_form_ridge"),
        task="pendulum_state",
        seed=1,
        epochs=2,
        batch_limit=1,
        timeout_s=300,
    )
    refusal = compatibility_rule(spec)
    assert refusal is not None
    assert "plasticity=closed_form_ridge" in refusal


@pytest.mark.timeout(300)
def test_the_same_law_is_admitted_on_a_class_task() -> None:
    spec = CellSpec(
        box=Box(plasticity="closed_form_ridge"),
        task="xor",
        seed=1,
        epochs=2,
        batch_limit=1,
        timeout_s=300,
    )
    assert compatibility_rule(spec) is None


@pytest.mark.timeout(300)
def test_a_wired_cell_moves_its_loss() -> None:
    spec = CellSpec(
        box=Box(),
        task="xor",
        seed=11,
        epochs=2,
        batch_limit=1,
        timeout_s=300,
    )
    answer = wiring(spec)
    assert answer.legal
    assert answer.forward_ok
    assert answer.moved, answer.failures
    assert answer.wired, answer.failures


def test_a_zero_update_is_a_defect() -> None:
    from computronium.lab.rungs import update_moved

    assert update_moved(({"train_loss": 0.5}, {"train_loss": 0.5})) is False
    assert update_moved(({"train_loss": 0.5}, {"train_loss": 0.4})) is True
