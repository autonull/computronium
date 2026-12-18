"""TODO156 — the two closed estimator capability gaps as behavioral guards.

The settle-aware estimator reads the FREE phase's settled output; the
diffusion estimator solves the Langevin drift's stationary mean. Both keep
the estimator family's O(1)-memory forward-tangent path and avoid the
settle graph.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
import torch

from computronium import (
    DiffusionDynamics,
    DigitalSubstrate,
    EnergyMinimizationDynamics,
    GeometryConfig,
    ParameterUpdateConfig,
    PlasticityConfig,
    RecurrentGeometry,
    StateDynamicsConfig,
    SubstrateConfig,
    SystemConfig,
    SystemState,
)
from computronium.core.losses import cross_entropy
from computronium.core.pipeline import _PhaseContext, _run_phases, forward_pass
from computronium.harness import seeded_rng
from computronium.ontology.credit import (
    CreditAssignmentConfig,
    DiffusionEstimatorCredit,
    ForwardTangentCredit,
    Phase,
    SettleAwareEstimatorCredit,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.ontology.credit import CreditAssignment
    from computronium.ontology.dynamics._state import SettableState
    from computronium.ontology.geometry import Geometry


def _concat(grads: Sequence[torch.Tensor]) -> torch.Tensor:
    return torch.cat([grad.reshape(-1) for grad in grads])


def _cos(left: torch.Tensor, right: torch.Tensor) -> float:
    return float(
        torch.nn.functional.cosine_similarity(left.reshape(1, -1), right.reshape(1, -1))
    )


def _weights(geometry: Geometry) -> list[torch.Tensor]:
    return [
        param
        for name, param in geometry.params.items()
        if "weight" in name and param.ndim == 2
    ]


def _recurrent_geometry() -> RecurrentGeometry:
    return RecurrentGeometry(
        GeometryConfig.recurrent(
            input_dim=4,
            output_dim=3,
            hidden_dims=(4, 4),
            init_scale=0.1,
        )
    )


def _states(
    geometry: Geometry,
    dynamics: Any,
    credit: CreditAssignment,
    x: torch.Tensor,
    y: torch.Tensor,
) -> dict[Phase, SettableState]:
    substrate = DigitalSubstrate(SubstrateConfig.digital(device="cpu"))
    initial = forward_pass(substrate, geometry, x)
    ctx = _PhaseContext(
        credit=credit,
        dynamics=dynamics,
        geometry=geometry,
        substrate=substrate,
        initial_activations=initial,
        x=x,
        y=y,
        plasticity=None,
        psi=None,
        context=None,
        loss_fn=None,
    )
    return _run_phases(ctx)


def _target_vector(output: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
    out = output.detach().clone().requires_grad_(True)
    with torch.enable_grad():
        return torch.autograd.grad(cross_entropy(out, y), out)[0].detach()


def _exact_at(
    geometry: Geometry,
    x: torch.Tensor,
    output: torch.Tensor,
    y: torch.Tensor,
) -> torch.Tensor:
    c = _target_vector(output, y)
    out = geometry.forward(x, DigitalSubstrate(SubstrateConfig.digital(device="cpu")))
    return _concat(
        torch.autograd.grad(
            (out * c).sum(),
            _weights(geometry),
        )
    )


def test_the_settle_aware_estimator_matches_the_settled_output_gradient() -> None:
    torch.manual_seed(0)
    geometry = _recurrent_geometry()
    dynamics = EnergyMinimizationDynamics(
        StateDynamicsConfig.energy_minimization(max_steps=20, beta=0.5)
    )
    x = torch.randn(4, 4)
    y = torch.randint(0, 3, (4,))
    credit = SettleAwareEstimatorCredit(
        CreditAssignmentConfig.settle_aware_estimator(estimator_samples=1024)
    )

    states = _states(geometry, dynamics, credit, x, y)
    settled_acts = states[Phase.FREE].activations
    assert isinstance(settled_acts, list)
    estimate = _concat(credit.compute_pseudo_gradient(states, None, geometry))
    exact = _exact_at(geometry, x, settled_acts[-1], y)

    assert _cos(estimate, exact) > 0.85
    forward = ForwardTangentCredit(
        CreditAssignmentConfig.forward_tangent(estimator_samples=1024)
    )
    with seeded_rng(0):
        forward_estimate = _concat(
            forward.compute_pseudo_gradient(states, None, geometry)
        )
    assert not torch.allclose(
        estimate / estimate.norm(), forward_estimate / forward_estimate.norm()
    )


def test_the_settle_aware_estimator_reads_the_free_state_output() -> None:
    torch.manual_seed(0)
    geometry = _recurrent_geometry()
    dynamics = EnergyMinimizationDynamics(
        StateDynamicsConfig.energy_minimization(max_steps=20, beta=0.5)
    )
    x = torch.randn(4, 4)
    y = torch.randint(0, 3, (4,))
    credit = SettleAwareEstimatorCredit(
        CreditAssignmentConfig.settle_aware_estimator(estimator_samples=64)
    )
    states = _states(geometry, dynamics, credit, x, y)
    forward_acts = geometry.forward_with_intermediates(
        x, DigitalSubstrate(SubstrateConfig.digital(device="cpu"))
    )
    forward_states = {Phase.FREE: SystemState(x=x, y=y, activations=forward_acts)}

    with seeded_rng(0):
        settled_estimate = _concat(
            credit.compute_pseudo_gradient(states, None, geometry)
        )
    with seeded_rng(0):
        forward_estimate = _concat(
            credit.compute_pseudo_gradient(forward_states, None, geometry)
        )
    assert not torch.allclose(settled_estimate, forward_estimate)


def test_the_diffusion_estimator_is_temperature_independent() -> None:
    torch.manual_seed(0)
    geometry = _recurrent_geometry()
    x = torch.randn(4, 4)
    y = torch.randint(0, 3, (4,))
    credit = DiffusionEstimatorCredit(
        CreditAssignmentConfig.diffusion_estimator(beta=0.5, estimator_samples=32)
    )
    estimates = []
    for temperature in (0.1, 1.0):
        dynamics = DiffusionDynamics(
            StateDynamicsConfig.diffusion(temperature=temperature)
        )
        states = _states(geometry, dynamics, credit, x, y)
        with seeded_rng(0):
            estimates.append(
                _concat(credit.compute_pseudo_gradient(states, None, geometry))
            )

    assert all(torch.isfinite(g).all() for g in estimates)
    assert any(torch.count_nonzero(g) for g in estimates)
    assert torch.allclose(estimates[0], estimates[1])


def test_the_diffusion_estimator_matches_the_stationary_mean_gradient() -> None:
    torch.manual_seed(0)
    geometry = _recurrent_geometry()
    x = torch.randn(4, 4)
    y = torch.randint(0, 3, (4,))
    credit = DiffusionEstimatorCredit(
        CreditAssignmentConfig.diffusion_estimator(beta=0.5, estimator_samples=1024)
    )
    substrate = DigitalSubstrate(SubstrateConfig.digital(device="cpu"))
    mean = DiffusionDynamics(
        StateDynamicsConfig.diffusion(beta=0.5, temperature=0.0)
    ).solve_stationary_mean(SystemState(x=x, y=y), geometry, substrate, target=y)
    mean_acts = mean.activations
    assert isinstance(mean_acts, list)

    dynamics = DiffusionDynamics(StateDynamicsConfig.diffusion(temperature=0.5))
    states = _states(geometry, dynamics, credit, x, y)
    with seeded_rng(0):
        estimate = _concat(credit.compute_pseudo_gradient(states, None, geometry))
    exact = _exact_at(geometry, x, mean_acts[-1], y)
    assert _cos(estimate, exact) > 0.85


def test_the_diffusion_estimator_uses_the_stationary_mean_solver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    torch.manual_seed(0)
    geometry = _recurrent_geometry()
    x = torch.randn(4, 4)
    y = torch.randint(0, 3, (4,))
    credit = DiffusionEstimatorCredit(
        CreditAssignmentConfig.diffusion_estimator(estimator_samples=4)
    )
    calls: list[int] = []
    original = DiffusionDynamics.solve_stationary_mean

    def spy(self: DiffusionDynamics, *args: Any, **kwargs: Any) -> SettableState:
        calls.append(1)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(DiffusionDynamics, "solve_stationary_mean", spy)
    dynamics = DiffusionDynamics(StateDynamicsConfig.diffusion(temperature=0.5))
    states = _states(geometry, dynamics, credit, x, y)
    credit.compute_pseudo_gradient(states, None, geometry)

    assert calls


def _base_kwargs() -> dict[str, Any]:
    return {
        "substrate": SubstrateConfig.digital(device="cpu"),
        "plasticity": PlasticityConfig.null(),
        "update": ParameterUpdateConfig.euclidean(),
    }


def test_the_new_estimators_compose_only_with_their_dynamics() -> None:
    geometry = GeometryConfig.feedforward(input_dim=8, output_dim=4, hidden_dims=(8,))
    base = _base_kwargs()
    SystemConfig(
        geometry=geometry,
        dynamics=StateDynamicsConfig.energy_minimization(max_steps=10),
        credit=CreditAssignmentConfig.settle_aware_estimator(),
        **base,
    ).validate()
    with pytest.raises(ValueError, match="dynamics"):
        SystemConfig(
            geometry=geometry,
            dynamics=StateDynamicsConfig.instantaneous(),
            credit=CreditAssignmentConfig.settle_aware_estimator(),
            **base,
        ).validate()

    recurrent = GeometryConfig.recurrent(
        input_dim=8, output_dim=4, hidden_dims=(8,), init_scale=0.1
    )
    SystemConfig(
        geometry=recurrent,
        dynamics=StateDynamicsConfig.diffusion(step_size=0.01),
        credit=CreditAssignmentConfig.diffusion_estimator(),
        **base,
    ).validate()
    with pytest.raises(ValueError, match="dynamics"):
        SystemConfig(
            geometry=recurrent,
            dynamics=StateDynamicsConfig.energy_minimization(max_steps=10),
            credit=CreditAssignmentConfig.diffusion_estimator(),
            **base,
        ).validate()
