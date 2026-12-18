"""TODO156 — the two closed capability gaps as behavioral guards.

The diffusion-aware target rule and the implicit stationary-mean solve are
declared in the capability-gap tests; this file checks what they compute.
"""

from __future__ import annotations

import torch

from computronium import DiffusionDynamics
from computronium.ontology import (
    CreditAssignmentConfig,
    DigitalSubstrate,
    FeedforwardGeometry,
    GeometryConfig,
    RecurrentGeometry,
    StateDynamicsConfig,
    SubstrateConfig,
    SystemState,
    TargetInversionCredit,
)
from computronium.ontology._utils import output_target


def _stationary_gradient(
    field: DiffusionDynamics,
    geometry: RecurrentGeometry,
    substrate: DigitalSubstrate,
    target: torch.Tensor | None,
) -> list[torch.Tensor]:
    x = torch.randn(4, 8)
    y = torch.randint(0, 5, (4,))
    mean = field.solve_stationary_mean(
        SystemState(x=x, y=y), geometry, substrate, target=target
    )
    acts = mean.activations
    assert isinstance(acts, list)
    leaves = [a.detach().requires_grad_(True) for a in acts]
    energy = field._langevin_energy(  # pyright: ignore[reportPrivateUsage]
        leaves, geometry, target, field.config.beta
    )
    grads = torch.autograd.grad(energy, leaves)
    return list(grads[1:])


def test_the_stationary_mean_has_zero_energy_gradient() -> None:
    torch.manual_seed(0)
    geometry = RecurrentGeometry(
        GeometryConfig.recurrent(
            input_dim=8,
            output_dim=5,
            hidden_dims=(12, 12),
            init_scale=0.1,
        )
    )
    substrate = DigitalSubstrate(SubstrateConfig.digital(device="cpu"))
    field = DiffusionDynamics(StateDynamicsConfig.diffusion(temperature=1.0))

    grads = _stationary_gradient(field, geometry, substrate, None)

    assert field._converged  # pyright: ignore[reportPrivateUsage]
    assert field._settle_steps_used == 1  # pyright: ignore[reportPrivateUsage]
    assert all(torch.isfinite(g).all() for g in grads)
    assert max(float(g.abs().max()) for g in grads) < 1e-3


def test_the_targeted_stationary_mean_has_zero_nudged_gradient() -> None:
    torch.manual_seed(0)
    geometry = RecurrentGeometry(
        GeometryConfig.recurrent(
            input_dim=8,
            output_dim=5,
            hidden_dims=(12, 12),
            init_scale=0.1,
        )
    )
    substrate = DigitalSubstrate(SubstrateConfig.digital(device="cpu"))
    field = DiffusionDynamics(StateDynamicsConfig.diffusion(beta=0.1))
    x = torch.randn(4, 8)
    y = torch.randint(0, 5, (4,))
    mean = field.solve_stationary_mean(
        SystemState(x=x, y=y), geometry, substrate, target=y
    )
    acts = mean.activations
    assert isinstance(acts, list)
    leaves = [a.detach().requires_grad_(True) for a in acts]
    energy = field._langevin_energy(  # pyright: ignore[reportPrivateUsage]
        leaves, geometry, y, field.config.beta
    )
    grads = torch.autograd.grad(energy, leaves)[1:]

    assert all(torch.isfinite(g).all() for g in grads)
    assert max(float(g.abs().max()) for g in grads) < 1e-3


def test_diffusion_targets_subtract_each_layer_baseline() -> None:
    torch.manual_seed(0)
    geometry = FeedforwardGeometry(
        GeometryConfig.feedforward(
            input_dim=6,
            output_dim=4,
            hidden_dims=(8, 8),
            init_scale=0.1,
        )
    )
    substrate = DigitalSubstrate(SubstrateConfig.digital(device="cpu"))
    x = torch.randn(3, 6)
    y = torch.randint(0, 4, (3,))
    acts = geometry.forward_with_intermediates(x, substrate)
    free_acts = [a + 0.01 * torch.randn_like(a) for a in acts]
    nudged_acts = [a + 0.02 * torch.randn_like(a) for a in acts]
    free = SystemState(x=x, y=y, activations=free_acts)
    nudged = SystemState(x=x, y=y, activations=nudged_acts)
    credit = TargetInversionCredit(CreditAssignmentConfig.target_inversion())

    targets = credit.diffusion_targets(free, nudged, geometry)

    assert len(targets) == len(acts)
    assert targets[-1] is not None
    assert torch.equal(targets[-1], output_target(y, nudged_acts[-1]))
    baseline = [(f + n) / 2.0 for f, n in zip(free_acts, nudged_acts, strict=True)]
    weight_names = [
        name
        for name, param in geometry.params.items()
        if "weight" in name and param.ndim == 2
    ]
    for layer in (1, 0):
        weight = geometry.params[weight_names[layer]]
        current = targets[layer]
        nxt = targets[layer + 1]
        assert current is not None
        assert nxt is not None
        expected = baseline[layer] + (nxt - baseline[layer + 1]) @ weight
        assert torch.allclose(current, expected, atol=1e-6)
