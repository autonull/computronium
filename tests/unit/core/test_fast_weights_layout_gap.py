"""Capability gap: fast weights has no sequence or pooled-node broadcast.

The TODO144 fast-weight retry measured 25 of the 30 legal pairs and left
three shape failures: graph_classification (570 node rows vs 32 graphs),
proteins (944 vs 32) and tiny_shakespeare (4096 tokens vs 32). The state
is per-sample ``[B, fast_weight_dim]``; the layers are ``[B*T, feat]`` or
pooled-node ``[B*N, feat]``. These strict xfails flip to xpass when the
layout-aware broadcast lands.
"""

from __future__ import annotations

import pytest
import torch

from computronium.core.plasticity.fast_weights import FastWeightPlasticity
from computronium.ontology._utils import PoolContext
from computronium.ontology.geometry import ActivationLayout, LayerLayout


def _plasticity() -> FastWeightPlasticity:
    return FastWeightPlasticity(fast_weight_dim=16)


@pytest.mark.xfail(
    strict=True,
    reason="TODO144 gap: fast weights broadcasts a sequence layer [B*T, feat]",
)
def test_fast_weights_broadcasts_a_sequence_layout() -> None:
    plasticity = _plasticity()
    target = torch.zeros(6, 8)
    psi = {"fast_weights": torch.zeros(2, 16)}
    layout = ActivationLayout(
        layers=(
            LayerLayout(
                name="hidden",
                batch_mode="sequence",
                feature_shape=(8,),
            ),
        ),
        batch_size=2,
    )

    result = plasticity.modulate([target], psi, layout)
    assert isinstance(result, list)
    assert result[0].shape == target.shape


@pytest.mark.xfail(
    strict=True,
    reason="TODO144 gap: fast weights broadcasts pooled graph nodes [B*N, feat]",
)
def test_fast_weights_broadcasts_a_pooled_graph_layout() -> None:
    plasticity = _plasticity()
    target = torch.zeros(5, 8)
    psi = {"fast_weights": torch.zeros(2, 16)}
    pool = PoolContext(
        index=torch.tensor([0, 0, 1, 1, 1]),
        counts=torch.tensor([2.0, 3.0]),
        mean=True,
    )
    layout = ActivationLayout(
        layers=(
            LayerLayout(
                name="hidden",
                batch_mode="sample",
                feature_shape=(3, 8),
            ),
        ),
        batch_size=2,
        pool=pool,
    )

    result = plasticity.modulate([target], psi, layout)
    assert isinstance(result, list)
    assert result[0].shape == target.shape
