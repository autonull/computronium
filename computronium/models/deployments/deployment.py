"""Unified TileNet Deployment Models.

Consolidates vision, RL, time-series, and graph deployments into a single
factory with a shared `FeatureExtractor` protocol. Eliminates ~3000 lines
of duplicate boilerplate across the four domain-specific modules.

Usage:
    from computronium.models.deployments import create_deployment_model

    # Vision
    model = create_deployment_model("vision", input_channels=3, num_classes=10)

    # RL
    model = create_deployment_model("rl", obs_dim=8, action_dim=4)

    # Time Series
    model = create_deployment_model("timeseries", input_dim=10, seq_len=100)

    # Graph
    model = create_deployment_model("graph", node_features=10, num_classes=2)
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from torch import nn

from computronium.core.model import BioModel
from computronium.core.tile.feature_extractors import (
    ConvFeatureExtractor,
    GraphFeatureExtractor,
    TemporalFeatureExtractor,
)
from computronium.models.deployments._feature_extractors import (
    RLFeatureExtractor,
    tile_model_factory,
)
from computronium.models.deployments.base import (
    ConvDeploymentConfig,
    DeploymentConfig,
    GraphDeploymentConfig,
    RLDeploymentConfig,
    TemporalDeploymentConfig,
    build_tile_head,
)
from computronium.models.deployments.config import ModelConfig

if TYPE_CHECKING:
    from collections.abc import Callable

    from torch import Tensor

    from computronium.core.local_learning import TileAlgorithm

__all__ = [
    "ConvDeploymentConfig",
    "DeploymentConfig",
    "DeploymentDomain",
    "FeatureExtractor",
    "GraphDeploymentConfig",
    "RLDeploymentConfig",
    "TemporalDeploymentConfig",
    "TileDeploymentModel",
    "create_deployment_model",
    "create_graph_model",
    "create_rl_model",
    "create_timeseries_model",
    "create_vision_model",
]


# =============================================================================
# Domain Enum
# =============================================================================


class DeploymentDomain(StrEnum):
    """Supported deployment domains."""

    VISION = "vision"
    RL = "rl"
    TIMESERIES = "timeseries"
    GRAPH = "graph"


# =============================================================================
# FeatureExtractor Protocol
# =============================================================================


class FeatureExtractor(Protocol):
    """Protocol for domain-specific feature extractors.

    All feature extractors must implement `forward` and expose `output_dim`
    so the deployment head can be sized correctly.
    """

    @property
    def output_dim(self) -> int:
        """Output feature dimension after extraction."""
        ...

    def forward(self, x: Tensor, **kwargs) -> Tensor:
        """Extract features from raw input."""
        ...


# =============================================================================
# Domain-Specific Feature Extractors
# =============================================================================


class VisionFeatureExtractor(nn.Module):
    """Convolutional feature extractor for vision deployments."""

    def __init__(self, config: ConvDeploymentConfig) -> None:
        super().__init__()
        self.config = config
        # Use type ignore since ConvFeatureExtractor expects a protocol
        self.extractor = ConvFeatureExtractor(config)  # type: ignore[arg-type]

    @property
    def output_dim(self) -> int:
        return self.extractor.output_size

    def forward(self, x: Tensor, **kwargs) -> Tensor:
        return self.extractor(x)


class TimeSeriesFeatureExtractor(nn.Module):
    """Temporal feature extractor for time series deployments."""

    def __init__(self, config: TemporalDeploymentConfig) -> None:
        super().__init__()
        self.config = config
        # Use type ignore since TemporalFeatureExtractor expects a protocol
        self.extractor = TemporalFeatureExtractor(config, tile_model_factory)  # type: ignore[arg-type]

    @property
    def output_dim(self) -> int:
        return self.config.hidden_dim

    def forward(self, x: Tensor, **kwargs) -> Tensor:
        return self.extractor(x)


class GraphFeatureExtractorWrapper(nn.Module):
    """Graph feature extractor for graph deployments."""

    def __init__(self, config: GraphDeploymentConfig) -> None:
        super().__init__()
        self.config = config
        # Use type ignore since GraphFeatureExtractor expects a protocol
        self.extractor = GraphFeatureExtractor(config, tile_model_factory)  # type: ignore[arg-type]

    @property
    def output_dim(self) -> int:
        return self.config.hidden_dim

    def forward(self, x: Tensor, edge_index: Tensor, **kwargs) -> Tensor:
        return self.extractor(x, edge_index)


# =============================================================================
# Feature Extractor Registry
# =============================================================================


_FEATURE_EXTRACTORS: dict[str, Callable[[DeploymentConfig], FeatureExtractor]] = {}


def register_feature_extractor(
    domain: str,
    extractor_factory: Callable[[DeploymentConfig], FeatureExtractor],
) -> None:
    """Register a custom feature extractor for a domain."""
    _FEATURE_EXTRACTORS[DeploymentDomain(domain.lower()).value] = extractor_factory


def get_feature_extractor(domain: str, config: DeploymentConfig) -> FeatureExtractor:
    """Get the feature extractor for a domain."""
    default_extractors = {
        DeploymentDomain.VISION: VisionFeatureExtractor,
        DeploymentDomain.RL: RLFeatureExtractor,
        DeploymentDomain.TIMESERIES: TimeSeriesFeatureExtractor,
        DeploymentDomain.GRAPH: GraphFeatureExtractorWrapper,
    }
    domain_enum = DeploymentDomain(domain.lower())
    extractor_cls = _FEATURE_EXTRACTORS.get(domain_enum.value)
    if extractor_cls is None:
        extractor_cls = default_extractors[domain_enum]
    return extractor_cls(config)


def _input_dim(config: DeploymentConfig) -> int:
    match config:
        case ConvDeploymentConfig():
            return config.input_channels * config.input_size * config.input_size
        case TemporalDeploymentConfig():
            return config.input_dim
        case RLDeploymentConfig():
            return config.obs_dim
        case GraphDeploymentConfig():
            return config.node_features
        case _:
            raise ValueError(f"{type(config).__name__} declares no input dimension")


def _head_output_dim(config: DeploymentConfig) -> int:
    match config:
        case ConvDeploymentConfig() | GraphDeploymentConfig():
            return config.num_classes
        case RLDeploymentConfig():
            return config.action_dim
        case TemporalDeploymentConfig():
            match config.model_type:
                case "forecasting":
                    return config.pred_len * config.output_dim
                case "anomaly_detection":
                    return config.input_dim
                case _:
                    return config.output_dim
        case _:
            raise ValueError(f"{type(config).__name__} declares no output dimension")


# =============================================================================
# Unified Deployment Model
# =============================================================================


class TileDeploymentModel(BioModel):
    """Unified TileNet deployment model with domain-specific feature extractor."""

    domain: str
    config: DeploymentConfig
    feature_extractor: FeatureExtractor
    head: TileAlgorithm
    _step_count: int

    def __init__(
        self,
        domain: str,
        config: DeploymentConfig,
        feature_extractor: FeatureExtractor,
        head: TileAlgorithm,
        **model_kwargs,
    ) -> None:
        super().__init__(
            ModelConfig(  # type: ignore[arg-type]
                name=f"{domain}_tile",
                input_dim=_input_dim(config),
                output_dim=_head_output_dim(config),
                **model_kwargs,
            )
        )

        self.domain = domain
        self.config = config
        self.feature_extractor = feature_extractor
        self.head = head
        self._step_count = 0

    def forward(self, x: Tensor, **kwargs) -> Tensor:
        features = self.feature_extractor.forward(x, **kwargs)
        return self.head(features)

    def train_step(self, x: Tensor, y: Tensor, **kwargs) -> dict[str, float]:
        self._step_count += 1
        features = self.feature_extractor.forward(x, **kwargs)
        return self.head.local_update(features.detach(), y)


# =============================================================================
# Factory Function
# =============================================================================


def create_deployment_model(
    domain: str,
    **config_kwargs,
) -> TileDeploymentModel:
    """Create a deployment model for the specified domain.

    Args:
        domain: One of "vision", "rl", "timeseries", "graph"
        **config_kwargs: Configuration parameters for the domain

    Returns:
        A TileDeploymentModel instance
    """
    domain_enum = DeploymentDomain(domain.lower())

    # Domain-specific config classes
    config_classes = {
        DeploymentDomain.VISION: ConvDeploymentConfig,
        DeploymentDomain.RL: RLDeploymentConfig,
        DeploymentDomain.TIMESERIES: TemporalDeploymentConfig,
        DeploymentDomain.GRAPH: GraphDeploymentConfig,
    }

    config_class = config_classes[domain_enum]
    config = config_class(**config_kwargs)

    feature_extractor = get_feature_extractor(domain, config)
    head = build_tile_head(
        config, feature_extractor.output_dim, _head_output_dim(config)
    )

    return TileDeploymentModel(domain_enum.value, config, feature_extractor, head)


# =============================================================================
# Backward-Compatible Factory Functions
# =============================================================================


def create_vision_model(
    input_channels: int = 3,
    input_size: int = 32,
    num_classes: int = 10,
    conv_channels: list[int] | None = None,
    neurons_per_tile: int = 64,
    algorithm: str = "ep",
    mode: str = "pc",
    **kwargs,
) -> TileDeploymentModel:
    """Create a vision deployment model (backward compatible)."""
    return create_deployment_model(
        "vision",
        input_channels=input_channels,
        input_size=input_size,
        num_classes=num_classes,
        conv_channels=conv_channels or [32, 64, 128],
        neurons_per_tile=neurons_per_tile,
        algorithm=algorithm,
        mode=mode,
        **kwargs,
    )


def create_rl_model(
    obs_dim: int,
    action_dim: int,
    action_type: str = "discrete",
    hidden_dim: int = 128,
    **kwargs,
) -> TileDeploymentModel:
    """Create an RL deployment model (backward compatible)."""
    return create_deployment_model(
        "rl",
        obs_dim=obs_dim,
        action_dim=action_dim,
        action_type=action_type,
        hidden_dim=hidden_dim,
        **kwargs,
    )


def create_timeseries_model(
    input_dim: int,
    seq_len: int,
    model_type: str = "forecasting",
    pred_len: int = 10,
    **kwargs,
) -> TileDeploymentModel:
    """Create a time series deployment model (backward compatible)."""
    return create_deployment_model(
        "timeseries",
        input_dim=input_dim,
        seq_len=seq_len,
        model_type=model_type,
        pred_len=pred_len,
        **kwargs,
    )


def create_graph_model(
    node_features: int,
    num_classes: int,
    hidden_dim: int = 64,
    num_layers: int = 3,
    **kwargs,
) -> TileDeploymentModel:
    """Create a graph deployment model (backward compatible)."""
    return create_deployment_model(
        "graph",
        node_features=node_features,
        num_classes=num_classes,
        hidden_dim=hidden_dim,
        num_layers=num_layers,
        **kwargs,
    )
