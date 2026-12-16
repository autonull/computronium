"""Estimator credits refuse a settling dynamics (TODO150).

The estimator family evaluates the geometry's forward closure at ``(x, y)``
and never reads the settled state. Measured 2026-12-16: ``forward_tangent``
on ``recurrent+instantaneous`` and ``recurrent+diffusion`` gives
bit-identical pseudo-gradients, so a settling dynamics is inert in the
estimator update. The rule is declared in the registry and adopted by
``SystemConfig.validate``.
"""

from __future__ import annotations

import pytest

from computronium.experiment.schema.coordinate import DEFAULT_AXES
from computronium.measure.systems import coordinate_for, refusal_for
from computronium.ontology.credit import CreditAssignmentConfig
from computronium.ontology.dynamics import StateDynamicsConfig
from computronium.ontology.geometry import GeometryConfig
from computronium.ontology.substrate import SubstrateConfig
from computronium.ontology.system import SystemConfig
from computronium.ontology.update import ParameterUpdateConfig
from computronium.state import PlasticityConfig


def _config(dynamics: str, credit: str) -> SystemConfig:
    dynamics_config = (
        StateDynamicsConfig.instantaneous()
        if dynamics == "instantaneous"
        else StateDynamicsConfig.diffusion()
    )
    return SystemConfig(
        substrate=SubstrateConfig.digital(),
        geometry=GeometryConfig.recurrent(
            input_dim=8, output_dim=10, hidden_dims=(16,)
        ),
        dynamics=dynamics_config,
        plasticity=PlasticityConfig.null(),
        credit=getattr(CreditAssignmentConfig, credit)(),
        update=ParameterUpdateConfig.euclidean(),
    )


def test_an_estimator_credit_refuses_a_settling_dynamics() -> None:
    with pytest.raises(ValueError, match="estimator_credit_requires"):
        _config("diffusion", "forward_tangent").validate()


def test_the_declared_space_refuses_the_same_pair() -> None:
    axes = {
        **DEFAULT_AXES,
        "geometry": "recurrent",
        "dynamics": "diffusion",
        "credit": "forward_tangent",
    }
    coordinate = coordinate_for(axes, "digits", device="cpu")
    assert refusal_for(coordinate, "digits", device="cpu") == (
        "void constraint: estimator_credit_requires_instantaneous_dynamics"
    )


def test_instantaneous_and_non_estimator_controls_still_compose() -> None:
    _config("instantaneous", "forward_tangent").validate()
    _config("diffusion", "homeostatic").validate()
