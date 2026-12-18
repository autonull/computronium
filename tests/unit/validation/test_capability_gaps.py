"""TODO156 — the four open capability gaps as failing tests.

Each marker names its blocker, the fix that removes it, and the verify that
turns xpass into a regression guard. Removing a marker is the fix.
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


@pytest.mark.xfail(
    strict=True,
    reason=(
        "capability gap: diffusion-aware target rule — TargetInversionCredit's "
        "transpose walk does not lower loss on a Langevin settle (TODO153). "
        "Fix: add the diffusion-aware target propagation rule. Verify: the "
        "credit declares it."
    ),
)
def test_target_inversion_declares_a_diffusion_aware_rule() -> None:
    assert getattr(TargetInversionCredit, "diffusion_aware", False) is True


@pytest.mark.xfail(
    strict=True,
    reason=(
        "capability gap: implicit stationary-mean solve — max_steps=200 is the "
        "domain ceiling (TODO155). Fix: add an implicit stationary-mean solve "
        "to DiffusionDynamics. Verify: the solver method exists."
    ),
)
def test_diffusion_dynamics_solves_the_stationary_mean() -> None:
    assert callable(getattr(DiffusionDynamics, "solve_stationary_mean", None))
