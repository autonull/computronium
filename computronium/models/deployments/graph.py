"""
TileNet Graph: Graph Neural Networks with TileNet
==================================================

Extends TileNet for graph-structured data:
- GraphTileNet: Graph neural network with tile-based message passing
- Graph attention mechanisms
- Support for node/graph classification
- Integration with networkx and torch_geometric

The shared graph layers (feature extractor, attention, scatter utilities)
now live in the private ``_feature_extractors`` module and are re-exported;
this module adds the graph-specific model (readout/forward over batches).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

import torch
from torch import nn

from computronium.core.model import BioModel
from computronium.models.deployments import _feature_extractors as _fe
from computronium.models.deployments.base import (
    GraphDeploymentConfig,
    build_tile_head,
)
from computronium.models.deployments.config import ModelConfig

# Re-export shared graph components under their historical names.
GraphAttentionLayer = _fe.GraphAttentionLayer
GraphTileNetLayer = _fe.GraphTileNetLayer
GraphFeatureExtractor = _fe.GraphFeatureExtractor
aggregate_messages = _fe.aggregate_messages
create_graph_from_edges = _fe.create_graph_from_edges
scatter_max = _fe.scatter_max
scatter_mean = _fe.scatter_mean
scatter_sum = _fe.scatter_sum
add_self_loops = _fe.add_self_loops

__all__ = [
    "GraphAttentionLayer",
    "GraphTileNet",
    "GraphTileNetConfig",
    "GraphTileNetLayer",
    "add_self_loops",
    "aggregate_messages",
    "create_graph_from_edges",
    "create_graph_model",
    "create_molecule_model",
    "create_social_graph_model",
    "scatter_max",
    "scatter_mean",
    "scatter_sum",
]
if TYPE_CHECKING:
    from torch import Tensor


# =============================================================================
# Configuration
# =============================================================================


@dataclass(frozen=True, slots=True)
class GraphTileNetConfig(GraphDeploymentConfig):
    """Configuration for Graph TileNet.

    Inherits the shared deployment fields from ``GraphDeploymentConfig`` and
    keeps the same defaults the historical ``GraphTileNetConfig`` exposed.
    """

    # Historical graph defaults differ from the generic base.
    learning_rate: float = 1e-3
    num_layers: int = 3
    neurons_per_tile: int = 32
    tiles_per_layer: int = 4
    attention_heads: int = 4
    mode: Literal["pc", "ep", "backprop"] = "backprop"
    equitile_kwargs: dict = field(default_factory=dict)
    activation: str = "relu"
    dropout: float = 0.0


# =============================================================================
# Graph TileNet
# =============================================================================


class GraphTileNet(BioModel):
    """Graph TileNet for graph-structured data.

    Combines graph attention with TileNet's tile-based
    message passing for node and graph classification.

    Parameters
    ----------
    config : GraphTileNetConfig, optional
        Configuration
    **kwargs
        Additional configuration parameters
    """

    algorithm_name = "GraphTileNet"

    def __init__(
        self,
        config: GraphTileNetConfig | None = None,
        **kwargs,
    ) -> None:
        if config is None:
            config = GraphTileNetConfig(**kwargs)

        super().__init__(
            ModelConfig(  # type: ignore[arg-type]
                name="graph_tile",
                input_dim=config.node_features,
                output_dim=config.num_classes,
            )
        )

        self.config = config

        # Shared graph feature extractor (input proj + stacked graph EquiTile
        # layers + attention), from the unified deployments module.
        self.feature_extractor = GraphFeatureExtractor(config, _fe.tile_model_factory)  # type: ignore[arg-type]

        # Tile-substrate classification head
        self._build_tile_head(config)

        # Readout attention (for attention-based readout)
        if config.readout == "attention":
            self.readout_attention = nn.Linear(config.hidden_dim, 1)

        # State tracking
        self._step_count = 0

    def _build_tile_head(self, config: GraphTileNetConfig) -> None:
        """Build the tile-substrate classification head."""
        feature_dim = config.hidden_dim
        self.head = build_tile_head(config, feature_dim, config.num_classes)

    def forward(
        self,
        node_features: Tensor,
        edge_index: Tensor,
        batch: Tensor | None = None,
        return_node_embeddings: bool = False,
    ) -> Tensor | tuple[Tensor, Tensor] | tuple[Tensor, dict[str, object]]:
        """Forward pass.

        Parameters
        ----------
        node_features : torch.Tensor
            Node features (num_nodes, node_features)
        edge_index : torch.Tensor
            Edge indices (2, num_edges)
        batch : torch.Tensor, optional
            Batch indices for each node
        return_node_embeddings : bool
            If True, return node embeddings as well

        Returns
        -------
        torch.Tensor or tuple
            Graph predictions, or (predictions, node_embeddings)
        """
        x = self.feature_extractor(node_features, edge_index)

        # Graph readout
        if batch is not None:
            if self.config.readout == "attention":
                attention = torch.sigmoid(self.readout_attention(x))
                graph_features = scatter_mean(x * attention, batch, dim=0)
            elif self.config.readout == "mean":
                graph_features = scatter_mean(x, batch, dim=0)
            elif self.config.readout == "sum":
                graph_features = scatter_sum(x, batch, dim=0)
            elif self.config.readout == "max":
                graph_features = scatter_max(x, batch, dim=0)
            else:
                graph_features = x
        else:
            graph_features = x.mean(dim=0, keepdim=True)

        logits = self.head.forward_logits(graph_features, detach_input=False)

        if return_node_embeddings:
            # Handle case where logits is a tuple (logits, aux_dict)
            if isinstance(logits, tuple):
                return logits[0], x
            return logits, x
        return logits

    def train_step(
        self,
        node_features: Tensor,
        edge_index: Tensor,
        labels: Tensor,
        batch: Tensor | None = None,
    ) -> dict[str, float]:
        """Perform one training step."""
        self._step_count += 1

        x = self.feature_extractor(node_features, edge_index)

        # Graph readout
        if batch is not None:
            if self.config.readout == "attention":
                attention = torch.sigmoid(self.readout_attention(x))
                graph_features = scatter_mean(x * attention, batch, dim=0)
            elif self.config.readout == "mean":
                graph_features = scatter_mean(x, batch, dim=0)
            elif self.config.readout == "sum":
                graph_features = scatter_sum(x, batch, dim=0)
            elif self.config.readout == "max":
                graph_features = scatter_max(x, batch, dim=0)
            else:
                graph_features = x
        else:
            graph_features = x.mean(dim=0, keepdim=True)

        return self.head.local_update(graph_features.detach(), labels)

    def predict(
        self,
        node_features: Tensor,
        edge_index: Tensor,
        batch: Tensor | None = None,
    ) -> Tensor:
        """Make predictions."""
        self.eval()
        with torch.no_grad():
            logits = self.forward(node_features, edge_index, batch)
            if isinstance(logits, tuple):
                logits = logits[0]
            return logits.argmax(dim=-1)


# =============================================================================
# Factory Functions
# =============================================================================


def create_graph_model(
    node_features: int,
    num_classes: int,
    hidden_dim: int = 64,
    num_layers: int = 3,
    **kwargs,
) -> GraphTileNet:
    """Create GraphTileNet model."""
    config = GraphTileNetConfig(
        node_features=node_features,
        hidden_dim=hidden_dim,
        num_classes=num_classes,
        num_layers=num_layers,
        **kwargs,
    )
    return GraphTileNet(config)


def create_molecule_model(
    atom_features: int = 9,
    num_classes: int = 2,
    **kwargs,
) -> GraphTileNet:
    """Create GraphTileNet for molecular property prediction."""
    return create_graph_model(
        node_features=atom_features,
        num_classes=num_classes,
        hidden_dim=128,
        num_layers=4,
        attention_heads=4,
        **kwargs,
    )


def create_social_graph_model(
    user_features: int = 16,
    num_classes: int = 2,
    **kwargs,
) -> GraphTileNet:
    """Create GraphTileNet for social network analysis."""
    return create_graph_model(
        node_features=user_features,
        num_classes=num_classes,
        hidden_dim=64,
        num_layers=3,
        aggregation="attention",
        **kwargs,
    )
