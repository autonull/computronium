"""TODO156 — the lazy settle clamps activation norms to its energy budget."""

from __future__ import annotations

import torch

from computronium.ontology.dynamics._dynamics import LazyStateDynamics
from computronium.ontology.geometry import FeedforwardGeometry, GeometryConfig
from computronium.ontology.substrate import DigitalSubstrate, SubstrateConfig
from computronium.ontology.system import StateDynamicsConfig, SystemState


def _settled(width: int, max_energy: float) -> list[torch.Tensor]:
    torch.manual_seed(0)
    geometry = FeedforwardGeometry(
        GeometryConfig.feedforward(
            input_dim=8,
            output_dim=3,
            hidden_dims=(width, width),
            init_scale=5.0,
        )
    )
    dynamics = LazyStateDynamics(
        StateDynamicsConfig.lazy(
            max_steps=20,
            step_size=2.0,
            max_energy=max_energy,
        )
    )
    state = dynamics.settle(
        SystemState(x=torch.randn(4, 8)),
        geometry,
        DigitalSubstrate(SubstrateConfig.digital(device="cpu")),
    )
    acts = state.activations
    assert isinstance(acts, list)
    return acts


def test_lazy_settle_keeps_activations_finite_and_bounded() -> None:
    max_energy = 10.0
    acts = _settled(width=64, max_energy=max_energy)
    max_layer_norm = (2.0 * max_energy / max(1, len(acts) - 1)) ** 0.5

    assert all(torch.isfinite(a).all() for a in acts)
    assert all(
        float(a.detach().norm(dim=-1).max()) <= max_layer_norm + 1e-3 for a in acts
    )
