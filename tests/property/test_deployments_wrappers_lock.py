"""W64n: each deployment wrapper declares the task it builds.

The generic factory lock holds the shared io declaration. The domain
modules add named wrappers for common shapes (MNIST, CIFAR, ImageNet, Atari,
MuJoCo, forecasting/classification/anomaly, molecule/social) and a recurrent
RL model. Each wrapper is a fixed config mapping, so the contract is the
mapping: the shape it claims, the task it declares, the readout it selects.
The recurrent model additionally carries its hidden state across calls.
"""

from __future__ import annotations

import math
from typing import Literal

import pytest
import torch

from computronium.models.deployments import (
    DeploymentConfig,
)
from computronium.models.deployments.config import ModelConfig, config_to_dict
from computronium.models.deployments.deployment import (
    _head_output_dim,
    _input_dim,
)
from computronium.models.deployments.deployment import (
    create_graph_model as create_generic_graph_model,
)
from computronium.models.deployments.deployment import (
    create_vision_model as create_generic_vision_model,
)
from computronium.models.deployments.graph import (
    GraphTileNet,
    create_molecule_model,
    create_social_graph_model,
)
from computronium.models.deployments.rl import (
    RecurrentRLTileNet,
    RLTileNet,
    RLTileNetConfig,
    create_mujoco_model,
    create_recurrent_rl_model,
)
from computronium.models.deployments.timeseries import (
    TimeSeriesTileNet,
    create_anomaly_detection_model,
    create_classification_model,
    create_forecasting_model,
)
from computronium.models.deployments.vision import (
    ConvTileNet,
    create_cifar_model,
    create_mnist_model,
    create_vision_model,
)


def test_the_mnist_wrapper_declares_its_image_shape() -> None:
    model = create_mnist_model(neurons_per_tile=8)

    assert model.config.input_channels == 1
    assert model.config.input_size == 28
    assert model.config.num_classes == 10
    assert model.config.conv_channels == [16, 32, 64]
    assert model.output_dim == 10


def test_the_cifar_wrapper_declares_its_image_shape() -> None:
    model = create_cifar_model(neurons_per_tile=8)

    assert model.config.input_channels == 3
    assert model.config.input_size == 32
    assert model.config.conv_channels == [64, 128, 256]


def test_the_imagenet_wrapper_declares_its_class_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from computronium.models.deployments import vision

    captured: dict[str, object] = {}

    def spy(**kwargs: object) -> object:
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(vision, "create_vision_model", spy)
    vision.create_imagenet_model(num_classes=17, neurons_per_tile=8)

    assert captured == {
        "input_channels": 3,
        "input_size": 224,
        "num_classes": 17,
        "conv_channels": [64, 128, 256, 512],
        "kernel_sizes": [3, 3, 3, 3],
        "neurons_per_tile": 8,
        "use_pooling": True,
    }


def test_the_vision_wrapper_defaults_its_convolution_stack() -> None:
    torch.manual_seed(0)
    model = create_vision_model(input_channels=1, input_size=8, num_classes=3)
    logits = model(torch.randn(2, 1, 8, 8))

    assert model.config.conv_channels == [32, 64, 128]
    assert logits.shape == (2, 3)


def test_the_forecasting_wrapper_declares_its_horizon() -> None:
    torch.manual_seed(0)
    model = create_forecasting_model(
        input_dim=4,
        seq_len=6,
        pred_len=2,
        hidden_dim=8,
        neurons_per_tile=8,
        tiles_per_layer=4,
    )
    sequence = torch.randn(2, 6, 4)

    assert model.config.model_type == "forecasting"
    assert model.config.output_dim == 4
    assert model.config.pred_len == 2
    assert model(sequence).shape == (2, 2, 4)
    assert model.output_dim == model.head.config.output_dim == 8


def test_the_classification_wrapper_takes_labels() -> None:
    torch.manual_seed(0)
    model = create_classification_model(
        input_dim=4,
        seq_len=6,
        num_classes=3,
        hidden_dim=8,
        neurons_per_tile=8,
        tiles_per_layer=4,
    )
    sequence = torch.randn(2, 6, 4)

    stats = model.train_step(sequence, torch.tensor([0, 2]))

    assert model.config.model_type == "classification"
    assert model(sequence).shape == (2, 3)
    assert math.isfinite(stats["loss"])
    assert 0.0 <= stats["accuracy"] <= 1.0


def test_the_anomaly_wrapper_reconstructs_each_step() -> None:
    torch.manual_seed(0)
    model = create_anomaly_detection_model(
        input_dim=4,
        seq_len=6,
        hidden_dim=8,
        neurons_per_tile=8,
        tiles_per_layer=4,
    )
    sequence = torch.randn(2, 6, 4)

    scores, flags = model.detect_anomalies(sequence, threshold=0.5)

    assert model.config.model_type == "anomaly_detection"
    assert model(sequence).shape == (2, 6, 4)
    assert scores.shape == (2, 6)
    assert flags.shape == (2, 6)
    assert torch.isfinite(scores).all()


def test_the_molecule_wrapper_selects_a_deep_readout() -> None:
    model = create_molecule_model(atom_features=7, num_classes=3)

    assert (model.config.node_features, model.config.hidden_dim) == (7, 128)
    assert model.config.num_layers == 4
    assert model.config.aggregation == "mean"


def test_the_social_wrapper_selects_attention() -> None:
    model = create_social_graph_model(user_features=16, num_classes=2)

    assert (model.config.node_features, model.config.hidden_dim) == (16, 64)
    assert model.config.aggregation == "attention"


def test_the_atari_wrapper_flattens_the_observation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from computronium.models.deployments import rl

    captured: dict[str, object] = {}

    def spy(**kwargs: object) -> object:
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(rl, "create_rl_model", spy)
    rl.create_atari_model(obs_shape=(4, 84, 84), action_dim=4, neurons_per_tile=8)

    assert captured == {
        "obs_dim": 4 * 84 * 84,
        "action_dim": 4,
        "hidden_dim": 512,
        "neurons_per_tile": 8,
    }


def test_the_mujoco_wrapper_is_continuous() -> None:
    model = create_mujoco_model(obs_dim=10, action_dim=3, neurons_per_tile=8)

    assert model.config.action_type == "continuous"
    assert model.config.hidden_dim == 256


@pytest.mark.parametrize("rnn_type", ["lstm", "gru"])
def test_a_recurrent_model_carries_its_hidden_state(
    rnn_type: Literal["lstm", "gru"],
) -> None:
    torch.manual_seed(0)
    model = RecurrentRLTileNet(
        RLTileNetConfig(obs_dim=5, action_dim=2, neurons_per_tile=8),
        rnn_type=rnn_type,
        rnn_hidden_dim=8,
    )
    observations = torch.randn(3, 5)

    model.reset_hidden(batch_size=3, device=torch.device("cpu"))
    first = model(observations)
    second = model(observations)

    assert first.shape == (3, 2)
    assert torch.isfinite(first).all()
    assert torch.isfinite(second).all()


def test_the_recurrent_wrapper_forwards_a_batch() -> None:
    torch.manual_seed(0)
    model = create_recurrent_rl_model(
        obs_dim=5, action_dim=2, rnn_hidden_dim=8, neurons_per_tile=8
    )

    logits = model(torch.randn(3, 5))

    assert logits.shape == (3, 2)
    assert math.isfinite(logits.sum().item())


def test_a_model_built_from_kwargs_reads_the_same_config() -> None:
    vision = ConvTileNet(
        input_channels=1, input_size=8, num_classes=3, conv_channels=[8]
    )
    rl = RLTileNet(obs_dim=5, action_dim=2, neurons_per_tile=8)
    graph = GraphTileNet(
        node_features=5,
        num_classes=2,
        hidden_dim=8,
        neurons_per_tile=8,
        tiles_per_layer=4,
        num_layers=1,
    )
    temporal = TimeSeriesTileNet(
        input_dim=4,
        seq_len=6,
        hidden_dim=8,
        neurons_per_tile=8,
        tiles_per_layer=4,
        num_layers=1,
        model_type="classification",
        output_dim=3,
    )

    assert (vision.input_dim, vision.output_dim) == (64, 3)
    assert (rl.input_dim, rl.output_dim) == (5, 2)
    assert (graph.input_dim, graph.output_dim) == (5, 2)
    assert (temporal.input_dim, temporal.output_dim) == (4, 3)


def test_a_temporal_model_can_skip_positional_encoding() -> None:
    torch.manual_seed(0)
    model = TimeSeriesTileNet(
        input_dim=4,
        seq_len=6,
        hidden_dim=8,
        neurons_per_tile=8,
        tiles_per_layer=4,
        num_layers=1,
        model_type="classification",
        output_dim=3,
        use_positional_encoding=False,
    )

    assert model.feature_extractor.pos_encoding is None
    assert model(torch.randn(2, 6, 4)).shape == (2, 3)


def test_a_forecast_extends_a_sequence() -> None:
    torch.manual_seed(0)
    model = create_forecasting_model(
        input_dim=4,
        seq_len=6,
        pred_len=2,
        hidden_dim=8,
        neurons_per_tile=8,
        tiles_per_layer=4,
    )

    assert model.forecast(torch.randn(2, 6, 4), steps=2).shape == (2, 2, 4)
    assert model.forecast(torch.randn(2, 4, 4), steps=2).shape == (2, 2, 4)
    assert model.forecast(torch.randn(2, 6, 4)).shape == (2, 2, 4)


def test_a_discrete_policy_acts_and_reports_its_value() -> None:
    torch.manual_seed(0)
    model = RLTileNet(RLTileNetConfig(obs_dim=5, action_dim=2, neurons_per_tile=8))
    obs = torch.randn(3, 5)

    sampled, value, log_prob = model.act(obs)
    chosen, chosen_value, chosen_log_prob = model.act(obs, deterministic=True)

    assert sampled.shape == (3,)
    assert chosen.shape == (3,)
    assert value.shape == chosen_value.shape == (3,)
    assert log_prob.shape == chosen_log_prob.shape == (3, 1)
    assert model.get_value(obs).shape == (3,)
    assert model.feature_extractor.get_config().input_dim == 5


def test_a_continuous_policy_acts_and_evaluates_actions() -> None:
    torch.manual_seed(0)
    model = RLTileNet(
        RLTileNetConfig(
            obs_dim=5,
            action_dim=2,
            action_type="continuous",
            neurons_per_tile=8,
        )
    )
    obs = torch.randn(3, 5)

    action, value, log_prob = model.act(obs)
    evaluated, entropy, evaluated_value = model.evaluate_actions(obs, action)

    assert action.shape == (3, 2)
    assert value.shape == evaluated_value.shape == (3,)
    assert log_prob.shape == (3, 1)
    assert evaluated.shape == entropy.shape == (3,)
    assert model.act(obs, deterministic=True)[0].shape == (3, 2)


def test_the_generic_vision_model_runs_a_step() -> None:
    torch.manual_seed(0)
    model = create_generic_vision_model(
        input_channels=1, input_size=8, num_classes=3, neurons_per_tile=8
    )
    images = torch.randn(2, 1, 8, 8)

    logits = model(images)
    stats = model.train_step(images, torch.tensor([0, 2]))

    assert logits.shape == (2, 3)
    assert math.isfinite(stats["loss"])


def test_the_generic_graph_model_embeds_nodes() -> None:
    torch.manual_seed(0)
    model = create_generic_graph_model(
        node_features=5,
        num_classes=2,
        hidden_dim=8,
        neurons_per_tile=8,
        tiles_per_layer=4,
    )
    nodes = torch.randn(4, 5)
    edges = torch.tensor([[0, 1, 2, 3], [1, 2, 3, 0]])

    logits = model(nodes, edge_index=edges)

    assert logits.shape == (4, 2)


def test_an_unsupported_config_declares_no_dimension() -> None:
    config = DeploymentConfig()

    with pytest.raises(ValueError, match="DeploymentConfig"):
        _input_dim(config)
    with pytest.raises(ValueError, match="DeploymentConfig"):
        _head_output_dim(config)


def test_a_graph_model_without_a_batch_pools_every_node() -> None:
    torch.manual_seed(0)
    model = GraphTileNet(
        node_features=5,
        num_classes=2,
        hidden_dim=8,
        neurons_per_tile=8,
        tiles_per_layer=4,
        num_layers=1,
    )
    nodes = torch.randn(4, 5)
    edges = torch.tensor([[0, 1, 2, 3], [1, 2, 3, 0]])

    logits = model(nodes, edges)
    stats = model.train_step(nodes, edges, torch.tensor([0]))

    assert logits.shape == (1, 2)
    assert math.isfinite(stats["loss"])


def test_the_hidden_dim_helpers_declare_their_fallback() -> None:
    from computronium.models.deployments.config import (
        compute_hidden_dims,
        resolve_hidden_dims,
    )

    config = ModelConfig(name="x", input_dim=4, output_dim=2, hidden_dims=[4])

    assert resolve_hidden_dims(config, 8) == [4]
    assert resolve_hidden_dims(None, 8) == [8]
    assert resolve_hidden_dims(None, None) == []
    assert compute_hidden_dims(None, 3) == []
    assert compute_hidden_dims(8, 9, max_layers=5) == [8] * 5


def test_the_model_config_validates_its_dimensions() -> None:
    with pytest.raises(ValueError, match="input_dim"):
        ModelConfig(name="bad", input_dim=-1, output_dim=2)
    with pytest.raises(ValueError, match="output_dim"):
        ModelConfig(name="bad", input_dim=4, output_dim=0)

    config = ModelConfig(
        name="digits",
        input_dim=(1, 28, 28),  # type: ignore[arg-type]
        output_dim=10,
    )
    payload = config_to_dict(config)

    assert config.input_dim == 784
    assert all(value is not None for value in payload.values())
    assert payload["input_dim"] == 784
