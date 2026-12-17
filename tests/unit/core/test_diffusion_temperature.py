"""TODO154 — diffusion temperature zero is the mean-field settle."""

from __future__ import annotations

import torch

from computronium import DiffusionDynamics
from computronium.experiment.kernel.compose import compose_configs
from computronium.measure.systems import coordinate_for, refusal_for
from computronium.ontology import (
    DigitalSubstrate,
    GeometryConfig,
    RecurrentGeometry,
    StateDynamicsConfig,
    SubstrateConfig,
    SystemState,
)

_AXES = {
    "substrate": "digital",
    "geometry": "recurrent",
    "dynamics": "diffusion",
    "plasticity": "null",
    "credit": "thermodynamic_contrast",
    "update": "euclidean",
}


def test_mean_field_diffusion_composes_with_thermodynamic_contrast():
    coordinate = coordinate_for(_AXES, "digits", device="cpu")
    assert refusal_for(coordinate, "digits", device="cpu") is None
    coordinate.params["dynamics.temperature"] = 0.0
    coordinate.params["credit.beta"] = 0.1
    config = compose_configs(
        coordinate=coordinate,
        geometry={},
        input_shape=(1, 8, 8),
        output_dim=10,
        param_budget=50_000,
    )
    assert config.dynamics.temperature == 0.0
    assert config.credit.beta == 0.1


def _settle_acts(
    dynamics: DiffusionDynamics,
    geometry: RecurrentGeometry,
    substrate: DigitalSubstrate,
    x: torch.Tensor,
    y: torch.Tensor,
) -> list[torch.Tensor]:
    settled = dynamics.settle(SystemState(x=x, y=y), geometry, substrate, target=y)
    acts = settled.activations
    assert isinstance(acts, list)
    return acts


def test_zero_temperature_removes_the_langevin_noise() -> None:
    torch.manual_seed(0)
    geometry = RecurrentGeometry(
        GeometryConfig.recurrent(
            input_dim=8,
            output_dim=8,
            hidden_dims=(16,),
            init_scale=0.1,
        ),
        hidden_dim=16,
    )
    geometry.to("cpu")
    substrate = DigitalSubstrate(SubstrateConfig.digital(device="cpu"))
    x = torch.randn(4, 8)
    y = torch.randint(0, 8, (4,))
    field = DiffusionDynamics(
        StateDynamicsConfig.diffusion(max_steps=5, step_size=0.1, temperature=0.0)
    )
    first = _settle_acts(field, geometry, substrate, x, y)
    second = _settle_acts(field, geometry, substrate, x, y)
    assert all(torch.equal(a, b) for a, b in zip(first, second, strict=True))

    hot = DiffusionDynamics(
        StateDynamicsConfig.diffusion(max_steps=5, step_size=0.1, temperature=1.0)
    )
    hot_first = _settle_acts(hot, geometry, substrate, x, y)
    hot_second = _settle_acts(hot, geometry, substrate, x, y)
    assert any(
        not torch.equal(a, b) for a, b in zip(hot_first, hot_second, strict=True)
    )
