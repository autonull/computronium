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


def test_fast_weights_broadcasts_node_weights_to_a_graph_readout() -> None:
    plasticity = _plasticity()
    target = torch.zeros(2, 8)
    weights = torch.arange(80, dtype=torch.float32).reshape(5, 16)
    psi = {"fast_weights": weights}
    pool = PoolContext(
        index=torch.tensor([0, 0, 1, 1, 1]),
        counts=torch.tensor([2.0, 3.0]),
        mean=True,
    )
    layout = ActivationLayout(
        layers=(
            LayerLayout(
                name="output",
                batch_mode="sample",
                feature_shape=(8,),
                is_readout=True,
            ),
        ),
        batch_size=2,
        pool=pool,
    )

    result = plasticity.modulate([target], psi, layout)
    assert isinstance(result, list)
    assert result[0].shape == target.shape
    expected = pool.pool(weights[:, :8])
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


def test_fast_weights_step_pools_node_posts_per_graph() -> None:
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
    post = torch.zeros(5, 2)
    post[4] = torch.ones(2)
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


def test_composed_system_forwards_graph_kwargs_to_kernel_backend() -> None:
    from computronium.core.system_trainer import compose_system

    seen: dict[str, object] = {}

    class _Backend:
        def bind_system(self, _system: object) -> None:
            return None

        def train_step(
            self, _x: torch.Tensor, _y: torch.Tensor, **kwargs: object
        ) -> dict[str, float]:
            seen.update(kwargs)
            return {"loss": 0.0}

    system = compose_system(*(SimpleNamespace() for _ in range(5)))  # type: ignore[arg-type]
    system.attach_kernel_backend(_Backend())  # type: ignore[arg-type]
    edge_index = torch.tensor([[0], [0]])
    batch = torch.tensor([0])
    system.train_step(
        torch.zeros(2, 3), torch.zeros(1), edge_index=edge_index, batch=batch
    )

    assert seen["edge_index"] is edge_index
    assert seen["batch"] is batch


def test_null_joint_system_forwards_graph_kwargs() -> None:
    from computronium.core.system_trainer import compose_joint_system
    from computronium.ontology import NullPlasticity

    seen: dict[str, object] = {}

    class _Backend:
        def bind_system(self, _system: object) -> None:
            return None

        def train_step(
            self, _x: torch.Tensor, _y: torch.Tensor, **kwargs: object
        ) -> dict[str, float]:
            seen.update(kwargs)
            return {"loss": 0.0}

    system = compose_joint_system(
        substrate=SimpleNamespace(),  # type: ignore[arg-type]
        geometry=SimpleNamespace(),  # type: ignore[arg-type]
        dynamics=SimpleNamespace(),  # type: ignore[arg-type]
        plasticity=NullPlasticity(),
        credit=SimpleNamespace(),  # type: ignore[arg-type]
        update=SimpleNamespace(),  # type: ignore[arg-type]
    )
    system.attach_kernel_backend(_Backend())  # type: ignore[arg-type]
    edge_index = torch.tensor([[0], [0]])
    batch = torch.tensor([0])
    system.train_step(
        torch.zeros(2, 3), torch.zeros(1), edge_index=edge_index, batch=batch
    )

    assert seen["edge_index"] is edge_index
    assert seen["batch"] is batch


def test_null_joint_system_forwards_forward_graph_kwargs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from computronium.core.system_trainer import factory, joint
    from computronium.ontology import NullPlasticity

    seen: dict[str, object] = {}

    class _Inner:
        substrate = SimpleNamespace()
        geometry = SimpleNamespace()
        dynamics = SimpleNamespace()
        credit = SimpleNamespace()
        update = SimpleNamespace()
        loss_fn = None

        def forward(self, x: torch.Tensor, **kwargs: object) -> torch.Tensor:
            seen.update(kwargs)
            return x

    monkeypatch.setattr(factory, "compose_system", lambda *a, **k: _Inner())
    system = joint.compose_joint_system(
        substrate=SimpleNamespace(),  # type: ignore[arg-type]
        geometry=SimpleNamespace(),  # type: ignore[arg-type]
        dynamics=SimpleNamespace(),  # type: ignore[arg-type]
        plasticity=NullPlasticity(),
        credit=SimpleNamespace(),  # type: ignore[arg-type]
        update=SimpleNamespace(),  # type: ignore[arg-type]
    )
    edge_index = torch.tensor([[0], [0]])
    batch = torch.tensor([0])
    out = system.forward(torch.zeros(2, 3), edge_index=edge_index, batch=batch)

    assert out.shape == (2, 3)
    assert seen["edge_index"] is edge_index
    assert seen["batch"] is batch
