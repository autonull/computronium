"""TODO156 — the fast-weight projection memory ceiling."""

from __future__ import annotations

from computronium.experiment.kernel.compose import compose_configs
from computronium.measure.systems import coordinate_for, refusal_for
from computronium.ontology.system import (
    FAST_WEIGHT_PROJECTION_CEILING,
    SystemConfig,
)

_AXES = {
    "substrate": "digital",
    "geometry": "feedforward",
    "dynamics": "instantaneous",
    "plasticity": "fast_weights",
    "credit": "gradient",
    "update": "euclidean",
}


def test_the_dvs_fast_weight_projection_is_refused() -> None:
    coordinate = coordinate_for(_AXES, "dvs_gestures", device="cpu")
    coordinate.params["plasticity.fast_weight_dim"] = 747

    refusal = refusal_for(coordinate, "dvs_gestures", device="cpu")

    assert refusal is not None
    assert "fast_weights projects" in refusal


def test_the_cifar_projection_stays_under_the_ceiling() -> None:
    assert FAST_WEIGHT_PROJECTION_CEILING >= 3_072 * 10 * 747
    coordinate = coordinate_for(_AXES, "cifar10", device="cpu")
    coordinate.params["plasticity.fast_weight_dim"] = 747

    assert refusal_for(coordinate, "cifar10", device="cpu") is None


def test_the_ceiling_is_checked_before_any_projection_is_built() -> None:
    coordinate = coordinate_for(_AXES, "cifar10", device="cpu")
    coordinate.params["plasticity.fast_weight_dim"] = 747
    config = compose_configs(
        coordinate=coordinate,
        geometry={},
        input_shape=(3, 32, 32),
        output_dim=10,
        param_budget=50_000,
    )
    assert config.dynamics is not None
    assert isinstance(config, SystemConfig)
    assert FAST_WEIGHT_PROJECTION_CEILING >= 3_072 * 10 * 747
    config.validate()
