"""TODO156 — the capability gaps as regression guards.

Each gap closed by TODO156 leaves its registration or declaration guard
here: removing the primitive from the credit axis or turning off the
declaration turns the guard red.
"""

from __future__ import annotations

from computronium.measure.systems import levels_for_task
from computronium.ontology.credit import TargetInversionCredit
from computronium.ontology.dynamics._dynamics import DiffusionDynamics


def test_a_settle_aware_estimator_is_registered() -> None:
    assert "settle_aware_estimator" in levels_for_task("digits")["credit"]


def test_a_nonzero_temperature_diffusion_estimator_is_registered() -> None:
    assert "diffusion_estimator" in levels_for_task("digits")["credit"]


def test_target_inversion_declares_a_diffusion_aware_rule() -> None:
    assert getattr(TargetInversionCredit, "diffusion_aware", False) is True
    assert callable(getattr(TargetInversionCredit, "diffusion_targets", None))


def test_diffusion_dynamics_solves_the_stationary_mean() -> None:
    assert callable(getattr(DiffusionDynamics, "solve_stationary_mean", None))
