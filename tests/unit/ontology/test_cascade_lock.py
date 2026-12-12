"""The cascade is a brake: a synapse that keeps flipping gets harder to move.

Benna–Fusi metaplasticity is a threshold, not a gain: a parameter whose step
direction keeps disagreeing with its history raises its own cascade level and
becomes *less* plastic. The implementation read ``1 + cascade`` as a
multiplier, which made a flipping parameter move faster, so on digits the rule
sat at 0.131 against a 0.889 control (measured 2026-12-07).
"""

from __future__ import annotations

import torch

from computronium.ontology.geometry import FeedforwardGeometry, GeometryConfig
from computronium.ontology.update import CascadeSynapseUpdate, ParameterUpdateConfig

NAME = "layer_0_weight"


def _geometry() -> FeedforwardGeometry:
    return FeedforwardGeometry(
        GeometryConfig.feedforward(input_dim=4, output_dim=2, hidden_dims=(4,))
    )


def _step(update: CascadeSynapseUpdate, params: dict[str, torch.Tensor], grad: float):
    before = params[NAME].clone()
    out = update.step(params, [torch.full_like(before, grad)], _geometry())
    return (out[NAME] - before).abs().mean().item()


def test_a_flipped_direction_brakes_the_next_step() -> None:
    update = CascadeSynapseUpdate(ParameterUpdateConfig.cascade_synapse())
    params = {NAME: torch.zeros(4, 4)}

    first = _step(update, params, 0.1)
    second = _step(update, params, -0.1)
    third = _step(update, params, 0.1)

    assert second < first
    assert third < second


def test_a_steady_direction_does_not_brake() -> None:
    update = CascadeSynapseUpdate(ParameterUpdateConfig.cascade_synapse())
    params = {NAME: torch.zeros(4, 4)}

    first = _step(update, params, 0.1)
    second = _step(update, params, 0.1)

    assert second == first
