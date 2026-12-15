"""Layout-aware fast-weight broadcast and per-sample rows.

The TODO144 fast-weight retry measured 25 of the 30 legal pairs and left
three shape failures: graph_classification (570 node rows vs 32 graphs),
proteins (944 vs 32) and tiny_shakespeare (4096 tokens vs 32). The state
stays per-sample ``[B, fast_weight_dim]``; a pooled graph layer broadcasts
through ``layout.pool.broadcast``, a sequence layer tiles over its tokens,
and ``step`` reads each sample's own rows.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import torch

from computronium.core.plasticity.fast_weights import FastWeightPlasticity
from computronium.ontology._utils import PoolContext
from computronium.ontology.geometry import ActivationLayout, LayerLayout
from computronium.state import CompositeState, SystemContext

if TYPE_CHECKING:
    import pytest


def _plasticity() -> FastWeightPlasticity:
    return FastWeightPlasticity(fast_weight_dim=16)


def _context(layout: ActivationLayout) -> SystemContext:
    geometry = SimpleNamespace(activation_layout=lambda batch_size: layout)
    return cast(
        "SystemContext",
        SimpleNamespace(geometry=geometry, device=torch.device("cpu")),
    )


def test_fast_weights_broadcasts_a_sequence_layout() -> None:
    plasticity = _plasticity()
    target = torch.zeros(6, 8)
    weights = torch.arange(32, dtype=torch.float32).reshape(2, 16)
    psi = {"fast_weights": weights}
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
    expected = weights[:, :8].repeat_interleave(3, dim=0)
    assert torch.equal(result[0], expected)


def test_fast_weights_broadcasts_a_pooled_graph_layout() -> None:
    plasticity = _plasticity()
    target = torch.zeros(5, 8)
    weights = torch.arange(32, dtype=torch.float32).reshape(2, 16)
    psi = {"fast_weights": weights}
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
    expected = weights[:, :8][pool.index]
    assert torch.equal(result[0], expected)


def test_fast_weights_step_reads_each_sequence_sample() -> None:
    plasticity = _plasticity()
    batch_size, tokens, in_dim, out_dim = 2, 3, 4, 2
    layout = ActivationLayout(
        layers=(
            LayerLayout(
                name="hidden",
                batch_mode="sequence",
                feature_shape=(out_dim,),
            ),
        ),
        batch_size=batch_size,
    )
    pre = torch.zeros(batch_size * tokens, in_dim)
    pre[2] = torch.ones(in_dim)
    pre[4] = torch.full((in_dim,), 2.0)
    post = torch.ones(batch_size * tokens, out_dim)
    psi = {"fast_weights": torch.zeros(batch_size, 16)}
    z = CompositeState(activity={"x": pre, "y": post}, plastic={}, substrate={})

    result = plasticity.step(psi, z, _context(layout))
    fast_weights = result["fast_weights"]
    assert fast_weights[0].abs().sum() > 0
    assert fast_weights[1].abs().sum() > 0
    assert not torch.allclose(fast_weights[0], fast_weights[1])


def test_fast_weights_step_pools_graph_nodes_per_sample() -> None:
    plasticity = _plasticity()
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
                feature_shape=(3, 4),
            ),
        ),
        batch_size=2,
        pool=pool,
    )
    pre = torch.zeros(5, 4)
    pre[3] = torch.ones(4)
    post = torch.ones(2, 2)
    psi = {"fast_weights": torch.zeros(5, 16)}
    z = CompositeState(activity={"x": pre, "y": post}, plastic={}, substrate={})

    result = plasticity.step(psi, z, _context(layout))
    fast_weights = result["fast_weights"]
    assert fast_weights.shape == (2, 16)
    assert fast_weights[0].abs().sum() == 0
    assert fast_weights[1].abs().sum() > 0


def test_causal_transformer_layout_matches_token_acts() -> None:
    from computronium.ontology.geometry import GeometryConfig, geometry_from_config
    from computronium.ontology.substrate import DigitalSubstrate

    config = GeometryConfig.causal_transformer(
        vocab_size=16, d_model=8, n_layers=1, n_heads=2, seq_len=4
    )
    geom = geometry_from_config(config)
    tokens = torch.randint(0, 16, (2, 4))
    acts = geom.forward_with_intermediates(tokens, DigitalSubstrate())
    layout = geom.activation_layout(batch_size=2)

    assert len(layout.layers) == len(acts)
    for layer, act in zip(layout.layers, acts, strict=True):
        assert layer.batch_mode == "sequence"
        assert layer.feature_shape[-1] == act.shape[-1]


def test_bound_backend_forwards_graph_kwargs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from computronium.acceleration.bound_backends import FastWeightKernelBackend
    from computronium.core import pipeline

    seen: dict[str, object] = {}

    def _fake_train_step(*args: object, **kwargs: object) -> dict[str, float]:
        assert args
        seen.update(kwargs)
        return {"loss": 0.0}

    class _Plasticity:
        def initial_psi(
            self, context: object, batch_size: int
        ) -> dict[str, torch.Tensor]:
            return {"fast_weights": torch.zeros(batch_size)}

    class _System:
        substrate = object()
        geometry = object()
        dynamics = object()
        credit = object()
        update = object()
        loss_fn = None
        plasticity = _Plasticity()
        context = object()

    monkeypatch.setattr(pipeline, "run_train_step", _fake_train_step)
    backend = FastWeightKernelBackend()
    backend.bind_system(_System())  # type: ignore[arg-type]
    edge_index = torch.tensor([[0], [0]])
    batch = torch.tensor([0])
    backend.train_step(
        torch.zeros(2, 3),
        torch.zeros(1),
        edge_index=edge_index,
        batch=batch,
        ignored="drop",
    )

    assert seen["edge_index"] is edge_index
    assert seen["batch"] is batch
    assert "ignored" not in seen
