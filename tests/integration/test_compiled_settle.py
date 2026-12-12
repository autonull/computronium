"""Compiled layered-settle lock (CP-6 enablement).

``StateDynamicsConfig.compiled=True`` runs ``PredictiveSettlingDynamics``'s
layered settle as one ``torch.compile`` graph. Locks:

1. parity — compiled and eager settles agree on the same inputs (probe
   measured bitwise equality at depth 8 / 60 steps; the lock uses a tiny
   geometry so the suite stays cheap);
2. guard rails — compiled config falls back to the eager path without
   error on recurrent geometries and per-iteration energy tracking.
"""

from typing import TYPE_CHECKING, cast

import torch

from computronium import (
    BackpropCredit,
    CreditAssignmentConfig,
    DigitalSubstrate,
    EuclideanUpdate,
    GeometryConfig,
    ParameterUpdateConfig,
    RecurrentGeometry,
    StateDynamicsConfig,
    SubstrateConfig,
    SystemState,
    ThermodynamicContrast,
    compose_system,
)
from computronium.ontology import (
    FeedforwardGeometry,
    PredictiveSettlingDynamics,
)

if TYPE_CHECKING:
    from computronium.state import CompositeState


def _config(compiled: bool) -> StateDynamicsConfig:
    return StateDynamicsConfig.predictive_settling(
        max_steps=5, step_size=0.1, compiled=compiled
    )


def _build(hidden_dims, credit, compiled: bool):
    torch.manual_seed(0)  # seed BEFORE geometry construction (weights draw from RNG)
    geometry = FeedforwardGeometry(
        GeometryConfig.feedforward(
            input_dim=784, output_dim=10, hidden_dims=hidden_dims
        )
    )
    return compose_system(
        substrate=DigitalSubstrate(SubstrateConfig.digital(device="cpu")),
        geometry=geometry,
        dynamics=PredictiveSettlingDynamics(_config(compiled)),
        credit=credit,
        update=EuclideanUpdate(ParameterUpdateConfig.euclidean(step_size=0.1)),
    )


def test_compiled_settle_matches_eager() -> None:
    torch.manual_seed(0)
    credit = ThermodynamicContrast(
        CreditAssignmentConfig.thermodynamic_contrast(beta=0.5)
    )
    x = torch.randn(16, 784)
    acts = []
    for compiled in (False, True):
        system = _build((32, 32), credit, compiled)
        settled = system.dynamics.settle(
            cast("CompositeState", SystemState(x=x)), system.geometry, system.substrate
        )
        assert settled.activations is not None
        acts.append(settled.activations)
    max_dev = max(
        (a - b).abs().max().item() for a, b in zip(acts[0], acts[1], strict=True)
    )
    assert max_dev < 1e-6, f"compiled settle diverged from eager: {max_dev}"


def test_compiled_config_falls_back_cleanly() -> None:
    torch.manual_seed(0)
    geometry = RecurrentGeometry(
        GeometryConfig.recurrent(input_dim=784, output_dim=10, hidden_dims=(32,))
    )
    system = compose_system(
        substrate=DigitalSubstrate(SubstrateConfig.digital(device="cpu")),
        geometry=geometry,
        dynamics=PredictiveSettlingDynamics(_config(compiled=True)),
        credit=BackpropCredit(),
        update=EuclideanUpdate(ParameterUpdateConfig.euclidean(step_size=0.1)),
    )
    x = torch.randn(16, 784)
    settled = system.dynamics.settle(
        cast("CompositeState", SystemState(x=x)), system.geometry, system.substrate
    )
    assert settled.activations is not None
    assert all(torch.isfinite(t).all() for t in settled.activations)


def test_compiled_flag_in_config_round_trip() -> None:
    config = _config(compiled=True)
    assert config.compiled is True
    assert config.dynamics_type == "predictive_settling"


def test_compiled_settle_falls_back_on_graph_geometry() -> None:
    """Graph geometry is excluded from the compiled settle (TODO136 F11).

    Measured 2026-12-12: energy_minimization on graph_classification
    died with a Dynamo fake-tensor shape failure under the compiled
    settle; eager settling reaches the deeper defect — per-sample
    error injection (``_settle_kernel``) against node-batched graph
    activations (570 nodes vs 32 graphs). Compiled eligibility
    excludes ``accepts_graph_kwargs`` geometries, so the failure is
    the plain shape mismatch, never the cryptic Dynamo one. The
    per-graph error broadcast fix remains F11 scope.
    """
    import pytest

    from computronium.experiment.kernel.evaluate import EvaluationError, evaluate_cell
    from computronium.experiment.schema.coordinate import Schedule
    from computronium.measure.systems import coordinate_for

    coordinate = coordinate_for(
        {
            "substrate": "digital",
            "geometry": "graph",
            "dynamics": "energy_minimization",
            "plasticity": "null",
            "credit": "gradient",
            "update": "euclidean",
        },
        "graph_classification",
        device="cpu",
    )
    with pytest.raises(EvaluationError) as raised:
        evaluate_cell(
            coordinate,
            Schedule(
                fidelity="L0",
                seed=0,
                n_seeds=1,
                epochs=1,
                batch_limit=2,
                budget_id="f11_lock",
                task_id="graph_classification",
                batch_size=32,
                device="cpu",
                deterministic=True,
            ),
        )
    assert "Dynamo" not in str(raised.value)
    assert "fake tensor" not in str(raised.value)
    assert "must match" in str(raised.value)


def test_compiled_eqprop_config_round_trip() -> None:
    config = StateDynamicsConfig.energy_minimization(max_steps=5, compiled=True)
    assert config.compiled is True
    assert config.dynamics_type == "energy_minimization"
