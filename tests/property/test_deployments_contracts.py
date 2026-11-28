"""W64m: a deployment config declares its io, and the head it builds fits it.

The generic factory described four domains, but it sized a forecasting model's
output from ``output_dim`` (one value per sample) while the temporal head
produced ``pred_len * output_dim`` values, declared a classification task for a
regression head, and gave a graph model the input width ``0``. The domain
modules and the generic factory also carried separate copies of the config
hierarchy and the head builder, so the same name meant two classes.

These tests hold the factory to one declaration: the config names the input,
output and task, and the model, the head and the domain modules all read it.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Literal

import pytest
import torch
from torch import nn

from computronium.models.deployments import (
    ConvDeploymentConfig,
    DeploymentDomain,
    TileDeploymentModel,
    VisionAugmentation,
    create_deployment_model,
    create_graph_model,
    create_rl_model,
    create_timeseries_model,
    create_vision_model,
)
from computronium.models.deployments.base import build_tile_head
from computronium.models.deployments.deployment import (
    _FEATURE_EXTRACTORS,
    get_feature_extractor,
    register_feature_extractor,
)
from computronium.models.deployments.graph import GraphTileNet, GraphTileNetConfig
from computronium.models.deployments.rl import (
    RLTileNet,
    RLTileNetConfig,
    RolloutBuffer,
    compute_gae,
)
from computronium.models.deployments.timeseries import (
    TimeSeriesConfig,
    TimeSeriesTileNet,
)
from computronium.models.deployments.vision import ConvTileNet, ConvTileNetConfig

if TYPE_CHECKING:
    from collections.abc import Callable

_ARMS = [
    (
        "vision",
        create_vision_model,
        {"input_channels": 1, "input_size": 8, "num_classes": 3},
        1 * 8 * 8,
        3,
        "classification",
    ),
    (
        "rl",
        create_rl_model,
        {"obs_dim": 5, "action_dim": 2, "neurons_per_tile": 8},
        5,
        2,
        "classification",
    ),
    (
        "timeseries",
        create_timeseries_model,
        {
            "input_dim": 4,
            "seq_len": 6,
            "pred_len": 2,
            "hidden_dim": 8,
            "neurons_per_tile": 8,
            "tiles_per_layer": 4,
        },
        4,
        2,
        "regression",
    ),
    (
        "timeseries",
        create_timeseries_model,
        {
            "input_dim": 4,
            "seq_len": 6,
            "model_type": "classification",
            "output_dim": 3,
            "hidden_dim": 8,
            "neurons_per_tile": 8,
            "tiles_per_layer": 4,
        },
        4,
        3,
        "classification",
    ),
    (
        "timeseries",
        create_timeseries_model,
        {
            "input_dim": 4,
            "seq_len": 6,
            "model_type": "anomaly_detection",
            "hidden_dim": 8,
            "neurons_per_tile": 8,
            "tiles_per_layer": 4,
        },
        4,
        4,
        "classification",
    ),
    (
        "graph",
        create_graph_model,
        {
            "node_features": 5,
            "num_classes": 2,
            "hidden_dim": 8,
            "neurons_per_tile": 8,
            "tiles_per_layer": 4,
        },
        5,
        2,
        "classification",
    ),
]


def test_the_domain_enum_is_the_factory_population() -> None:
    assert {domain.value for domain in DeploymentDomain} == {
        "vision",
        "rl",
        "timeseries",
        "graph",
    }


@pytest.mark.parametrize(
    ("domain", "factory", "kwargs", "input_dim", "output_dim", "task_type"),
    _ARMS,
)
def test_a_factory_declares_the_io_its_head_consumes(
    domain: str,
    factory: Callable[..., TileDeploymentModel],
    kwargs: dict[str, object],
    input_dim: int,
    output_dim: int,
    task_type: str,
) -> None:
    model = factory(**kwargs)

    assert isinstance(model, TileDeploymentModel)
    assert model.domain == domain
    assert (model.input_dim, model.output_dim) == (input_dim, output_dim)
    assert model.head.config.output_dim == output_dim
    assert model.head.task_handler.task_type == task_type


def test_an_unknown_domain_is_refused_by_name() -> None:
    with pytest.raises(ValueError, match="audio"):
        create_deployment_model("audio")


def test_a_registered_extractor_replaces_the_domain_default() -> None:
    class StubExtractor(nn.Module):
        output_dim = 7

        def forward(self, x: torch.Tensor, **kwargs) -> torch.Tensor:
            return x.mean(dim=(1, 2, 3), keepdim=True).expand(-1, self.output_dim)

    register_feature_extractor("vision", lambda _config: StubExtractor())
    try:
        model = create_vision_model(input_channels=1, input_size=8, num_classes=3)
    finally:
        _FEATURE_EXTRACTORS.pop("vision", None)

    assert isinstance(model.feature_extractor, StubExtractor)
    assert model.head.config.input_dim == StubExtractor.output_dim


def test_the_extractor_lookup_normalizes_the_domain() -> None:
    extractor = get_feature_extractor("VISION", ConvDeploymentConfig())

    assert type(extractor).__name__ == "VisionFeatureExtractor"


def test_the_head_carries_the_config_and_the_spilled_kwargs() -> None:
    config = ConvDeploymentConfig(
        equitile_kwargs={"weight_decay": 0.2},
        algorithm="fa",
        mode="backprop",
        inference_steps=4,
    )
    head = build_tile_head(config, input_dim=6, output_dim=3, importance_lr=0.5)

    assert head.config.algorithm == "fa"
    assert head.config.mode == "backprop"
    assert head.config.free_steps == 4
    assert head.config.extra == {"weight_decay": 0.2, "importance_lr": 0.5}


def test_a_forecasting_head_scores_values_with_mse() -> None:
    torch.manual_seed(0)
    model = create_timeseries_model(
        input_dim=4,
        seq_len=6,
        pred_len=2,
        hidden_dim=8,
        neurons_per_tile=8,
        tiles_per_layer=4,
    )
    logits = model(torch.randn(2, 6, 4))[:, : model.output_dim]

    assert model.head.compute_loss(logits, logits).item() == pytest.approx(0.0)
    assert model.head.compute_metrics(logits, logits) == pytest.approx(1.0)


def test_a_vision_model_trains_on_images() -> None:
    model = ConvTileNet(
        ConvTileNetConfig(
            input_channels=1,
            input_size=8,
            num_classes=3,
            conv_channels=[8, 16],
            neurons_per_tile=8,
        )
    )
    images = torch.randn(2, 1, 8, 8)

    logits, features = model(images, return_features=True)
    stats = model.train_step(images, torch.tensor([0, 2]))

    assert logits.shape == (2, 3)
    assert features.shape[0] == 2
    assert math.isfinite(stats["loss"])
    assert model.extract_features(images).shape == features.shape


def test_vision_augmentation_crops_and_normalizes() -> None:
    crops = VisionAugmentation(
        random_crop=True, crop_size=4, mean=(0.0, 0.0, 0.0), std=(1.0, 1.0, 1.0)
    )
    batch = torch.ones(1, 3, 8, 8)

    assert crops(batch).shape == (1, 3, 4, 4)
    assert torch.equal(crops(batch), torch.ones(1, 3, 4, 4))

    jitter = VisionAugmentation(color_jitter=True, normalize=False)
    torch.manual_seed(0)
    assert (jitter(batch) > 0).all()

    flip = VisionAugmentation(random_flip=True, normalize=False)
    torch.manual_seed(0)
    assert flip(batch).shape == batch.shape
    for _ in range(8):
        flipped = flip._random_flip(batch)
        assert torch.equal(flipped, batch) or torch.equal(flipped, batch.flip(-1))


def test_a_timeseries_model_pools_a_sequence() -> None:
    torch.manual_seed(0)
    model = TimeSeriesTileNet(
        TimeSeriesConfig(
            input_dim=4,
            seq_len=6,
            hidden_dim=8,
            neurons_per_tile=8,
            tiles_per_layer=4,
            num_layers=1,
            model_type="classification",
            output_dim=4,
        )
    )
    sequence = torch.randn(2, 6, 4)

    stats = model.train_step(sequence, torch.tensor([0, 3]))

    assert model(sequence).shape == (2, 4)
    assert math.isfinite(stats["loss"])
    assert 0.0 <= stats["accuracy"] <= 1.0


@pytest.mark.parametrize("readout", ["mean", "sum", "max", "attention"])
def test_a_graph_model_reads_nodes_out_by_batch(
    readout: Literal["mean", "sum", "max", "attention"],
) -> None:
    model = GraphTileNet(
        GraphTileNetConfig(
            node_features=5,
            hidden_dim=8,
            neurons_per_tile=8,
            tiles_per_layer=4,
            num_layers=1,
            num_classes=2,
            readout=readout,
        )
    )
    nodes = torch.randn(4, 5)
    edges = torch.tensor([[0, 1, 2, 3], [1, 2, 3, 0]])
    batch = torch.tensor([0, 0, 1, 1])

    logits, embeddings = model(nodes, edges, batch, return_node_embeddings=True)
    predictions = model.predict(nodes, edges, batch)
    stats = model.train_step(nodes, edges, torch.tensor([0, 1]), batch)

    assert logits.shape == (2, 2)
    assert embeddings.shape == (4, 8)
    assert predictions.shape == (2,)
    assert math.isfinite(stats["loss"])


def test_a_rollout_buffer_hands_back_normalized_advantages() -> None:
    torch.manual_seed(0)
    buffer = RolloutBuffer(obs_dim=5, action_dim=2)
    for step in range(3):
        buffer.add(
            obs=torch.randn(5),
            action=torch.tensor(step),
            reward=torch.tensor(1.0),
            done=torch.tensor(0.0),
            value=torch.tensor(0.5),
            log_prob=torch.tensor(-0.1),
        )

    obs, actions, advantages, returns, log_probs = buffer.get(
        gamma=0.9, lam=0.8, last_value=0.3
    )

    assert len(buffer) == 0
    assert obs.shape == (3, 5)
    assert actions.shape == (3,)
    assert log_probs.shape == (3,)
    assert returns.shape == (3,)
    assert advantages.mean().item() == pytest.approx(0.0, abs=1e-6)
    assert advantages.std().item() == pytest.approx(1.0, abs=1e-4)


def test_gae_accumulates_a_two_step_return() -> None:
    advantages, returns = compute_gae(
        rewards=torch.tensor([1.0, 2.0]),
        values=torch.tensor([0.5, 0.6]),
        dones=torch.tensor([0.0, 1.0]),
        gamma=0.9,
        lam=0.8,
        last_value=0.4,
    )

    assert advantages.tolist() == pytest.approx([2.048, 1.4])
    assert returns.tolist() == pytest.approx([2.548, 2.0])


def test_an_rl_model_runs_a_ppo_step() -> None:
    model = RLTileNet(RLTileNetConfig(obs_dim=5, action_dim=2, neurons_per_tile=8))
    obs = torch.randn(3, 5)

    stats = model.train_step(
        obs=obs,
        actions=torch.tensor([0, 1, 0]),
        advantages=torch.randn(3),
        returns=torch.randn(3),
        old_log_probs=torch.randn(3),
    )

    assert stats.keys() == {
        "total_loss",
        "policy_loss",
        "value_loss",
        "entropy_loss",
        "entropy",
        "ratio",
    }
    assert all(math.isfinite(value) for value in stats.values())
