"""TODO156 — the two open capability gaps as failing tests.

Each marker names its blocker, the fix that removes it, and the verify that
turns xpass into a regression guard. Removing a marker is the fix. The
diffusion-aware target rule and the stationary-mean solve keep their
declaration tests below as regression guards.
"""

from __future__ import annotations

import pytest

from computronium.measure.systems import levels_for_task
from computronium.ontology.credit import TargetInversionCredit
from computronium.ontology.dynamics._dynamics import DiffusionDynamics


@pytest.mark.xfail(
    strict=True,
    reason=(
        "capability gap: settle-aware estimator — the estimator family reads "
        "the geometry forward and has no O(1)-memory unbiased gradient for a "
        "settling dynamics (TODO150). Fix: register a settle-aware estimator "
        "credit in the credit axis. Verify: it is in the credit levels."
    ),
)
def test_a_settle_aware_estimator_is_registered() -> None:
    assert "settle_aware_estimator" in levels_for_task("digits")["credit"]


@pytest.mark.xfail(
    strict=True,
    reason=(
        "capability gap: nonzero-temperature diffusion estimator — the "
        "temperature ladder collapses at 0.1 / 1.0 (TODO154). Fix: register a "
        "Langevin diffusion estimator credit. Verify: it is in the credit levels."
    ),
)
def test_a_nonzero_temperature_diffusion_estimator_is_registered() -> None:
    assert "diffusion_estimator" in levels_for_task("digits")["credit"]


def test_target_inversion_declares_a_diffusion_aware_rule() -> None:
    assert getattr(TargetInversionCredit, "diffusion_aware", False) is True
    assert callable(getattr(TargetInversionCredit, "diffusion_targets", None))


def test_diffusion_dynamics_solves_the_stationary_mean() -> None:
    assert callable(getattr(DiffusionDynamics, "solve_stationary_mean", None))
