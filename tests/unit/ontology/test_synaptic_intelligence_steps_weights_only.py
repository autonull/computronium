"""Lock: Synaptic Intelligence pairs gradients with learnable weights only.

The rule kept every store name containing ``weight``, which includes the 1-D
LayerNorm weights a causal transformer carries. The pseudo-gradient list holds
only the 2-D weight matrices, so the zip slid onto the wrong tensors and
``step`` died on a shape mismatch: tiny_shakespeare / causal_transformer /
update=synaptic_intelligence raised ``size of tensor a (120) ... b (40)``
(measured 2026-12-15).

The rule now reads the same learnable-weight table the credit emits, so the
pairing is by construction.
"""

from __future__ import annotations

import torch

from computronium.ontology.geometry import GeometryConfig, geometry_from_config
from computronium.ontology.update import (
    ParameterUpdateConfig,
    SynapticIntelligenceUpdate,
)
from computronium.ontology.utils import _learnable_weight_names

_LEARNED = frozenset({
    "embed.weight",
    "blocks.0.in_proj.weight",
    "blocks.0.out_proj.weight",
    "blocks.0.ffn1.weight",
    "blocks.0.ffn2.weight",
    "head.weight",
})


def _geometry():
    return geometry_from_config(
        GeometryConfig.causal_transformer(
            vocab_size=17, d_model=16, n_layers=1, n_heads=2, seq_len=8
        )
    )


def test_the_update_moves_only_the_learnable_weight_matrices() -> None:
    geometry = _geometry()
    names = _learnable_weight_names(geometry.params)
    update = SynapticIntelligenceUpdate(ParameterUpdateConfig.synaptic_intelligence())
    grads = [torch.ones_like(geometry.params[name]) for name in names]
    before = {name: param.detach().clone() for name, param in geometry.params.items()}

    updated = update.step(geometry.params, grads, geometry)

    assert set(names) == _LEARNED
    assert set(updated) == set(before)
    moved = {name for name in updated if not torch.equal(updated[name], before[name])}
    assert moved == _LEARNED
    assert all(
        torch.equal(updated[name], before[name])
        for name in before
        if name not in _LEARNED
    )
