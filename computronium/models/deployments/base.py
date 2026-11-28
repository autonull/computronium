"""Unified base configuration and factory for TileNet deployments.

Consolidates the configuration hierarchies and factory patterns shared across
the vision, time-series, RL, and graph deployment modules. Shared NN modules
(feature extractors, graph layers, scatter utilities) live in the private
``_feature_extractors`` module and are re-exported by the public deployment
submodules for backward-compatible imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, cast

from computronium.core.local_learning import (
    TaskHandler,
    TileAlgorithm,
    TileAlgorithmConfig,
)

type TaskType = Literal["classification", "regression", "binary", "multilabel"]

__all__ = [
    "ConvDeploymentConfig",
    "DeploymentConfig",
    "GraphDeploymentConfig",
    "RLDeploymentConfig",
    "TemporalDeploymentConfig",
    "build_tile_head",
]


# =============================================================================
# Base Deployment Configuration
# =============================================================================


@dataclass(frozen=True, slots=True)
class DeploymentConfig:
    """Base configuration shared by all TileNet deployments.

    Attributes:
        neurons_per_tile: Number of neurons in each tile.
        tiles_per_layer: Number of tiles per layer.
        num_fc_layers: Number of fully-connected layers in the head.
        learning_rate: Base learning rate.
        dropout: Dropout probability.
        weight_decay: Weight decay coefficient.
        algorithm: Tile algorithm (ep, fa, tp, pc, hebbian, snn).
        mode: Learning mode (pc, ep, backprop).
        inference_steps: Number of inference/relaxation steps.
        step_size: Step size for relaxation dynamics.
        beta: Beta parameter for EP nudging.
        activation: Activation function.
        task_type: Type of task (classification, regression, etc.).
        equitile_kwargs: Additional kwargs passed to EquiTileConfig.
    """

    neurons_per_tile: int = 64
    tiles_per_layer: int = 4
    num_fc_layers: int = 2
    learning_rate: float = 1e-3
    dropout: float = 0.1
    weight_decay: float = 1e-4
    algorithm: Literal["ep", "fa", "tp", "pc", "hebbian", "snn"] = "ep"
    mode: Literal["pc", "ep", "backprop"] = "pc"
    inference_steps: int = 10
    step_size: float = 0.1
    beta: float = 0.1
    activation: Literal["tanh", "relu", "gelu", "silu"] = "gelu"
    task_type: Literal["classification", "regression", "binary", "multilabel"] = (
        "classification"
    )
    equitile_kwargs: dict = field(default_factory=dict)

    @property
    def head_task_type(self) -> str:
        """Task type the deployment head must implement."""
        return self.task_type


@dataclass(frozen=True, slots=True)
class ConvDeploymentConfig(DeploymentConfig):
    """Configuration for convolutional (vision) deployments."""

    input_channels: int = 3
    input_size: int = 32
    num_classes: int = 10
    conv_channels: list[int] = field(default_factory=lambda: [32, 64, 128])
    kernel_sizes: list[int] = field(default_factory=lambda: [3, 3, 3])
    use_pooling: bool = True
    pooling_size: int = 2


@dataclass(frozen=True, slots=True)
class TemporalDeploymentConfig(DeploymentConfig):
    """Configuration for temporal (time series) deployments."""

    seq_len: int = 100
    pred_len: int = 10
    input_dim: int = 10
    output_dim: int = 1
    model_type: Literal["forecasting", "classification", "anomaly_detection"] = (
        "forecasting"
    )
    hidden_dim: int = 64
    num_layers: int = 3
    attention_heads: int = 4
    use_positional_encoding: bool = True
    use_temporal_attention: bool = True

    @property
    def head_task_type(self) -> str:
        """Forecasting predicts values; every other temporal model classifies."""
        return "regression" if self.model_type == "forecasting" else self.task_type


@dataclass(frozen=True, slots=True)
class RLDeploymentConfig(DeploymentConfig):
    """Configuration for RL deployments."""

    obs_dim: int = 8
    action_dim: int = 4
    action_type: Literal["discrete", "continuous"] = "discrete"
    hidden_dim: int = 128
    num_layers: int = 2
    log_std_init: float = 0.0
    log_std_min: float = -20
    log_std_max: float = 2
    entropy_coef: float = 0.01
    value_coef: float = 0.5
    max_grad_norm: float = 0.5


@dataclass(frozen=True, slots=True)
class GraphDeploymentConfig(DeploymentConfig):
    """Configuration for graph deployments."""

    node_features: int = 10
    hidden_dim: int = 64
    num_classes: int = 2
    num_layers: int = 3
    attention_heads: int = 4
    aggregation: Literal["mean", "sum", "max", "attention"] = "mean"
    readout: Literal["mean", "sum", "max", "attention"] = "mean"


# =============================================================================
# Generic Factory Function
# =============================================================================


def build_tile_head(
    config: DeploymentConfig,
    input_dim: int,
    output_dim: int,
    **kwargs,
) -> TileAlgorithm:
    """Build a substrate ``TileAlgorithm`` head from a deployment config.

    Canonical head construction for the deployment model classes: maps the
    shared deployment fields (topology, algorithm, optimizer knobs) onto
    ``TileAlgorithmConfig`` and injects a ``TaskHandler`` for the target task.
    ``equitile_kwargs`` and any explicit ``kwargs`` spill into the substrate
    ``extra`` bucket (separate per-algorithm knobs).

    Args:
        config: DeploymentConfig subclass instance.
        input_dim: Feature dimension the head consumes (extractor output).
        output_dim: Model output dimension.
        **kwargs: Additional substrate config field overrides.

    Returns:
        A configured TileAlgorithm head.
    """
    extra = dict(config.equitile_kwargs)
    extra.update(kwargs)
    algorithm = getattr(config, "algorithm", config.mode)
    task_type: TaskType = (
        cast("TaskType", config.head_task_type)
        if config.head_task_type
        in {"classification", "regression", "binary", "multilabel"}
        else "classification"
    )
    head_config = TileAlgorithmConfig(
        input_dim=input_dim,
        output_dim=output_dim,
        neurons_per_tile=config.neurons_per_tile,
        tiles_per_layer=config.tiles_per_layer,
        num_hidden_layers=config.num_fc_layers,
        algorithm=algorithm,
        mode=config.mode,
        learning_rate=config.learning_rate,
        beta=config.beta,
        step_size=config.step_size,
        free_steps=config.inference_steps,
        nudged_steps=config.inference_steps,
        extra=extra,
    )
    return TileAlgorithm(
        head_config,
        task_handler=TaskHandler(task_type=task_type, output_dim=output_dim),
    )
