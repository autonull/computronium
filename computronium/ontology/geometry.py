"""Layer 2: Geometry — Topology & Routing."""

from __future__ import annotations

import itertools
import math
from abc import abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import (
    TYPE_CHECKING,
    Final,
    Literal,
    Protocol,
    TypeIs,
    cast,
    runtime_checkable,
)

import torch
from torch import Tensor, nn
from torch.utils.checkpoint import checkpoint

from computronium.core.tile.topology import TileGraph
from computronium.ontology._registry import ImplementationRegistry
from computronium.ontology._tile_blocks import (
    TileBlockView,
    assemble_transition_blocks,
    build_block_view,
    tile_hopfield_energy,
    tile_layered_params,
)
from computronium.ontology._utils import PoolContext

if TYPE_CHECKING:
    from computronium.ontology._settle_kernel import LayeredParams
from computronium.ontology._tile_blocks import (
    scatter_block_grads as _scatter_block_grads,
)
from computronium.ontology._tile_blocks import (
    tile_settle_block_acts as settle_block_acts,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from computronium.ontology.depth import DepthMetric
    from computronium.ontology.dynamics._dynamics import ForwardOp
    from computronium.ontology.substrate import Substrate

#: The ×1.0 init gain; ``init_scale`` rescales weights from it.
DEFAULT_INIT_SCALE: Final[float] = 0.1
#: The recurrent matrix carries this sub-scale (EqProp small-recurrent).
RECURRENT_INIT_FACTOR: Final[float] = 0.1
#: The time-major contract's stack: input Linear + readout Linear.
_SEQUENCE_LINEARS = 2

type InitScheme = Literal["default", "mupc", "innocenti"]
type RequiredInput = Literal["image", "token", "sequence"]
type SurrogateMode = Literal["ste", "soft"]


@dataclass(frozen=True, slots=True)
class LayerLayout:
    """Description of one layer's activation layout.

    Attributes:
        name: Layer identifier (e.g., "input", "hidden_0", "output")
        batch_mode: How batch dimension is handled
            - "sample": standard per-sample batch [B, ...]
            - "cell": per-cell batch [B*H*W, ...] (e.g., NCA)
            - "sequence": per-token batch [B*T, ...] (e.g., causal_transformer)
        feature_shape: Shape of features per batch element (excluding batch dim)
        is_readout: Whether this layer is the final readout/logits
    """

    name: str
    batch_mode: Literal["sample", "cell", "sequence"]
    feature_shape: tuple[int, ...]
    is_readout: bool = False


@dataclass(frozen=True, slots=True)
class ActivationLayout:
    """Complete activation layout for a geometry.

    This is the single source of truth for activation shapes consumed by
    plasticity, credit assignment, and readout. It replaces ad-hoc shape
    derivation that caused mismatches (TODO57 D3).

    Attributes:
        layers: Ordered list of layer layouts from input to output
        batch_size: The batch size (B) for sample-mode layers
        spatial_dims: (H, W) for cell-mode geometries, None otherwise
        pool: Node→graph map when the readout pools nodes before the head
            (graph classification); ``None`` for every unpooled layout.
            Carried so plasticity modulation can reduce node-rowed
            activations the same way the forward did (TODO136 F11).
    """

    layers: tuple[LayerLayout, ...]
    batch_size: int
    spatial_dims: tuple[int, int] | None = None
    pool: PoolContext | None = None

    def get_layer(self, name: str) -> LayerLayout | None:
        """Get layer layout by name."""
        for layer in self.layers:
            if layer.name == name:
                return layer
        return None

    def sample_mode_layers(self) -> tuple[LayerLayout, ...]:
        """Layers with standard per-sample batch dimension."""
        return tuple(layer for layer in self.layers if layer.batch_mode == "sample")

    def cell_mode_layers(self) -> tuple[LayerLayout, ...]:
        """Layers with per-cell batch dimension (B*H*W)."""
        return tuple(layer for layer in self.layers if layer.batch_mode == "cell")

    def readout_layer(self) -> LayerLayout | None:
        """The final readout/logits layer."""
        for layer in reversed(self.layers):
            if layer.is_readout:
                return layer
        return None


def _substrate_linear(
    x: Tensor, layer: nn.Linear, substrate: Substrate | None
) -> Tensor:
    """``x @ W.T + b`` through the substrate's forward operator.

    One helper so a cell topology cannot route some of its projections through
    the substrate and leave the rest digital (TODO90 B10). ``substrate=None``
    means the digital default, matching every other geometry.
    """
    if substrate is None:
        from computronium.ontology.substrate import DigitalSubstrate

        substrate = DigitalSubstrate()
    out = substrate.get_forward_operator()(x, layer.weight)
    if layer.bias is not None:
        out = torch.add(out, layer.bias)
    return out


def _linear_stack(
    dims: tuple[int, ...],
    init_scale: float,
    init_scheme: InitScheme = "default",
) -> list[nn.Module]:
    """MLP layers with weights rescaled from PyTorch's fan-in-adaptive init.

    ``init_scale`` multiplies the default init; the config default
    ``DEFAULT_INIT_SCALE`` is the ×1.0 identity, so legacy builds are
    bit-identical.

    ``init_scheme="mupc"`` replaces the fan-in init with μPC depth-scaled
    init (Ernoult et al., arXiv:2505.13124): weights ~ N(0, 1), hidden
    layers scaled 1/√(N·L), output layer scaled 1/N (N = uniform width,
    L = hidden-layer count). ``init_scale`` is not applied in this scheme.

    ``init_scheme="innocenti"`` applies the residual initialization from
    Innocenti et al. (2026, arXiv:2605.31022 §6) for 1000-layer stability:
    residual-block weights ~ N(0, 1/√(N·L)), input/output projections
    scaled by 1/N, where N = uniform hidden width, L = hidden-layer count.
    Requires ``residual=True`` in GeometryConfig.
    """
    layers: list[nn.Module] = []
    width = dims[1] if len(dims) > 1 else (dims[0] if dims else 0)
    num_hidden = len(dims) - 2
    for i in range(len(dims) - 1):
        layer = nn.Linear(dims[i], dims[i + 1])
        match init_scheme:
            case "mupc" if num_hidden > 0:
                nn.init.normal_(layer.weight)
                scale = (
                    1.0 / width
                    if i == len(dims) - 2
                    else (1.0 / (width * num_hidden) ** 0.5)
                )
                layer.weight.data.mul_(scale)
            case "innocenti" if num_hidden > 0:
                nn.init.normal_(layer.weight)
                if i == 0:
                    # Input projection: 1/N
                    layer.weight.data.mul_(1.0 / width)
                elif i == len(dims) - 2:
                    # Output projection: 1/N
                    layer.weight.data.mul_(1.0 / width)
                else:
                    # Residual hidden blocks: 1/√(N·L)
                    layer.weight.data.mul_(1.0 / (width * num_hidden) ** 0.5)
            case _:
                if init_scale != DEFAULT_INIT_SCALE:
                    layer.weight.data.mul_(init_scale / DEFAULT_INIT_SCALE)
        layers.append(layer)
        if i < len(dims) - 2:
            layers.append(nn.ReLU())
    return layers


# ============================================================
# Geometry Configuration
# ============================================================


type PoolingMode = Literal["mean", "sum"]


@dataclass(frozen=True, slots=True)
class GeometryConfig:
    """Configuration for network geometry/topology.

    Attributes:
        input_dim: Input dimension
        output_dim: Output dimension
        hidden_dims: List of hidden layer dimensions
        num_layers: Number of layers (alternative to hidden_dims)
        topology_type: "feedforward", "recurrent", "tile_mesh",
            "neuromorphic", "spatial_lattice", "attention", "conv", "graph",
            "nca", "ntm", "causal_transformer"
        connectivity: Optional adjacency specification
        recurrent_weight: Optional recurrent weight matrix (for recurrent topology)
        init_scale: Multiplicative scale on weight initialization (weights and
            recurrent matrices; recurrent matrices additionally carry a 0.1
            sub-scale for EqProp's small-recurrent convention)
        init_scheme: "default" (fan-in × init_scale), "mupc" (μPC
            depth-scaled init, arXiv:2505.13124 — N(0,1) weights, hidden
            1/√(N·L), output 1/N; supersedes init_scale for the
            feedforward stack only — recurrent weight matrices keep the
            EqProp small-recurrent convention (init_scale × 0.1) under
            both schemes, whose stability depends on the 0.1 sub-scale), or
            "innocenti" (residual init for 1000-layer stability, Innocenti
            et al. 2026 — N(0,1) weights, input/output 1/N, residual hidden
            1/√(N·L); requires residual=True)
        residual: Skip connections between equal-width hidden layers
            (a_ℓ = a_{ℓ−1} + φ(W_ℓ a_{ℓ−1} + b_ℓ)); the paper regime for
            μPC init (Table 1 is specified and tested on residual nets,
            arXiv:2505.13124). Applied only where a Linear is square
            (hidden→hidden); the input and output projections stay
            unscaled single paths
        stream_norm: Rescale every post-activation to length sqrt(width)
            (Hinton's Forward-Forward stream normalization). A credit that
            normalizes the stream it recomputes requires this: without it
            the head is trained on unit-scale features and applied to
            unbounded ones (TODO88 G20)
        sequence: Keep the time axis: a recurrent geometry unrolls
            ``x (time, batch, input)`` to ``logits (time, batch, classes)``
            instead of folding every batch dim into features. Set by the
            credit that reads a time-major state (the temporal family,
            TODO93 §19), never swept: with it off, landed cells stay
            bit-identical
        conv_channels: Output channels per convolution layer (conv topology)
        kernel_size: Convolution kernel edge length (conv topology)
        in_channels: Input channel count (conv topology)
        input_hw: Input spatial extent (height, width) (conv topology)
        pool_hw: Adaptive average-pool grid before the classifier head
            (conv topology)
        pooling: Node→graph reduction a pooled readout applies (graph
            topology): "mean" (per-graph average) or "sum" (per-graph total)
        # Attention topology fields
        num_heads: int = 8
        head_dim: int | None = None
        attention_dropout: float = 0.0
        # Causal-transformer topology
        seq_len: int = 128
        patch_size: int = 0
        patch_embed_dim: int = 0
        image_hw: tuple[int, int] = (28, 28)
        in_channels: int = 1
        # SpatialLattice3D topology fields
        lattice_dims: tuple[int, int, int] = (4, 4, 4)
        connectivity_radius: int = 1
        # Input compatibility
        required_input: RequiredInput = "image"
    """

    input_dim: int
    output_dim: int
    hidden_dims: tuple[int, ...]
    num_layers: int
    topology_type: str
    connectivity: dict[str, object] | None
    recurrent_weight: list[list[float]] | None
    init_scale: float = DEFAULT_INIT_SCALE
    init_scheme: InitScheme = "default"
    residual: bool = False
    stream_norm: bool = False
    sequence: bool = False
    conv_channels: tuple[int, ...] = ()
    kernel_size: int = 3
    in_channels: int = 1
    input_hw: tuple[int, int] = (28, 28)
    pool_hw: tuple[int, int] = (4, 4)
    pooling: PoolingMode = "mean"
    # Attention topology
    num_heads: int = 8
    head_dim: int | None = None
    attention_dropout: float = 0.0
    # Causal-transformer topology
    seq_len: int = 128
    patch_size: int = 0
    patch_embed_dim: int = 0
    image_hw: tuple[int, int] = (28, 28)
    # SpatialLattice3D topology
    lattice_dims: tuple[int, int, int] = (4, 4, 4)
    connectivity_radius: int = 1
    # NCA topology
    grid_hw: tuple[int, int] = (16, 16)
    delta_scale: float = 0.5
    mask_prob: float = 0.5
    label_channels: int = 0
    # NTM topology (content-addressed external memory, TODO.ntm_nca.md
    # §11.10-§11.11): controller hidden width is hidden_dims[0]
    mem_slots: int = 16
    mem_width: int = 8
    beta_init: float = 10.0
    # Tile-mesh topology (single source for geometry_from_config dispatch)
    neurons_per_tile: int = 8
    tiles_per_layer: int = 2
    # Tile topology: width of the learned input projection into the tile graph.
    # 0 tiles the raw input (the unconstrained regime); the derived sizing sets
    # it from the ceiling, so a layered tile cell shrinks its input projection
    # instead of carrying a square 784 -> 784 one.
    input_compression: int = 0
    # Routing topology (hard top-k mixture of experts)
    num_experts: int = 4
    top_k: int = 1
    routing_temperature: float = 1.0
    # Input compatibility
    required_input: RequiredInput = "image"

    @classmethod
    def feedforward(
        cls,
        *,
        input_dim: int,
        output_dim: int,
        hidden_dims: tuple[int, ...],
        init_scale: float = 0.1,
        init_scheme: InitScheme = "default",
        residual: bool = False,
        stream_norm: bool = False,
    ) -> GeometryConfig:
        return cls(
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=hidden_dims,
            num_layers=len(hidden_dims),
            topology_type="feedforward",
            connectivity=None,
            recurrent_weight=None,
            init_scale=init_scale,
            init_scheme=init_scheme,
            residual=residual,
            stream_norm=stream_norm,
        )

    @classmethod
    def routing(
        cls,
        *,
        input_dim: int,
        output_dim: int,
        hidden_dims: tuple[int, ...],
        num_experts: int = 4,
        top_k: int = 1,
        routing_temperature: float = 1.0,
        init_scale: float = 0.1,
        init_scheme: InitScheme = "default",
    ) -> GeometryConfig:
        """Hard top-k mixture of experts over a trunk and a gate."""
        return cls(
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=hidden_dims,
            num_layers=len(hidden_dims),
            topology_type="routing",
            connectivity=None,
            recurrent_weight=None,
            init_scale=init_scale,
            init_scheme=init_scheme,
            num_experts=num_experts,
            top_k=top_k,
            routing_temperature=routing_temperature,
        )

    @classmethod
    def causal_transformer(
        cls,
        *,
        vocab_size: int,
        d_model: int,
        n_layers: int,
        n_heads: int,
        seq_len: int,
        patch_size: int = 0,
        patch_embed_dim: int = 0,
        image_hw: tuple[int, int] | None = None,
        in_channels: int | None = None,
    ) -> GeometryConfig:
        """Create a causal transformer config.

        For standard LM: vocab_size = input_dim = output_dim, patch_size = 0.
        For vision: patch_size > 0, input_dim = in_channels * patch_size^2,
                    output_dim = vocab_size (num classes), seq_len = num_patches.
                    image_hw and in_channels are required when patch_size > 0.
        """
        if patch_size > 0:
            # Vision mode: patch embedding - require spatial params
            if image_hw is None:
                raise ValueError(
                    "causal_transformer vision mode (patch_size > 0) requires image_hw"
                )
            if in_channels is None:
                raise ValueError(
                    "causal_transformer vision mode (patch_size > 0) requires in_channels"
                )
            num_patches = (image_hw[0] // patch_size) * (image_hw[1] // patch_size)
            patch_dim = in_channels * patch_size * patch_size
            embed_dim = patch_embed_dim if patch_embed_dim > 0 else d_model
            return cls(
                input_dim=patch_dim,
                output_dim=vocab_size,
                hidden_dims=(d_model,),
                num_layers=n_layers,
                topology_type="causal_transformer",
                connectivity=None,
                recurrent_weight=None,
                num_heads=n_heads,
                seq_len=num_patches,
                patch_size=patch_size,
                patch_embed_dim=embed_dim,
                image_hw=image_hw,
                in_channels=in_channels,
                required_input="image",
            )
        else:
            # Standard LM mode
            return cls(
                input_dim=vocab_size,
                output_dim=vocab_size,
                hidden_dims=(d_model,),
                num_layers=n_layers,
                topology_type="causal_transformer",
                connectivity=None,
                recurrent_weight=None,
                num_heads=n_heads,
                seq_len=seq_len,
                required_input="token",
            )

    @classmethod
    def recurrent(
        cls,
        *,
        input_dim: int,
        output_dim: int,
        hidden_dims: tuple[int, ...],
        init_scale: float = 0.1,
        init_scheme: InitScheme = "default",
        sequence: bool = False,
    ) -> GeometryConfig:
        return cls(
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=hidden_dims,
            num_layers=len(hidden_dims),
            topology_type="recurrent",
            connectivity=None,
            recurrent_weight=None,
            init_scale=init_scale,
            init_scheme=init_scheme,
            sequence=sequence,
        )

    @classmethod
    def tile_mesh(
        cls,
        *,
        input_dim: int,
        output_dim: int,
        num_layers: int,
        neurons_per_tile: int = 48,
        tiles_per_layer: int = 4,
        init_scale: float = 0.1,
    ) -> GeometryConfig:
        return cls(
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=(),
            num_layers=num_layers,
            topology_type="tile_mesh",
            connectivity=None,
            recurrent_weight=None,
            init_scale=init_scale,
            neurons_per_tile=neurons_per_tile,
            tiles_per_layer=tiles_per_layer,
        )

    @classmethod
    def tile(
        cls,
        *,
        input_dim: int,
        output_dim: int,
        num_layers: int,
        neurons_per_tile: int = 48,
        tiles_per_layer: int = 4,
        input_compression: int = 0,
        init_scale: float = 0.1,
    ) -> GeometryConfig:
        """TileNet with a tile graph the tile count is derived into.

        The ``tile_mesh`` factory is the fixed-mesh variant of the same
        geometry class; this is the row the GEOMETRY registry declared, which
        had a backend alias and no factory.
        """
        return cls(
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=(),
            num_layers=num_layers,
            topology_type="tile",
            connectivity=None,
            recurrent_weight=None,
            init_scale=init_scale,
            neurons_per_tile=neurons_per_tile,
            tiles_per_layer=tiles_per_layer,
            input_compression=input_compression,
        )

    @classmethod
    def conv(
        cls,
        *,
        input_dim: int,
        output_dim: int,
        conv_channels: tuple[int, ...],
        kernel_size: int = 3,
        in_channels: int,
        input_hw: tuple[int, int],
        pool_hw: tuple[int, int],
        init_scale: float = 0.1,
    ) -> GeometryConfig:
        return cls(
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=(),
            num_layers=len(conv_channels) + 1,
            topology_type="conv",
            connectivity=None,
            recurrent_weight=None,
            init_scale=init_scale,
            conv_channels=conv_channels,
            kernel_size=kernel_size,
            in_channels=in_channels,
            input_hw=input_hw,
            pool_hw=pool_hw,
        )

    @classmethod
    def graph(
        cls,
        *,
        input_dim: int,
        output_dim: int,
        edge_index: list[list[int]],
        hidden_dims: tuple[int, ...] = (64, 64),
        init_scale: float = 0.1,
        init_scheme: InitScheme = "default",
        pooling: PoolingMode = "mean",
    ) -> GeometryConfig:
        """Create a graph topology config.

        Args:
            input_dim: Node feature dimension
            output_dim: Output dimension (num classes for node classification)
            edge_index: Graph connectivity as [2, num_edges] list of lists
            hidden_dims: Hidden dimensions for each GNN layer
            init_scale: Weight initialization scale
            init_scheme: Weight initialization scheme ("default" or "mupc")
            pooling: Readout reduction over nodes ("mean" or "sum")
        """
        return cls(
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=hidden_dims,
            num_layers=len(hidden_dims) + 1,
            topology_type="graph",
            connectivity={"edge_index": edge_index},
            recurrent_weight=None,
            init_scale=init_scale,
            init_scheme=init_scheme,
            pooling=pooling,
        )

    @classmethod
    def attention(
        cls,
        *,
        input_dim: int,
        output_dim: int,
        hidden_dim: int,
        num_layers: int = 2,
        num_heads: int = 8,
        head_dim: int | None = None,
        attention_dropout: float = 0.0,
        init_scale: float = 0.1,
    ) -> GeometryConfig:
        """Create an attention topology config.

        Args:
            input_dim: Input dimension
            output_dim: Output dimension
            hidden_dim: Model dimension (d_model)
            num_layers: Number of attention blocks
            num_heads: Number of attention heads
            head_dim: Dimension per head (defaults to hidden_dim // num_heads)
            attention_dropout: Dropout rate for attention weights
            init_scale: Weight initialization scale
        """
        if head_dim is None:
            head_dim = hidden_dim // num_heads
        return cls(
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=(hidden_dim,) * num_layers,
            num_layers=num_layers,
            topology_type="attention",
            connectivity=None,
            recurrent_weight=None,
            init_scale=init_scale,
            num_heads=num_heads,
            head_dim=head_dim,
            attention_dropout=attention_dropout,
        )

    @classmethod
    def spatial_lattice(
        cls,
        *,
        input_dim: int,
        output_dim: int,
        lattice_dims: tuple[int, int, int],
        hidden_dims: tuple[int, ...] = (32, 32),
        connectivity_radius: int = 1,
        init_scale: float = 0.1,
    ) -> GeometryConfig:
        """Create a 3D spatial lattice topology config.

        Args:
            input_dim: Total input dimension
            output_dim: Output dimension
            lattice_dims: 3D lattice dimensions (depth, height, width)
            hidden_dims: Hidden dimensions for each layer (per site)
            connectivity_radius: Neighborhood radius for local connections
            init_scale: Weight initialization scale
        """
        return cls(
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=hidden_dims,
            num_layers=len(hidden_dims) + 1,
            topology_type="spatial_lattice",
            connectivity={"lattice_dims": lattice_dims, "radius": connectivity_radius},
            recurrent_weight=None,
            init_scale=init_scale,
            lattice_dims=lattice_dims,
            connectivity_radius=connectivity_radius,
        )

    @classmethod
    def nca(
        cls,
        *,
        channels: int,
        hidden: int = 32,
        grid_hw: tuple[int, int],
        delta_scale: float = 0.5,
        mask_prob: float = 0.5,
        label_channels: int = 0,
        init_scale: float = 0.1,
        output_dim: int | None = None,
    ) -> GeometryConfig:
        """Create a neural cellular automaton topology config.

        Args:
            channels: State channels per cell (also the cell output dim)
            hidden: Shared cell MLP hidden width
            grid_hw: Grid extent (height, width) — required, derived from task input_shape
            delta_scale: tanh bound on the per-step state delta
            mask_prob: Probability that a cell updates on a given step
                (functional damping; deterministic masks diverge, §11.4)
            label_channels: Optional per-cell label grid channels appended
                to the perception vector (0 = label-free regime, W8.3)
            init_scale: Weight initialization scale
            output_dim: Output dimension for classification readout.
                If None, defaults to channels (state grid size).
        """
        return cls(
            input_dim=channels,
            output_dim=output_dim if output_dim is not None else channels,
            hidden_dims=(hidden,),
            num_layers=1,
            topology_type="nca",
            connectivity=None,
            recurrent_weight=None,
            init_scale=init_scale,
            grid_hw=grid_hw,
            delta_scale=delta_scale,
            mask_prob=mask_prob,
            label_channels=label_channels,
        )

    @classmethod
    def ntm(
        cls,
        *,
        input_dim: int,
        output_dim: int,
        hidden: int = 32,
        mem_slots: int = 16,
        mem_width: int = 8,
        beta_init: float = 10.0,
    ) -> GeometryConfig:
        """Create a neural Turing machine topology config (G axis).

        The W8.5 reference recipe (TODO.ntm_nca.md §11.10-§11.11): an LSTM
        controller reads [input; read-vector] each step and drives read/
        write heads over an external memory matrix. Memory initializes to
        STATIC per-slot identity embeddings (NOT ~0: pure content
        addressing cannot target an empty slot — every ~0 slot has cos ~ 0
        with any key, so position is unobservable and writes collapse to
        one slot); content is NON-NEGATIVE (a signed content is
        unretrievable by beta*cosine softmax — cos = -1 sorts LAST).
        Prefer ``mem_slots <= mem_width``: exact one-hot slot identities
        (the validated 16-slot regime is mem_width 16; with fewer width
        channels than slots the identities degrade to distinct-but-not-
        orthogonal fixed vectors).

        Args:
            input_dim: Per-step controller input width
            output_dim: Number of output logits per step
            hidden: Controller LSTM hidden width
            mem_slots: Number of memory slots
            mem_width: Width of each memory slot
            beta_init: Initial inverse-sharpness of the cosine addressing
        """
        return cls(
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=(hidden,),
            num_layers=1,
            topology_type="ntm",
            connectivity=None,
            recurrent_weight=None,
            mem_slots=mem_slots,
            mem_width=mem_width,
            beta_init=beta_init,
        )

    @classmethod
    def hyperparameters(cls, _primitive_name: str = "") -> dict[str, object]:
        """Hyperparameter ranges owned by the geometry axis.

        These are the knobs the geometry config reads. The sweep unions the
        hyperparameters() of all primitives named by a coordinate.

        Args:
            primitive_name: The specific geometry primitive name for availability predicates.
        """
        from computronium.experiment.legality.dsl import expr_from_string

        return {
            # Structural: the task decides both. A run that swept them would be
            # searching for the shape of its data (TODO46 §3.0).
            "input_dim": {
                "domain": (1, 8192, "int"),
                "kind": "structural",
                "default": 1,
            },
            "output_dim": {
                "domain": (1, 8192, "int"),
                "kind": "structural",
                "default": 1,
            },
            "hidden_dim": {
                "domain": (8, 4096, "log_int"),
                "prior": "hidden_width",
                # Conv sizes its channel ladder; a hidden width there would be
                # a sampled value the builder never reads.
                "availability": expr_from_string('geometry != "conv"'),
            },
            "num_layers": {"domain": (1, 12, "int"), "prior": "hidden_depth"},
            "init_scale": {
                "domain": (1e-3, 10.0, "log"),
                # The axis's ladder: the weight scale every geometry accepts,
                # from the shape's own initialisation rather than its depth.
                "primary": True,
            },
            "init_scheme": {"domain": ["default", "mupc", "innocenti"]},
            "residual": {"domain": [True, False]},
            "num_experts": {
                "domain": (2, 32, "int"),
                "availability": expr_from_string('geometry == "routing"'),
            },
            "top_k": {
                "domain": (1, 8, "int"),
                "availability": expr_from_string('geometry == "routing"'),
            },
            "routing_temperature": {
                "domain": (1e-2, 10.0, "log"),
                "availability": expr_from_string('geometry == "routing"'),
            },
            "neurons_per_tile": {
                "domain": (2, 64, "int"),
                "availability": expr_from_string('geometry in ["tile", "tile_mesh"]'),
            },
            "tiles_per_layer": {
                "domain": (1, 8, "int"),
                "availability": expr_from_string('geometry in ["tile", "tile_mesh"]'),
            },
            "conv_channels": {
                "domain": (4, 256, "int"),
                "availability": expr_from_string('geometry == "conv"'),
            },
            "kernel_size": {
                "domain": (1, 7, "int"),
                "availability": expr_from_string('geometry == "conv"'),
            },
            "num_heads": {
                "domain": (1, 32, "int"),
                "availability": expr_from_string(
                    'geometry in ["attention", "causal_transformer"]'
                ),
            },
            "seq_len": {
                "domain": (16, 4096, "int"),
                "availability": expr_from_string('geometry == "causal_transformer"'),
            },
            "lattice_dims": {
                "domain": (2, 32, "int"),
                "availability": expr_from_string('geometry == "spatial_lattice"'),
            },
            "mem_slots": {
                "domain": (4, 128, "int"),
                "availability": expr_from_string('geometry == "ntm"'),
            },
            "mem_width": {
                "domain": (4, 128, "int"),
                "availability": expr_from_string('geometry == "ntm"'),
            },
            "grid_hw": {
                "domain": (4, 64, "int"),
                "availability": expr_from_string('geometry == "nca"'),
            },
            "pooling": {
                "domain": ["mean", "sum"],
                "availability": expr_from_string('geometry == "graph"'),
            },
        }


def geometry_init_gains(config: GeometryConfig) -> tuple[float, float]:
    """Depth-scaled stack gain and recurrent spectral gain of ``init_scale``.

    The default stack rescales every hidden layer's fan-in init by
    ``init_scale / DEFAULT_INIT_SCALE``; a depth-scaled scheme supersedes
    that scale. The recurrent matrix is ``N(0, 1) * init_scale * 0.1``,
    whose spectral norm scales with ``sqrt(width)``.
    """
    depth = max(1, len(config.hidden_dims))
    ratio = config.init_scale / DEFAULT_INIT_SCALE
    stack_gain = ratio**depth if config.init_scheme == "default" else 1.0
    width = max(config.hidden_dims) if config.hidden_dims else config.input_dim
    recurrent_gain = (
        math.sqrt(max(width, 1)) * config.init_scale * RECURRENT_INIT_FACTOR
    )
    return stack_gain, recurrent_gain


# ============================================================
# Geometry Protocol
# ============================================================


def _set_param_name(tensor: Tensor, name: str) -> None:
    """Tag a parameter tensor with its substrate keying name."""
    setattr(tensor, "_param_name", name)


def layer_stack(geometry: Geometry) -> nn.ModuleList | None:
    """Return the geometry's ordered module stack if it is layer-based."""
    layers = getattr(geometry, "_layers", None)
    return layers if isinstance(layers, nn.ModuleList) else None


@runtime_checkable
class Geometry(Protocol):
    """Spatial arrangement and message-passing topology.

    Defines the graph structure: nodes (computational units), edges (connections),
    and the routing protocol for forward/backward passes. The Geometry owns
    the parameters (weights) and exposes them to the substrate's operators.

    Key responsibility: route activations through the topology using the
    substrate's forward operator.
    """

    config: GeometryConfig

    @property
    @abstractmethod
    def params(self) -> dict[str, Tensor]:
        """Return all learnable parameters as a name -> tensor mapping."""
        ...

    @abstractmethod
    def forward(self, x: Tensor, substrate: Substrate) -> Tensor:
        """Route input through the topology using substrate's forward operator.

        Args:
            x: Input tensor
            substrate: The substrate providing the forward operator

        Returns:
            Output tensor after routing through the geometry
        """
        ...

    @abstractmethod
    def route(self, activations: Tensor) -> Tensor:
        """Route activations through the topology (single step).

        Used by StateDynamics for iterative settling.
        """
        ...

    @abstractmethod
    def update_params(self, new_params: dict[str, Tensor]) -> None:
        """Update geometry parameters in-place from ParameterUpdate output."""
        ...

    @abstractmethod
    def transition_modules(self) -> list[nn.Module]:
        """Return modules in forward order for TransitionGraph protocol."""
        ...

    @abstractmethod
    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for this geometry.

        This is the single source of truth for activation shapes consumed by
        plasticity, credit assignment, and readout (TODO57 D3).

        Args:
            batch_size: The batch size (B) for sample-mode layers

        Returns:
            ActivationLayout describing per-layer shapes and batch handling
        """
        ...

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate, *args, **kwargs
    ) -> list[Tensor]:
        """Return intermediate activations for each layer (optional).

        Default implementation returns only the final output.
        Override for geometries that support layer-wise inspection
        (e.g., FeedforwardGeometry for predictive coding).

        Args:
            x: Input tensor
            substrate: The substrate providing the forward operator
            *args: Additional positional arguments (e.g., edge_index for graphs)
            **kwargs: Additional keyword arguments (e.g., batch for graphs)

        Returns:
            List of activations [input, layer1_out, layer2_out, ..., output]
        """

        out = self.forward(x, substrate, *args, **kwargs)
        return [x, out]


class TileBlockGeometry(Geometry, Protocol):
    """A geometry whose transitions are assembled as per-edge blocks (R11.1.4).

    The block layout is ``[x, z_0..z_{L-1}, output]``: a settle produces
    ``block_act_count`` activations and the feedback walk crosses whole
    transition blocks rather than one matrix per layer. Only ``TileGeometry``
    carries this view; every other backend stays a plain ``Geometry``.
    """

    @property
    def block_act_count(self) -> int:
        """Length of the settled block-act layout."""
        ...

    def assemble_blocks(self, named: dict[str, Tensor]) -> tuple[Tensor, ...]:
        """Per-transition block matrices from a name->tensor mapping."""
        ...

    def scatter_block_grads(self, block_grads: list[Tensor]) -> list[Tensor]:
        """Scatter per-transition block pseudo-gradients to per-edge parameters."""
        ...


def is_tile_block_geometry(geometry: object) -> TypeIs[TileBlockGeometry]:
    """Narrow a geometry to its block view, the one tile-block contract check."""
    return (
        isinstance(getattr(geometry, "block_act_count", None), int)
        and callable(getattr(geometry, "assemble_blocks", None))
        and callable(getattr(geometry, "scatter_block_grads", None))
    )


class SequenceOutputGeometry(Geometry, Protocol):
    """A geometry whose output keeps the time axis (declared, not inferred).

    The forward reads ``x (time, batch, input)`` and returns
    ``logits (time, batch, classes)``; the harness must not flatten the
    input and the loss must fold the time axis (TODO93 §19).
    """

    sequence_output: bool


def is_sequence_geometry(geometry: object) -> TypeIs[SequenceOutputGeometry]:
    """Whether the geometry declares a time-major output contract."""
    return getattr(geometry, "sequence_output", False) is True


# ============================================================
# Backend registry (derived — TODO34 §5.4)
# ============================================================

_GEOMETRY_REGISTRY = ImplementationRegistry[Geometry]("geometry")
_GEOMETRY_REGISTRY.add_discovery_package("computronium.ontology.geometry")


def geometry_backend[G: Geometry](
    *topology_types: str,
    ctor: Callable[[GeometryConfig], Geometry] | None = None,
) -> Callable[[type[G]], type[G]]:
    """Register a Geometry implementation under its ``topology_type`` aliases.

    The dispatch table is *derived* from the class declarations. It used to
    be two hand-kept dicts (``_GEOMETRY_DISPATCH`` plus a
    "factories-first" overlay consulted in that order) that had to be
    updated in step with the classes, the ``GeometryConfig`` factory
    classmethods and four export surfaces — seven touches per new topology,
    and a wiring lock that existed only to police them.

    A topology is now: this decorator on the class, one ``GeometryConfig``
    factory, and the exports. ``ctor`` is for the two implementations whose
    ``__init__`` takes more than the config; the builder is declared next to
    the class it builds, not in a table at the bottom of the module.

    Args:
        topology_types: the aliases this class answers to.
        ctor: construction from a config, when ``cls(config)`` is not it.
    """
    return _GEOMETRY_REGISTRY.register(*topology_types, build=ctor)  # type: ignore[arg-type]


# ============================================================
# Default/Reference Geometry Implementations
# ============================================================


@geometry_backend("feedforward")
class FeedforwardGeometry(nn.Module):
    """Standard feedforward DAG topology (MLP, CNN)."""

    _layers: nn.ModuleList

    def __init__(
        self,
        config: GeometryConfig,
        layers: nn.ModuleList | list[nn.Module] | None = None,
    ):
        super().__init__()
        self.config = config
        self.residual = config.residual
        self.stream_norm = config.stream_norm
        self._layers = nn.ModuleList(layers) if layers else nn.ModuleList()
        # 0 = plain (every layer activation retained). >1 keeps only segment
        # boundaries across the backward pass; see
        # ``core.gradient_checkpointing`` (TODO93 T4b).
        self._checkpoint_segments = 0
        if not self._layers:
            self._build_layers()

    def set_gradient_checkpointing(self, segments: int) -> None:
        """Retain only ``segments`` boundary activations (√L on the claim ladder)."""
        self._checkpoint_segments = max(1, segments)

    def _active_segments(self) -> int:
        """Segments in force: checkpointing is a training-mode autograd instrument."""
        if self._checkpoint_segments > 1 and self.training and torch.is_grad_enabled():
            return self._checkpoint_segments
        return 1

    def _layer_chunks(self, segments: int) -> list[tuple[nn.Module, ...]]:
        """Split the stack at Linear starts, as evenly as ``segments`` allows.

        A chunk must start at a Linear: a residual skip reads the Linear's
        input, so a split between a Linear and its activation would resume a
        segment with the wrong skip tensor.
        """
        layers = list(self._layers)
        starts = [i for i, m in enumerate(layers) if isinstance(m, nn.Linear)]
        if not starts:
            return [tuple(layers)]
        count = min(segments, len(starts))
        if count <= 1:
            return [tuple(layers)]
        boundaries = [starts[(i * len(starts)) // count] for i in range(count)]
        boundaries.append(len(layers))
        return [
            tuple(layers[start:stop])
            for start, stop in itertools.pairwise(boundaries)
            if start < stop
        ]

    def _normalize_stream(self, h: Tensor) -> Tensor:
        """Length sqrt(width) per row — the credit's own stream contract."""
        return h / (h.norm(dim=-1, keepdim=True) + 1e-12) * h.shape[-1] ** 0.5

    def _build_layers(self) -> None:
        dims = (
            self.config.input_dim,
            *self.config.hidden_dims,
            self.config.output_dim,
        )
        self._layers = nn.ModuleList(
            _linear_stack(dims, self.config.init_scale, self.config.init_scheme)
        )
        self._set_param_names()

    def _set_param_names(self) -> None:
        """Set _param_name attribute on weight tensors for substrate keying."""
        for i, layer in enumerate(self._layers):
            if isinstance(layer, nn.Linear):
                _set_param_name(layer.weight, f"layer_{i}_weight")
                if layer.bias is not None:
                    _set_param_name(layer.bias, f"layer_{i}_bias")

    @property
    def params(self) -> dict[str, Tensor]:
        return dict(self._layers.named_parameters())  # type: ignore[return-value]

    def _apply_stack(
        self,
        x: Tensor,
        substrate: Substrate | None,
        intermediates: list[Tensor] | None = None,
    ) -> Tensor:
        """Route through the layer stack with optional residual skips.

        Skip arithmetic (when ``self.residual``): a hidden Linear whose
        in/out features match adds its input activity to the activated
        branch output — ``a_ℓ = a_{ℓ−1} + φ(W_ℓ a_{ℓ−1} + b_ℓ)``. The
        input projection and the output readout are never skipped.

        Under gradient checkpointing the segments replace the per-layer graph:
        each segment is recomputed in backward, and only its output tensor is
        retained (plus the input). That is what makes the retained activation
        set O(√L·B·W) instead of O(L·B·W) (TODO93 §4.1).
        """
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        op = substrate.get_forward_operator()
        h = x.flatten(1) if x.dim() > 2 else x
        if intermediates is not None:
            intermediates.append(h)
        segments = self._active_segments()
        if segments > 1:
            for chunk in self._layer_chunks(segments):
                h = checkpoint(
                    self._apply_layers,
                    h,
                    chunk,
                    op,
                    use_reentrant=False,
                    preserve_rng_state=True,
                )
                if intermediates is not None:
                    intermediates.append(h)
            return h
        return self._apply_layers(h, self._layers, op, intermediates)

    def branch_step_layer(
        self,
        h: Tensor,
        layer: nn.Module,
        h_in: Tensor,
        op: Callable[[Tensor, Tensor], Tensor],
    ) -> tuple[Tensor, Tensor]:
        """One layer's own output, before any residual skip or rescale.

        ``h_in`` is the last Linear's *input*: the activation after a Linear
        adds that tensor, not its own input. A caller that reads a block's
        local activity (the hybrid trunk's contrast) wants this tensor, not
        the skip sum: the skip is a path identity, not the layer's error.
        Returns ``(branch output, h_in)``.
        """
        if isinstance(layer, nn.Linear):
            h_in = h
            branch = op(h, layer.weight)
            if layer.bias is not None:
                # Out-of-place add: in-place adds on grad-tracking tensors
                # pin the whole downstream settle graph (CUDA leak)
                branch = torch.add(branch, layer.bias)
            return branch, h_in
        return layer(h), h_in

    def skip(self, branch: Tensor, h_in: Tensor) -> Tensor:
        """The residual skip and the stream rescale over one branch output."""
        h = branch
        if self.residual and h.shape == h_in.shape:
            # Out-of-place add: in-place adds on grad-tracking
            # tensors pin the whole downstream settle graph
            h = h + h_in  # ruff: ignore[non-augmented-assignment]
        if self.stream_norm:
            h = self._normalize_stream(h)
        return h

    def step_layer(
        self,
        h: Tensor,
        layer: nn.Module,
        h_in: Tensor,
        op: Callable[[Tensor, Tensor], Tensor],
    ) -> tuple[Tensor, Tensor]:
        """Advance one layer, threading the input the residual skip reads.

        ``h_in`` is the last Linear's *input*: the activation after a Linear
        adds that tensor, not its own input. A caller that advances the stack
        one layer at a time (the hybrid trunk) must carry it across the pair,
        or a residual geometry adds the wrong tensor. Returns
        ``(output, h_in)``.
        """
        branch, h_in = self.branch_step_layer(h, layer, h_in, op)
        # Residual skip only at activation layers (non-Linear), matching route()
        if not isinstance(layer, nn.Linear):
            return self.skip(branch, h_in), h_in
        return branch, h_in

    def _apply_layers(
        self,
        h: Tensor,
        layers: nn.ModuleList | tuple[nn.Module, ...],
        op: Callable[[Tensor, Tensor], Tensor],
        intermediates: list[Tensor] | None = None,
    ) -> Tensor:
        """Run ``layers`` on ``h``; this is the unit a checkpoint recomputes."""
        h_in = h
        for layer in layers:
            h, h_in = self.step_layer(h, layer, h_in, op)
            if not isinstance(layer, nn.Linear) and intermediates is not None:
                # Add after activation function and skip (post-skip
                # activities align with settle-kernel acts)
                intermediates.append(h)
        return h

    def forward(self, x: Tensor, substrate: Substrate | None = None) -> Tensor:
        return self._apply_stack(x, substrate)

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        """Forward pass returning intermediate activations for each layer.

        Returns:
            List of activations [input, layer1_out, layer2_out, ..., output]
            where layer outputs are after activation functions and any
            residual skip. Under gradient checkpointing the list holds the
            segment boundaries instead (still starting at the input and ending
            at the output): the per-layer set is what checkpointing frees.
        """
        acts: list[Tensor] = []
        h = self._apply_stack(x, substrate, acts)
        if self._active_segments() > 1:
            # Segment boundaries already end at the final output, so the
            # trailing-Linear append below would duplicate it.
            return acts
        # Add final output if last layer was Linear (no trailing activation)
        if self._layers and isinstance(self._layers[-1], nn.Linear):
            acts.append(h)
        return acts

    def route(self, activations: Tensor) -> Tensor:
        """Single-step routing through the geometry (for settling dynamics)."""
        h = activations
        h_in = h
        for layer in self._layers:
            if isinstance(layer, nn.Linear):
                h_in = h
                h = h @ layer.weight.T  # ruff: ignore[non-augmented-assignment]
                if layer.bias is not None:
                    # Out-of-place adds on autograd break
                    h = h + layer.bias  # ruff: ignore[non-augmented-assignment]
            else:
                h = layer(h)
                if self.residual and h.shape == h_in.shape:
                    h = h + h_in  # ruff: ignore[non-augmented-assignment]
                if self.stream_norm:
                    h = self._normalize_stream(h)
        return h

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        for name, param in new_params.items():
            parts = name.split(".")
            if len(parts) >= 2 and parts[0].isdigit():
                layer_idx = int(parts[0])
                param_name = ".".join(parts[1:])
                if layer_idx < len(self._layers) and hasattr(
                    self._layers[layer_idx], param_name
                ):
                    getattr(self._layers[layer_idx], param_name).data.copy_(param)
            else:
                for layer in self._layers:
                    if hasattr(layer, name):
                        getattr(layer, name).data.copy_(param)

    def transition_modules(self) -> list[nn.Module]:
        return [m for m in self._layers if isinstance(m, nn.Linear)]

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for feedforward geometry.

        All layers use standard per-sample batch dimension [B, features].
        """
        layers: list[LayerLayout] = []
        # Input layer
        layers.append(
            LayerLayout(
                name="input",
                batch_mode="sample",
                feature_shape=(self.config.input_dim,),
            )
        )
        # Hidden layers
        for i, hidden_dim in enumerate(self.config.hidden_dims):
            layers.append(
                LayerLayout(
                    name=f"hidden_{i}",
                    batch_mode="sample",
                    feature_shape=(hidden_dim,),
                )
            )
        # Output/readout layer
        layers.append(
            LayerLayout(
                name="output",
                batch_mode="sample",
                feature_shape=(self.config.output_dim,),
                is_readout=True,
            )
        )
        return ActivationLayout(layers=tuple(layers), batch_size=batch_size)


def routing_weights(
    logits: Tensor,
    *,
    top_k: int,
    temperature: float,
    surrogate: SurrogateMode | None = None,
) -> Tensor:
    """Selection weights for a hard top-k gate, with an optional relaxation.

    ``None`` and ``"ste"`` are the hard forward (one-hot over the top-k logits,
    renormalized by k) with a straight-through gradient through the soft
    relaxation: the gate's selection has no derivative of its own, and an exact
    credit that differentiates the hard value would otherwise reach no gate
    weight at all. ``"soft"`` is the temperature-smoothed reference (no hard
    selection).
    """
    scaled = logits / temperature
    soft = torch.softmax(scaled, dim=-1)
    k = min(max(top_k, 1), logits.shape[-1])
    top = scaled.topk(k, dim=-1).indices
    hard = torch.zeros_like(soft).scatter_(-1, top, 1.0)
    hard = torch.div(hard, hard.sum(dim=-1, keepdim=True))
    match surrogate:
        case "soft":
            return soft
        case _:
            # Grouped so the forward's value is exactly ``hard``: the residual
            # is a gradient path, not a rounding error on the selection.
            return hard + (soft - soft.detach())


@geometry_backend("routing")
class RoutingGeometry(nn.Module):
    """Hard top-k mixture-of-experts topology.

    A trunk maps the input to expert width; a gate scores ``num_experts``
    experts; only the top-k receive each sample (hard, renormalized); a readout
    maps the mixture to the output. The gate's selection is the one operation
    with no useful derivative, so the geometry also owns the relaxation
    (``routing_temperature``) its surrogate credit differentiates.
    """

    def __init__(self, config: GeometryConfig):
        super().__init__()
        self.config = config
        widths = set(config.hidden_dims)
        if len(widths) != 1:
            raise ValueError(
                f"RoutingGeometry needs one expert width, got hidden_dims="
                f"{config.hidden_dims}"
            )
        if config.num_experts < 2:
            raise ValueError(
                f"RoutingGeometry needs at least two experts, got {config.num_experts}"
            )
        if not 1 <= config.top_k <= config.num_experts:
            raise ValueError(
                f"RoutingGeometry top_k={config.top_k} is outside "
                f"[1, {config.num_experts}]"
            )
        hidden = config.hidden_dims[0]
        self._trunk = nn.Sequential(
            *_linear_stack(
                (config.input_dim, hidden), config.init_scale, config.init_scheme
            )
        )
        self._gate = nn.Linear(hidden, config.num_experts)
        self._experts = nn.ModuleList([
            nn.Sequential(
                *_linear_stack((hidden, hidden), config.init_scale, config.init_scheme)
            )
            for _ in range(config.num_experts)
        ])
        self._readout = nn.Sequential(
            *_linear_stack(
                (hidden, config.output_dim), config.init_scale, config.init_scheme
            )
        )

    @property
    def params(self) -> dict[str, Tensor]:
        return dict(self.named_parameters())  # type: ignore[return-value]

    def selection_weights(
        self,
        logits: Tensor,
        *,
        surrogate: SurrogateMode | None = None,
    ) -> Tensor:
        """The gate's selection weights at this geometry's declared box."""
        return routing_weights(
            logits,
            top_k=self.config.top_k,
            temperature=self.config.routing_temperature,
            surrogate=surrogate,
        )

    def _mix(
        self,
        h: Tensor,
        *,
        surrogate: SurrogateMode | None,
    ) -> Tensor:
        """Mixed expert output for one batch."""
        logits = self._gate(h)
        weights = self.selection_weights(logits, surrogate=surrogate)
        expert_out = torch.stack([expert(h) for expert in self._experts], dim=1)
        return (weights.unsqueeze(-1) * expert_out).sum(dim=1)

    def forward(
        self,
        x: Tensor,
        substrate: Substrate | None = None,
        *,
        surrogate: SurrogateMode | None = None,
    ) -> Tensor:
        """Hard top-k forward; ``surrogate`` relaxes only the credit's pass."""
        h = x.flatten(1) if x.dim() > 2 else x
        h = self._trunk(h)
        return self._readout(self._mix(h, surrogate=surrogate))

    def router_parameters(self) -> list[Tensor]:
        """The gate's parameters — the surface a routing probe perturbs."""
        return [self._gate.weight, self._gate.bias]

    def route(self, activations: Tensor) -> Tensor:
        """Single-step routing through the trunk, gate, mixture, and readout."""
        return self.forward(activations)

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        own = dict(self.named_parameters())
        for name, param in new_params.items():
            if name in own:
                own[name].data.copy_(param)

    def transition_modules(self) -> list[nn.Module]:
        return [
            self._trunk,
            self._gate,
            *self._experts,
            self._readout,
        ]

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Sample-mode trunk, expert width, and readout layouts."""
        hidden = self.config.hidden_dims[0]
        return ActivationLayout(
            layers=(
                LayerLayout(
                    name="input",
                    batch_mode="sample",
                    feature_shape=(self.config.input_dim,),
                ),
                LayerLayout(
                    name="hidden",
                    batch_mode="sample",
                    feature_shape=(hidden,),
                ),
                LayerLayout(
                    name="output",
                    batch_mode="sample",
                    feature_shape=(self.config.output_dim,),
                    is_readout=True,
                ),
            ),
            batch_size=batch_size,
        )

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        """Trunk activations, the mixture, and the readout."""
        h = x.flatten(1) if x.dim() > 2 else x
        h = self._trunk(h)
        mixed = self._mix(h, surrogate=None)
        return [h, mixed, self._readout(mixed)]


def _sinusoidal_pe(seq_len: int, d_model: int) -> Tensor:
    pe = torch.zeros(seq_len, d_model)
    pos = torch.arange(seq_len, dtype=torch.float).unsqueeze(1)
    div = torch.exp(
        torch.arange(0, d_model, 2, dtype=torch.float) * (-math.log(10000.0) / d_model)
    )
    pe[:, 0::2] = torch.sin(pos * div)
    pe[:, 1::2] = torch.cos(pos * div[: d_model // 2])
    return pe


class _TransformerBlock(nn.Module):
    """Pre-LN causal block: fused-QKV attention + 4x FFN, bias-free."""

    def __init__(self, d: int):
        super().__init__()
        self.ln1 = nn.LayerNorm(d)
        self.in_proj = nn.Linear(d, 3 * d, bias=False)
        self.out_proj = nn.Linear(d, d, bias=False)
        self.ln2 = nn.LayerNorm(d)
        self.ffn1 = nn.Linear(d, 4 * d, bias=False)
        self.ffn2 = nn.Linear(4 * d, d, bias=False)


@geometry_backend("causal_transformer")
class TransformerGeometry(nn.Module):
    """Causal transformer language-model topology (G-axis).

    Contract: input token ids ``[B, T]`` (int64), output logits
    ``[B*T, V]`` — the sequence dim folds into the batch so every
    intermediate activity is a 2-D ``(B*T, dim)`` matrix.

    For vision tasks (patch_size > 0): input images ``[B, C, H, W]`` are
    patchified to ``[B, N_patches, patch_dim]``, projected to ``[B, N_patches, d_model]``,
    then processed by the transformer. Output logits ``[B, V]`` (class logits).

    The transition chain is aligned for the local-credit family:
    ``forward_with_intermediates`` returns one act per Linear INPUT
    (plus the final logits), in the same order as ``params``' 2-D
    weights — exactly the positional pairing ``LocalGoodnessCredit``
    (ff goodness and pepita inverse projections) and
    ``RandomProjectionsCredit`` iterate. The embedding is a bias-free
    Linear over synthesized one-hot ids (LM) or patch projections (vision),
    so every learnable weight is a Linear ``(out, in)`` matrix; LayerNorm
    gains/biases are 1-D and pass through the credit/update contracts
    untouched (they train only under autograd credit: bp / ff).
    """

    blocks: nn.ModuleList
    pe: Tensor
    mask: Tensor

    def __init__(self, config: GeometryConfig):
        super().__init__()
        self.config = config
        d = config.hidden_dims[0]
        self.d_model = d
        self.seq_len = config.seq_len
        self.num_heads = config.num_heads
        self.patch_size = getattr(config, "patch_size", 0)
        self.patch_embed_dim = getattr(config, "patch_embed_dim", 0)
        self.image_hw = config.image_hw
        self.in_channels = getattr(config, "in_channels", 1)

        if self.patch_size > 0:
            # Vision mode: patch embedding
            patch_dim = self.in_channels * self.patch_size * self.patch_size
            embed_dim = self.patch_embed_dim if self.patch_embed_dim > 0 else d
            self.patch_embed = nn.Linear(patch_dim, embed_dim, bias=False)
            # If embed_dim != d_model, add projection to d_model
            if embed_dim != d:
                self.patch_proj = nn.Linear(embed_dim, d, bias=False)
            else:
                self.patch_proj = None
            self.embed = None  # Not used in vision mode
        else:
            # Standard LM mode: token embedding
            self.embed = nn.Linear(config.input_dim, d, bias=False)
            self.patch_embed = None
            self.patch_proj = None

        self.blocks = nn.ModuleList(
            _TransformerBlock(d) for _ in range(config.num_layers)
        )
        self.head = nn.Linear(d, config.output_dim, bias=False)
        self.register_buffer("pe", _sinusoidal_pe(config.seq_len, d))
        mask = torch.triu(
            torch.ones(config.seq_len, config.seq_len, dtype=torch.bool), diagonal=1
        )
        self.register_buffer("mask", mask)

    @property
    def params(self) -> dict[str, Tensor]:
        return dict(self.named_parameters())

    def _attention(self, qkv: Tensor, b: int, t: int) -> Tensor:
        hd = self.d_model // self.num_heads
        q, k, v = (
            x.view(b, t, self.num_heads, hd).transpose(1, 2) for x in qkv.chunk(3, -1)
        )
        scores = q @ k.transpose(-2, -1) / (hd**0.5)
        scores = scores.masked_fill(self.mask[:t, :t], float("-inf"))
        out = torch.softmax(scores, dim=-1) @ v
        return out.transpose(1, 2).contiguous().view(b * t, self.d_model)

    def _apply_stack(
        self,
        x: Tensor,
        substrate: Substrate | None,
        intermediates: list[Tensor] | None = None,
    ) -> Tensor:
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        op = substrate.get_forward_operator()

        if self.patch_size > 0:
            h, b, t = self._patch_embed(x, op, intermediates)
        else:
            h, b, t = self._token_embed(x, op, intermediates)

        for block in self.blocks:
            h = self._apply_block(
                cast("_TransformerBlock", block), h, op, b, t, intermediates
            )

        if self.patch_size > 0:
            # Vision mode: pool over sequence before head
            h = h.view(b, t, self.d_model).mean(dim=1)  # [B, d_model]
        if intermediates is not None:
            intermediates.append(h)  # the readout's input
        logits = op(h, self.head.weight)  # [B, V] (vision) / [B*T, V] (LM)
        if intermediates is not None:
            intermediates.append(logits)
        return logits

    def _patch_embed(
        self,
        x: Tensor,
        op: Callable[[Tensor, Tensor], Tensor],
        intermediates: list[Tensor] | None,
    ) -> tuple[Tensor, int, int]:
        """Patchify an image to token activations; returns ``(h, b, t)``."""
        assert self.patch_embed is not None, "patch_embed not initialized"  # ruff: ignore[assert]
        if x.dim() == 2:
            b, flat_dim = x.shape
            expected_dim = self.in_channels * self.image_hw[0] * self.image_hw[1]
            if flat_dim != expected_dim:
                raise ValueError(
                    f"Flattened input dim {flat_dim} != expected {expected_dim} "
                    f"(in_channels={self.in_channels}, image_hw={self.image_hw})"
                )
            x = x.view(b, self.in_channels, *self.image_hw)
        b, c, h, w = x.shape
        if c != self.in_channels:
            raise ValueError(f"Expected {self.in_channels} channels, got {c}")
        if h != self.image_hw[0] or w != self.image_hw[1]:
            raise ValueError(f"Expected {self.image_hw}, got ({h}, {w})")

        ph, pw = self.patch_size, self.patch_size
        nh, nw = h // ph, w // pw
        t = nh * nw
        patches = x.view(b, c, nh, ph, nw, pw)
        patches = patches.permute(0, 2, 4, 1, 3, 5).reshape(b, t, c * ph * pw)
        if intermediates is not None:
            intermediates.append(patches.reshape(b * t, -1))
        embedded = op(patches, self.patch_embed.weight)
        if self.patch_proj is not None:
            if intermediates is not None:
                intermediates.append(embedded.reshape(b * t, -1))
            embedded = op(embedded, self.patch_proj.weight)
        h = torch.add(embedded, self.pe[:t].unsqueeze(0))
        return h.reshape(b * t, self.d_model), b, t

    def _token_embed(
        self,
        x: Tensor,
        op: Callable[[Tensor, Tensor], Tensor],
        intermediates: list[Tensor] | None,
    ) -> tuple[Tensor, int, int]:
        """One-hot a token batch to activations; returns ``(h, b, t)``."""
        b, t = x.shape
        x_long = x.long() if x.dtype != torch.long else x
        if self.embed is None:
            raise RuntimeError("embed is not initialized")
        onehot = torch.nn.functional.one_hot(x_long, self.config.input_dim).to(
            self.embed.weight.dtype
        )
        flat = onehot.view(b * t, -1)
        if intermediates is not None:
            intermediates.append(flat)
        embedded = op(flat, self.embed.weight).view(b, t, self.d_model)
        h = torch.add(embedded, self.pe[:t]).reshape(b * t, self.d_model)
        return h, b, t

    def _apply_block(
        self,
        block: _TransformerBlock,
        h: Tensor,
        op: Callable[[Tensor, Tensor], Tensor],
        b: int,
        t: int,
        intermediates: list[Tensor] | None,
    ) -> Tensor:
        """One pre-LN causal block; appends transition-input acts."""
        ln1_h = block.ln1(h)
        if intermediates is not None:
            intermediates.append(ln1_h)
        attn_ctx = self._attention(op(ln1_h, block.in_proj.weight), b, t)
        if intermediates is not None:
            intermediates.append(attn_ctx)
        h = torch.add(h, op(attn_ctx, block.out_proj.weight))
        ln2_h = block.ln2(h)
        if intermediates is not None:
            intermediates.append(ln2_h)
        f1 = torch.nn.functional.gelu(op(ln2_h, block.ffn1.weight))
        if intermediates is not None:
            intermediates.append(f1)
        return torch.add(h, op(f1, block.ffn2.weight))

    def forward(self, x: Tensor, substrate: Substrate | None = None) -> Tensor:
        return self._apply_stack(x, substrate)

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        """One act per learnable weight (its input), plus the readout's output.

        The chain is transition-ordered: act ``i`` is the input of the
        ``i``-th 2-D weight (``params`` order) and the last act is the
        logits — the contract the local-credit family and the
        feedback-alignment walk iterate positionally.
        """
        acts: list[Tensor] = []
        self._apply_stack(x, substrate, acts)
        return acts

    def route(self, activations: Tensor) -> Tensor:
        return self._apply_stack(activations, None)

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        own = dict(self.named_parameters())
        for name, param in new_params.items():
            if name in own:
                own[name].data.copy_(param)

    def transition_modules(self) -> list[nn.Module]:
        if self.patch_size > 0:
            mods = []
            if self.patch_embed is not None:
                mods.append(self.patch_embed)
            if self.patch_proj is not None:
                mods.append(self.patch_proj)
            return mods + list(self.blocks) + [self.head]
        else:
            return [m for m in [self.embed, *self.blocks, self.head] if m is not None]

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for causal transformer geometry.

        Token-mode layers use sequence-mode batch [B*T, features]; a patched
        vision readout pools the tokens first, so the readout input and logits
        use sample-mode batch [B, features].
        """
        d_model = self.config.hidden_dims[0]
        layers: list[LayerLayout] = []
        readout_mode: Literal["sample", "sequence"]
        if self.patch_size > 0:
            patch_dim = self.in_channels * self.patch_size * self.patch_size
            embed_dim = self.patch_embed_dim if self.patch_embed_dim > 0 else d_model
            layers.append(
                LayerLayout(
                    name="input",
                    batch_mode="sequence",
                    feature_shape=(patch_dim,),
                )
            )
            if embed_dim != d_model:
                layers.append(
                    LayerLayout(
                        name="patch_proj",
                        batch_mode="sequence",
                        feature_shape=(embed_dim,),
                    )
                )
            readout_mode = "sample"
        else:
            layers.append(
                LayerLayout(
                    name="input",
                    batch_mode="sequence",
                    feature_shape=(self.config.input_dim,),
                )
            )
            readout_mode = "sequence"
        # Per-block intermediate layers (all B*T, d_model)
        for i in range(self.config.num_layers):
            layers.append(
                LayerLayout(
                    name=f"block_{i}_ln1",
                    batch_mode="sequence",
                    feature_shape=(d_model,),
                )
            )
            layers.append(
                LayerLayout(
                    name=f"block_{i}_attn",
                    batch_mode="sequence",
                    feature_shape=(d_model,),
                )
            )
            layers.append(
                LayerLayout(
                    name=f"block_{i}_ln2",
                    batch_mode="sequence",
                    feature_shape=(d_model,),
                )
            )
            layers.append(
                LayerLayout(
                    name=f"block_{i}_ffn",
                    batch_mode="sequence",
                    feature_shape=(4 * d_model,),
                )
            )
        layers.append(
            LayerLayout(
                name="readout_input",
                batch_mode=readout_mode,
                feature_shape=(d_model,),
            )
        )
        layers.append(
            LayerLayout(
                name="output",
                batch_mode=readout_mode,
                feature_shape=(self.config.output_dim,),
                is_readout=True,
            )
        )
        return ActivationLayout(layers=tuple(layers), batch_size=batch_size)


def _make_recurrent_geometry(config: GeometryConfig) -> RecurrentGeometry:
    """Create RecurrentGeometry with its optional recurrent weight."""
    hidden_dim = config.hidden_dims[-1] if config.hidden_dims else None
    recurrent_weight = None
    if config.recurrent_weight is not None:
        recurrent_weight = torch.tensor(config.recurrent_weight)
    return RecurrentGeometry(
        config, hidden_dim=hidden_dim, recurrent_weight=recurrent_weight
    )


@geometry_backend("recurrent", ctor=_make_recurrent_geometry)
class RecurrentGeometry(nn.Module):
    """Recurrent attractor topology (Hopfield, EqProp MLPs).

    The hidden state is recurrently connected: h_{t+1} = f(h_t, x).
    """

    _layers: nn.ModuleList
    _recurrent_weight: nn.Parameter | None

    def __init__(
        self,
        config: GeometryConfig,
        layers: nn.ModuleList | None = None,
        hidden_dim: int | None = None,
        recurrent_weight: Tensor | None = None,
    ):
        super().__init__()
        self.config = config
        self._layers = layers or nn.ModuleList()
        self._recurrent_weight = None
        if not self._layers and config.hidden_dims:
            self._build_layers()
        if recurrent_weight is not None:
            self._recurrent_weight = nn.Parameter(recurrent_weight)
        elif hidden_dim is not None and self._recurrent_weight is None:
            # For EqProp, initialize recurrent weight to small random values
            # so the nudge can propagate backwards through the network
            # (zero init prevents gradient flow to hidden layers)
            self._recurrent_weight = nn.Parameter(
                torch.randn(hidden_dim, hidden_dim)
                * config.init_scale
                * RECURRENT_INIT_FACTOR
            )
        self._check_recurrent_width()

    def _check_recurrent_width(self) -> None:
        """One recurrent weight cannot span hidden layers of different widths.

        ``forward`` applies the recurrent connection after *every* hidden
        layer, so a single square weight is only meaningful when the hidden
        widths agree. Heterogeneous widths used to reach torch as a matmul
        shape error several layers in; the geometry knows the widths and the
        weight, so it is the right place to refuse.
        """
        if self._recurrent_weight is None:
            return
        widths = set(self.config.hidden_dims)
        if len(widths) > 1:
            msg = (
                f"RecurrentGeometry carries one recurrent weight of shape "
                f"{tuple(self._recurrent_weight.shape)} but its hidden widths are "
                f"{sorted(widths)}; a shared recurrent weight needs uniform "
                "hidden_dims"
            )
            raise ValueError(msg)

    def _build_layers(self) -> None:
        # For recurrent: input -> hidden (with recurrent), hidden -> output
        dims = (
            self.config.input_dim,
            *self.config.hidden_dims,
            self.config.output_dim,
        )
        self._layers = nn.ModuleList(
            _linear_stack(dims, self.config.init_scale, self.config.init_scheme)
        )
        # Add recurrent weight for the last hidden layer
        if len(self.config.hidden_dims) > 0 and self._recurrent_weight is None:
            hidden_dim = self.config.hidden_dims[-1]
            if self.config.recurrent_weight is not None:
                self._recurrent_weight = nn.Parameter(
                    torch.tensor(self.config.recurrent_weight)
                )
            else:
                # Small random initialization for EqProp
                self._recurrent_weight = nn.Parameter(
                    torch.randn(hidden_dim, hidden_dim)
                    * self.config.init_scale
                    * RECURRENT_INIT_FACTOR
                )
        self._set_param_names()

    def _set_param_names(self) -> None:
        """Set _param_name attribute on weight tensors for substrate keying."""
        for i, layer in enumerate(self._layers):
            if isinstance(layer, nn.Linear):
                _set_param_name(layer.weight, f"layer_{i}_weight")
                if layer.bias is not None:
                    _set_param_name(layer.bias, f"layer_{i}_bias")
        if self._recurrent_weight is not None:
            _set_param_name(self._recurrent_weight, "recurrent_weight")

    @property
    def params(self) -> dict[str, Tensor]:
        params = dict(self._layers.named_parameters())
        if self._recurrent_weight is not None:
            params["recurrent_weight"] = self._recurrent_weight
        return params  # type: ignore[return-value]

    @property
    def sequence_output(self) -> bool:
        """Whether ``forward`` keeps the time axis (the run setting, declared)."""
        return self.config.sequence

    def _sequence_linears(self) -> tuple[nn.Linear, nn.Linear, Tensor]:
        """The time-major contract: one hidden Linear, a readout, one recurrent weight."""
        linears = [layer for layer in self._layers if isinstance(layer, nn.Linear)]
        recurrent = self._recurrent_weight
        if recurrent is None or len(linears) != _SEQUENCE_LINEARS:
            raise ValueError(
                "a sequence geometry unrolls one hidden layer: expected two "
                f"Linears and a recurrent weight, got {len(linears)} Linear(s) "
                f"and {recurrent!r}"
            )
        return linears[0], linears[1], recurrent

    def sequence_states(
        self, x: Tensor, substrate: Substrate | None = None
    ) -> tuple[Tensor, Tensor]:
        """Unroll ``x (time, batch, input)`` into hidden states and logits.

        The chain is ``h_t = tanh(W_in x_t + W_rec h_{t-1} + b)`` with
        ``h_{-1} = 0`` and ``logits_t = W_out h_t + b_out``. The temporal
        credits read this same unroll (``_TemporalCredit._unroll``), so the
        forward and the credit share one implementation of the equations
        (TODO93 §19); a second copy would drift from the parity lock.
        """
        if x.dim() != 3:
            raise ValueError(
                "a sequence geometry reads x (time, batch, input) and returns "
                f"logits (time, batch, classes); got x {tuple(x.shape)}"
            )
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        op = substrate.get_forward_operator()
        linear_in, linear_out, recurrent = self._sequence_linears()
        time, batch = x.shape[0], x.shape[1]
        h = torch.zeros((batch, recurrent.shape[0]), device=x.device, dtype=x.dtype)
        states: list[Tensor] = []
        for step in range(time):
            pre = op(x[step], linear_in.weight)
            if linear_in.bias is not None:
                pre = torch.add(pre, linear_in.bias)
            pre = torch.add(pre, op(h, recurrent))
            h = torch.tanh(pre)
            states.append(h)
        hidden = torch.stack(states)
        logits = op(hidden, linear_out.weight)
        if linear_out.bias is not None:
            logits = torch.add(logits, linear_out.bias)
        return hidden, logits

    def forward(self, x: Tensor, substrate: Substrate | None = None) -> Tensor:
        """Full forward pass with recurrence (single step)."""
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        if self.config.sequence:
            return self.sequence_states(x, substrate)[1]
        op = substrate.get_forward_operator()
        h = x.flatten(1) if x.dim() > 2 else x
        for i, layer in enumerate(self._layers):
            if isinstance(layer, nn.Linear):
                h = op(h, layer.weight)
                if layer.bias is not None:
                    # Out-of-place: in-place adds break autograd
                    h = h + layer.bias  # ruff: ignore[non-augmented-assignment]
            else:
                h = layer(h)
            # Apply recurrent connection after each hidden layer (except output)
            if self._recurrent_weight is not None and i < len(self._layers) - 1:
                # Out-of-place: in-place adds break autograd
                h = h + op(h, self._recurrent_weight)  # ruff: ignore[non-augmented-assignment]
        return h

    def route(self, activations: Tensor) -> Tensor:
        """Single recurrent step: h_{t+1} = f(h_t) = activation(W_rec @ h_t).

        Expects activations to be the hidden state (batch_size x hidden_dim).
        """
        h = activations
        if self._recurrent_weight is not None:
            # Hidden state should match recurrent weight dimensions
            if h.shape[-1] == self._recurrent_weight.shape[0]:
                # Out-of-place: in-place matmul breaks autograd
                h = h @ self._recurrent_weight.T  # ruff: ignore[non-augmented-assignment]
            else:
                # Activations are output dim; we can't apply recurrent weight
                # This happens when route is called on output instead of hidden state
                pass
        return h

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        for name, param in new_params.items():
            if name == "recurrent_weight" and self._recurrent_weight is not None:
                self._recurrent_weight.data.copy_(param)
            else:
                parts = name.split(".")
                if len(parts) >= 2 and parts[0].isdigit():
                    layer_idx = int(parts[0])
                    param_name = ".".join(parts[1:])
                    if layer_idx < len(self._layers) and hasattr(
                        self._layers[layer_idx], param_name
                    ):
                        getattr(self._layers[layer_idx], param_name).data.copy_(param)
                else:
                    for layer in self._layers:
                        if hasattr(layer, name):
                            getattr(layer, name).data.copy_(param)

    def transition_modules(self) -> list[nn.Module]:
        return [m for m in self._layers if isinstance(m, nn.Linear)]

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for recurrent geometry.

        All layers use standard per-sample batch dimension [B, features].
        """
        layers: list[LayerLayout] = []
        # Input layer
        layers.append(
            LayerLayout(
                name="input",
                batch_mode="sample",
                feature_shape=(self.config.input_dim,),
            )
        )
        # Hidden layers
        for i, hidden_dim in enumerate(self.config.hidden_dims):
            layers.append(
                LayerLayout(
                    name=f"hidden_{i}",
                    batch_mode="sample",
                    feature_shape=(hidden_dim,),
                )
            )
        # Output/readout layer
        layers.append(
            LayerLayout(
                name="output",
                batch_mode="sample",
                feature_shape=(self.config.output_dim,),
                is_readout=True,
            )
        )
        return ActivationLayout(layers=tuple(layers), batch_size=batch_size)

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        """Forward pass returning intermediate activations for each layer."""
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        if self.config.sequence:
            hidden, logits = self.sequence_states(x, substrate)
            return [x, hidden, logits]
        op = substrate.get_forward_operator()
        h = x.flatten(1) if x.dim() > 2 else x
        acts = [h]
        for i, layer in enumerate(self._layers):
            if isinstance(layer, nn.Linear):
                h = op(h, layer.weight)
                if layer.bias is not None:
                    h = h + layer.bias  # ruff: ignore[non-augmented-assignment]
            else:
                h = layer(h)
                # Add after activation functions
                acts.append(h)
            # Apply recurrent connection after each hidden layer (except output)
            # Out-of-place: in-place adds pin the downstream settle graph
            if self._recurrent_weight is not None and i < len(self._layers) - 1:
                h = h + op(h, self._recurrent_weight)  # ruff: ignore[non-augmented-assignment]
        # Add final output if last layer was Linear (no trailing activation)
        if isinstance(self._layers[-1], nn.Linear):
            acts.append(h)
        return acts


def _make_tile_geometry(config: GeometryConfig) -> TileGeometry:
    """Create TileGeometry with its tile parameters."""
    return TileGeometry(
        config,
        neurons_per_tile=config.neurons_per_tile,
        tiles_per_layer=config.tiles_per_layer,
    )


def _make_tile_mesh_geometry(config: GeometryConfig) -> TileGeometry:
    """Create TileGeometry for tile_mesh topology with fixed tiles_per_layer."""
    return TileGeometry(
        config,
        neurons_per_tile=config.neurons_per_tile,
        tiles_per_layer=config.tiles_per_layer,
        use_tile_mesh_build=True,
    )


@geometry_backend("tile", ctor=_make_tile_geometry)
@geometry_backend("tile_mesh", ctor=_make_tile_mesh_geometry)
class TileGeometry(nn.Module):
    """TileNet mesh topology: modular independent tiles with local boundaries and asynchronous routing.

    Implements the Geometry protocol for the TileNet architecture. The topology consists of
    a layered tile graph where each tile is a computational unit with its own neurons,
    and tiles within a layer route activations in parallel. Inter-layer connections
    follow a dense or configurable adjacency pattern.

    Key properties:
    - Tile-local computation (each tile has its own weight matrix)
    - Layer-wise parallel routing
    - Configurable intra/inter-layer connectivity
    - Support for skip connections
    - Asynchronous boundary conditions (MoE-style gating)
    """

    _tile_weights: nn.ParameterDict
    _tile_biases: nn.ParameterDict
    _graph: TileGraph
    _input_projection: nn.Linear
    _output_projection: nn.Linear

    def __init__(
        self,
        config: GeometryConfig,
        tile_graph: TileGraph | None = None,
        neurons_per_tile: int = 48,
        tiles_per_layer: int = 4,
        use_skip_connections: bool = False,
        use_tile_mesh_build: bool = False,
    ):
        super().__init__()
        self.config = config
        self._tile_weights = nn.ParameterDict()
        self._tile_biases = nn.ParameterDict()

        if tile_graph is not None:
            self._graph = tile_graph
        else:
            self._graph = TileGraph()
            if use_tile_mesh_build:
                self._graph.build_tile_mesh(
                    input_dim=config.input_dim,
                    output_dim=config.output_dim,
                    neurons_per_tile=neurons_per_tile,
                    num_layers=config.num_layers,
                    tiles_per_layer=tiles_per_layer,
                    use_skip_connections=use_skip_connections,
                )
            else:
                # The layered graph tiles its input; compression replaces the
                # square input projection with a narrower learned one. The
                # projection below still maps the task width into the graph.
                self._graph.build_layered(
                    input_dim=config.input_compression or config.input_dim,
                    output_dim=config.output_dim,
                    neurons_per_tile=neurons_per_tile,
                    num_hidden_layers=max(config.num_layers - 2, 1),
                    tiles_per_layer=tiles_per_layer,
                    use_skip_connections=use_skip_connections,
                )

        self._build_projections()
        self._build_tile_params()
        self._set_projection_param_names()

    def _build_projections(self) -> None:
        """Build input/output projections between raw IO and tile-state space."""
        input_neurons = sum(
            self._graph.tiles[tid].neurons for tid in self._graph.input_tile_ids
        )
        output_neurons = sum(
            self._graph.tiles[tid].neurons for tid in self._graph.output_tile_ids
        )
        self._input_projection = nn.Linear(
            self.config.input_dim, input_neurons, bias=True
        )
        self._output_projection = nn.Linear(
            output_neurons, self.config.output_dim, bias=True
        )

    def _build_tile_params(self) -> None:
        """Per-edge incoming weights and per-tile biases."""
        import math

        for tid, tile in self._graph.tiles.items():
            if tile.is_input:
                continue
            bias = nn.Parameter(torch.zeros(tile.neurons))
            _set_param_name(bias, f"tile_bias_{tid}")
            self._tile_biases[str(tid)] = bias
            # Account for dense fan-in from tiles_per_layer source tiles in prev layer
            tiles_per_layer = getattr(self.config, "tiles_per_layer", 1)
            fan_in_scale = math.sqrt(max(1, tiles_per_layer))
            for src_id in tile.bwd_neighbors:
                src = self._graph.tiles[src_id]
                bound = (
                    1.0 / (math.sqrt(src.neurons) * fan_in_scale)
                    if src.neurons > 0
                    else 0.0
                )
                w = torch.empty(tile.neurons, src.neurons).uniform_(-bound, bound)
                param = nn.Parameter(w)
                _set_param_name(param, f"tile_weight_{src_id}_{tid}")
                self._tile_weights[f"{src_id}_{tid}"] = param

    def _set_projection_param_names(self) -> None:
        """Set _param_name on input/output projection weights."""
        if self._input_projection is not None:
            _set_param_name(self._input_projection.weight, "input_proj_weight")
            if self._input_projection.bias is not None:
                _set_param_name(self._input_projection.bias, "input_proj_bias")
        if self._output_projection is not None:
            _set_param_name(self._output_projection.weight, "output_proj_weight")
            if self._output_projection.bias is not None:
                _set_param_name(self._output_projection.bias, "output_proj_bias")

    @staticmethod
    def _weight_key(src_id: int, dst_id: int) -> str:
        return f"{src_id}_{dst_id}"

    @property
    def params(self) -> dict[str, Tensor]:
        params = {}
        if self._input_projection is not None:
            params.update({
                f"input_proj.{k}": v
                for k, v in self._input_projection.named_parameters()
            })
        if self._output_projection is not None:
            params.update({
                f"output_proj.{k}": v
                for k, v in self._output_projection.named_parameters()
            })
        params.update({f"tile_bias.{k}": v for k, v in self._tile_biases.items()})
        params.update({f"tile_weight.{k}": v for k, v in self._tile_weights.items()})
        return params

    def forward(self, x: Tensor, substrate: Substrate | None = None) -> Tensor:
        """Route input through the tile mesh using substrate's forward operator."""
        substrate = self._get_substrate(substrate)
        op = substrate.get_forward_operator()

        # Flatten input if needed (match FeedforwardGeometry behavior)
        h = x.flatten(1) if x.dim() > 2 else x

        # Project input to tile space
        h = self._input_projection(h)

        # Set input tile activities
        self._set_input_activities(h)

        # Forward propagate through layers
        self._propagate_layers(op)

        # Collect and project output
        return self._collect_output(x)

    def _get_substrate(self, substrate: Substrate | None) -> Substrate:
        """Get substrate, defaulting to DigitalSubstrate."""
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        return substrate

    def _set_input_activities(self, h: Tensor) -> None:
        """Set input tile activities from projected input."""
        offset = 0
        for tid in self._graph.input_tile_ids:
            n = self._graph.tiles[tid].neurons
            self._graph.tiles[tid].activity = h[:, offset : offset + n]
            offset += n

    def _propagate_layers(self, op: ForwardOp) -> None:
        """Forward propagate through all non-input layers."""
        for layer_tiles in self._graph.layer_ids[1:]:
            for tid in layer_tiles:
                self._propagate_tile(tid, op)

    def _propagate_tile(self, tid: int, op: ForwardOp) -> None:
        """Propagate a single tile."""
        tile = self._graph.tiles[tid]
        acc: Tensor | None = None
        for src_id in tile.bwd_neighbors:
            src_act = self._graph.tiles[src_id].activity
            if src_act is None:
                continue
            w = self._tile_weights[self._weight_key(src_id, tid)]
            contrib = op(src_act, w)
            acc = contrib if acc is None else acc + contrib
        if acc is not None:
            acc += self._tile_biases[str(tid)].unsqueeze(0).expand(acc.shape[0], -1)
            tile.activity = acc
            tile.prediction = acc

    def _collect_output(self, x: Tensor) -> Tensor:
        """Collect output tile activities and apply output projection."""
        out_acts: list[Tensor] = []
        for tid in self._graph.output_tile_ids:
            act = self._graph.tiles[tid].activity
            if act is not None:
                out_acts.append(act)

        if not out_acts:
            return torch.empty(x.shape[0], self.config.output_dim, device=x.device)

        h = torch.cat(out_acts, dim=1)
        return self._output_projection(h)

    def route(self, activations: Tensor) -> Tensor:
        """Single-step routing through the tile mesh (for settling dynamics).

        This is used by StateDynamics for iterative settling. It expects
        activations to already be in tile space (i.e., after input projection).
        """
        # For settling, we assume activations represent the current tile activities
        # We need to distribute them to the appropriate tiles and route one step
        # This is a simplified version - in practice, the StateDynamics would
        # maintain the tile activities directly
        return self._route_flat(activations)

    def _route_flat(self, flat_activations: Tensor) -> Tensor:
        """Route flat concatenated tile activities through one step."""
        # Distribute flat activations to tiles
        self._set_tile_activities_from_flat(flat_activations)

        # One propagation step through all non-input tiles
        for layer_tiles in self._graph.layer_ids[1:]:
            for tid in layer_tiles:
                tile = self._graph.tiles[tid]
                acc: Tensor | None = None
                for src_id in tile.bwd_neighbors:
                    src_act = self._graph.tiles[src_id].activity
                    if src_act is None:
                        continue
                    w = self._tile_weights[self._weight_key(src_id, tid)]
                    contrib = src_act @ w.T
                    acc = contrib if acc is None else acc + contrib
                if acc is not None:
                    acc += (
                        self
                        ._tile_biases[str(tid)]
                        .unsqueeze(0)
                        .expand(acc.shape[0], -1)
                    )
                    tile.activity = acc
                    tile.prediction = acc

        # Collect and flatten
        acts: list[Tensor] = []
        for layer_tiles in self._graph.layer_ids:
            for tid in layer_tiles:
                act = self._graph.tiles[tid].activity
                if act is not None:
                    acts.append(act)
        return (
            torch.cat(acts, dim=1)
            if acts
            else torch.empty(
                flat_activations.shape[0], 0, device=flat_activations.device
            )
        )

    def _set_tile_activities_from_flat(self, flat_activations: Tensor) -> None:
        """Distribute flat concatenated activations to individual tiles."""
        offset = 0
        for layer_tiles in self._graph.layer_ids:
            for tid in layer_tiles:
                n = self._graph.tiles[tid].neurons
                if offset + n <= flat_activations.shape[1]:
                    self._graph.tiles[tid].activity = flat_activations[
                        :, offset : offset + n
                    ]
                    offset += n

    def _get_flat_activities(self) -> Tensor:
        """Collect all tile activities as a flat concatenated tensor."""
        acts: list[Tensor] = []
        for layer_tiles in self._graph.layer_ids:
            for tid in layer_tiles:
                act = self._graph.tiles[tid].activity
                if act is not None:
                    acts.append(act)
        return torch.cat(acts, dim=1) if acts else torch.empty(1, 0)

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        """Update geometry parameters in-place from ParameterUpdate output."""
        handlers = {
            "input_proj.": (
                self._input_projection,
                lambda n: n.replace("input_proj.", ""),
            ),
            "output_proj.": (
                self._output_projection,
                lambda n: n.replace("output_proj.", ""),
            ),
            "tile_bias.": (self._tile_biases, lambda n: n.replace("tile_bias.", "")),
            "tile_weight.": (
                self._tile_weights,
                lambda n: n.replace("tile_weight.", ""),
            ),
        }

        for name, param in new_params.items():
            handled = False
            for prefix, (target, key_fn) in handlers.items():
                if name.startswith(prefix):
                    key = key_fn(name)
                    if hasattr(target, key):
                        getattr(target, key).data.copy_(param)
                    handled = True
                    break

            if not handled:
                # Direct match for backward compatibility
                if name in self._tile_weights:
                    self._tile_weights[name].data.copy_(param)
                elif name in self._tile_biases:
                    self._tile_biases[name].data.copy_(param)

    def _validate_shapes(self) -> None:
        """Validate that projection dimensions match tile graph structure.

        Checks that input/output projection dimensions match the sum of
        input/output tile neurons. Raises ValueError if mismatch detected.
        """
        # Validate input projection
        input_neurons = sum(
            self._graph.tiles[tid].neurons for tid in self._graph.input_tile_ids
        )
        in_feats = self._input_projection.in_features
        out_feats = self._input_projection.out_features
        if in_feats != self.config.input_dim:
            msg = f"Input projection in_features ({in_feats}) != config.input_dim ({self.config.input_dim})"
            raise ValueError(msg)
        if out_feats != input_neurons:
            msg = f"Input projection out_features ({out_feats}) != sum of input tile neurons ({input_neurons})"
            raise ValueError(msg)

        # Validate output projection
        output_neurons = sum(
            self._graph.tiles[tid].neurons for tid in self._graph.output_tile_ids
        )
        out_in_feats = self._output_projection.in_features
        out_out_feats = self._output_projection.out_features
        if out_in_feats != output_neurons:
            msg = f"Output projection in_features ({out_in_feats}) != sum of output tile neurons ({output_neurons})"
            raise ValueError(msg)
        if out_out_feats != self.config.output_dim:
            msg = f"Output projection out_features ({out_out_feats}) != config.output_dim ({self.config.output_dim})"
            raise ValueError(msg)

    def transition_modules(self) -> list[nn.Module]:
        """Return modules in forward order for TransitionGraph protocol."""
        modules = []
        if self._input_projection is not None:
            modules.append(self._input_projection)
        # Tile weights are Parameters, not Modules
        if self._output_projection is not None:
            modules.append(self._output_projection)
        return modules

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for tile geometry.

        All layers use standard per-sample batch dimension [B, features].
        """
        # Count total neurons per layer
        layer_neurons = []
        for layer_tiles in self._graph.layer_ids:
            total = sum(self._graph.tiles[tid].neurons for tid in layer_tiles)
            layer_neurons.append(total)

        layers: list[LayerLayout] = []
        # Input projection output (first layer)
        layers.append(
            LayerLayout(
                name="input_proj",
                batch_mode="sample",
                feature_shape=(layer_neurons[0],) if layer_neurons else (0,),
            )
        )
        # Hidden layers
        for i, neurons in enumerate(layer_neurons[1:-1], 1):
            layers.append(
                LayerLayout(
                    name=f"layer_{i}",
                    batch_mode="sample",
                    feature_shape=(neurons,),
                )
            )
        # Output projection output (readout)
        if len(layer_neurons) > 1:
            layers.append(
                LayerLayout(
                    name="output_proj",
                    batch_mode="sample",
                    feature_shape=(self.config.output_dim,),
                    is_readout=True,
                )
            )
        return ActivationLayout(layers=tuple(layers), batch_size=batch_size)

    def get_boundary_tiles(self, device_map: dict[int, int]) -> dict[int, list[int]]:
        """Identify boundary tiles that connect to different devices.

        For P2P/distributed training, this identifies tiles that need
        cross-device communication.
        """
        return self._graph.get_boundary_tiles(device_map)

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        """Forward pass returning intermediate activations for each layer."""
        substrate = self._get_substrate(substrate)
        op = substrate.get_forward_operator()

        # Project input to tile space
        h = self._input_projection(x)
        acts = [h]  # Input projection output

        # Set input tile activities
        self._set_input_activities(h)

        # Forward propagate through layers
        self._propagate_layers(op)

        # Collect output tile activities
        out_acts: list[Tensor] = []
        for tid in self._graph.output_tile_ids:
            act = self._graph.tiles[tid].activity
            if act is not None:
                out_acts.append(act)

        if out_acts:
            h = torch.cat(out_acts, dim=1)
            out = self._output_projection(h)
            acts.append(out)

        return acts

    # --- Tile block view (R11.1.4 settle-kernel contract) ---

    @property
    def _block_view(self) -> TileBlockView:
        view = getattr(self, "_block_view_cache", None)
        if view is None:
            view = build_block_view(self._graph)
            self._block_view_cache = view
        return view

    @property
    def block_act_count(self) -> int:
        """Length of the settled block-act layout [x, z_0..z_{L-1}, output]."""
        return self._block_view.block_act_count

    def layered_params(self):
        """Per-transition block weights for the substrate settle kernel."""
        return tile_layered_params(self._block_view, self.params)

    def settle_blocks(self, x: Tensor, substrate: Substrate) -> list[Tensor]:
        """Initial block activities for settling: [x, z_0..z_{L-1}, output]."""
        return settle_block_acts(self._block_view, self, x, substrate)

    def assemble_blocks(self, named: dict[str, Tensor]) -> tuple[Tensor, ...]:
        """Per-transition block matrices from a name->tensor mapping."""
        return assemble_transition_blocks(self._block_view, named)

    def scatter_block_grads(self, block_grads: list[Tensor]) -> list[Tensor]:
        """Scatter per-transition block pseudo-gradients to per-edge parameters."""
        from computronium.ontology.utils import _learnable_weight_names

        return _scatter_block_grads(
            self._block_view, block_grads, _learnable_weight_names(self.params)
        )

    def hopfield_energy(self, acts: list[Tensor]) -> Tensor:
        """Hopfield energy over the block layout [x, z_0..z_{L-1}, output]."""
        return tile_hopfield_energy(self._block_view, acts, self.params)


def _pool_to(x: Tensor, pool_hw: tuple[int, int]) -> Tensor:
    """Pool a conv feature map onto ``pool_hw``.

    ``adaptive_avg_pool2d`` has no deterministic CUDA backward, so a cell at
    the reproducibility box (``deterministic=True``) died with "does not have a
    deterministic implementation" (TODO104 A15). When the extent divides
    evenly the two operators are identical, and ``avg_pool2d`` is
    deterministic; a non-divisible extent keeps the adaptive operator.
    """
    height, width = x.shape[-2:]
    pool_h, pool_w = pool_hw
    if height % pool_h == 0 and width % pool_w == 0:
        return nn.functional.avg_pool2d(x, (height // pool_h, width // pool_w))
    return nn.functional.adaptive_avg_pool2d(x, pool_hw)


@geometry_backend("conv")
class ConvGeometry(nn.Module):
    """Convolutional topology: shared kernels routed through the substrate operator.

    Each conv layer is a flat kernel matrix applied to im2col patches
    (``unfold → op(patches, W_i) → fold``), so substrate physics stay in
    the loop exactly as for dense routing. An adaptive average pool fixes
    the classifier head's input extent.
    """

    _conv_weights: nn.ParameterDict
    _conv_biases: nn.ParameterDict
    _head: nn.Linear

    def __init__(self, config: GeometryConfig):
        # Auto-correct even kernel_size to next odd (must be odd for symmetric padding)
        kernel_size = config.kernel_size
        if kernel_size % 2 == 0:
            kernel_size += 1
            from computronium.core.logging import get_logger

            get_logger().debug(
                "ConvGeometry kernel_size must be odd; auto-corrected %s -> %s",
                config.kernel_size,
                kernel_size,
            )
        config = replace(config, kernel_size=kernel_size)
        super().__init__()
        self.config = config
        self._conv_weights = nn.ParameterDict()
        self._conv_biases = nn.ParameterDict()
        c_in = config.in_channels
        for i in range(len(config.conv_channels)):
            c_out = config.conv_channels[i]
            fan_in = c_in * config.kernel_size**2
            weight = nn.Parameter(torch.randn(c_out, fan_in) * (1.0 / fan_in) ** 0.5)
            if config.init_scale != DEFAULT_INIT_SCALE:
                weight.data.mul_(config.init_scale / DEFAULT_INIT_SCALE)
            self._conv_weights[f"layer_{i}"] = weight
            self._conv_biases[f"layer_{i}"] = nn.Parameter(torch.zeros(c_out))
            c_in = c_out
        self._head = nn.Linear(
            c_in * config.pool_hw[0] * config.pool_hw[1], config.output_dim
        )
        if config.init_scale != DEFAULT_INIT_SCALE:
            self._head.weight.data.mul_(config.init_scale / DEFAULT_INIT_SCALE)
        self._set_param_names()

    def _set_param_names(self) -> None:
        for key, weight in self._conv_weights.items():
            _set_param_name(weight, f"{key}_weight")
            _set_param_name(self._conv_biases[key], f"{key}_bias")
        _set_param_name(self._head.weight, "head_weight")
        if self._head.bias is not None:
            _set_param_name(self._head.bias, "head_bias")

    @property
    def params(self) -> dict[str, Tensor]:
        params: dict[str, Tensor] = {}
        for key, weight in self._conv_weights.items():
            params[f"{key}_weight"] = weight
            params[f"{key}_bias"] = self._conv_biases[key]
        params["head_weight"] = self._head.weight
        params["head_bias"] = self._head.bias
        return params

    def _im2col(self, x: Tensor) -> tuple[Tensor, int]:
        """Reshape (B, C, H, W) input into flat patches for the operator."""
        k = self.config.kernel_size
        p = k // 2
        patches = nn.functional.unfold(x, k, stride=1, padding=p)
        b, _, n = patches.shape
        return patches.transpose(1, 2).reshape(b * n, -1), n

    def _stack(self, x: Tensor, op: Callable[[Tensor, Tensor], Tensor]) -> Tensor:
        c = self.config.in_channels
        h, w = self.config.input_hw
        if x.dim() == 2:
            x = x.view(-1, c, h, w)
        side = h
        for i, _ in enumerate(self.config.conv_channels):
            patches, n = self._im2col(x)
            out = op(patches, self._conv_weights[f"layer_{i}"])
            # Out-of-place: in-place adds pin the downstream settle graph
            out = out + self._conv_biases[f"layer_{i}"]  # ruff: ignore[non-augmented-assignment]
            x = torch.relu(out.view(x.shape[0], n, -1).transpose(1, 2))
            x = x.reshape(x.shape[0], -1, side, side)
        return _pool_to(x, self.config.pool_hw).flatten(1)

    def forward(self, x: Tensor, substrate: Substrate | None = None) -> Tensor:
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        op = substrate.get_forward_operator()
        features = self._stack(x, op)
        return op(features, self._head.weight) + self._head.bias

    def route(self, activations: Tensor) -> Tensor:
        features = self._stack(activations, lambda a, w: a @ w.T)
        return features @ self._head.weight.T + self._head.bias

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        op = substrate.get_forward_operator()
        c = self.config.in_channels
        h, w = self.config.input_hw
        acts = [x.flatten(1) if x.dim() > 2 else x]
        if x.dim() == 2:
            x = x.view(-1, c, h, w)
        side = h
        for i, _ in enumerate(self.config.conv_channels):
            patches, n = self._im2col(x)
            out = op(patches, self._conv_weights[f"layer_{i}"])
            # Out-of-place: in-place adds pin the downstream settle graph
            out = out + self._conv_biases[f"layer_{i}"]  # ruff: ignore[non-augmented-assignment]
            x = torch.relu(out.view(x.shape[0], n, -1).transpose(1, 2))
            x = x.reshape(x.shape[0], -1, side, side)
            acts.append(x.flatten(1))
        pooled = _pool_to(x, self.config.pool_hw).flatten(1)
        acts.append(op(pooled, self._head.weight) + self._head.bias)
        return acts

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        for name, param in new_params.items():
            if name.endswith("_weight") and name.startswith("layer_"):
                self._conv_weights[name[: -len("_weight")]].data.copy_(param)
            elif name.endswith("_bias") and name.startswith("layer_"):
                self._conv_biases[name[: -len("_bias")]].data.copy_(param)
            elif name == "head_weight":
                self._head.weight.data.copy_(param)
            elif name == "head_bias":
                self._head.bias.data.copy_(param)

    def transition_modules(self) -> list[nn.Module]:
        return [self._head]

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for conv geometry.

        All layers use standard per-sample batch dimension [B, features].
        """
        layers: list[LayerLayout] = []
        # Input (flattened)
        c, h, w = self.config.in_channels, *self.config.input_hw
        layers.append(
            LayerLayout(
                name="input",
                batch_mode="sample",
                feature_shape=(c * h * w,),
            )
        )
        # Conv layers (after flattening and pooling)
        for i, c_out in enumerate(self.config.conv_channels):
            layers.append(
                LayerLayout(
                    name=f"conv_{i}",
                    batch_mode="sample",
                    feature_shape=(c_out * h * w,),  # Pre-pooling
                )
            )
        # Pooled features before head
        ph, pw = self.config.pool_hw
        layers.append(
            LayerLayout(
                name="pooled",
                batch_mode="sample",
                feature_shape=(self.config.conv_channels[-1] * ph * pw,),
            )
        )
        # Output/readout
        layers.append(
            LayerLayout(
                name="output",
                batch_mode="sample",
                feature_shape=(self.config.output_dim,),
                is_readout=True,
            )
        )
        return ActivationLayout(layers=tuple(layers), batch_size=batch_size)


@geometry_backend("graph")
class GraphGeometry(nn.Module):
    """Graph topology: message passing over an edge index.

    Implements a multi-layer Graph Neural Network where each layer performs:
        1. Feature transformation via the substrate's forward operator
        2. Neighborhood aggregation (mean pooling over neighbors)

    The edge_index is provided via config (serialized as nested lists for JSON
    compatibility). Multiple layers are stacked with ReLU activations between.
    """

    # Pipeline capability flag: only this geometry consumes graph kwargs
    # (edge_index, batch); the pipeline filters them for every other geometry.
    accepts_graph_kwargs = True

    _layer_weights: nn.ParameterDict
    _layer_biases: nn.ParameterDict
    _head: nn.Linear

    def __init__(self, config: GeometryConfig):
        super().__init__()
        self.config = config
        self._layer_weights = nn.ParameterDict()
        self._layer_biases = nn.ParameterDict()

        # Parse edge_index from config (stored as list[list[int]])
        if config.connectivity is None or "edge_index" not in config.connectivity:
            raise ValueError(
                "GraphGeometry requires config.connectivity with 'edge_index' key"
            )
        edge_index = config.connectivity["edge_index"]
        self.register_buffer(
            "_edge_index", torch.tensor(edge_index, dtype=torch.long), persistent=False
        )

        # Build layers
        c_in = config.input_dim
        hidden_dims = config.hidden_dims if config.hidden_dims else (64,)
        width = hidden_dims[0]
        num_hidden = len(hidden_dims)
        for i, c_out in enumerate(hidden_dims):
            weight = nn.Parameter(torch.randn(c_out, c_in))
            if config.init_scheme == "mupc":
                nn.init.normal_(weight)
                weight.data.mul_(1.0 / (width * num_hidden) ** 0.5)
            else:
                weight.data.mul_((1.0 / c_in) ** 0.5)
                if config.init_scale != DEFAULT_INIT_SCALE:
                    weight.data.mul_(config.init_scale / DEFAULT_INIT_SCALE)
            self._layer_weights[f"layer_{i}"] = weight
            self._layer_biases[f"layer_{i}"] = nn.Parameter(torch.zeros(c_out))
            c_in = c_out

        # Classifier head
        self._head = nn.Linear(c_in, config.output_dim)
        if config.init_scheme == "mupc":
            nn.init.normal_(self._head.weight)
            self._head.weight.data.mul_(1.0 / width)
        elif config.init_scale != DEFAULT_INIT_SCALE:
            self._head.weight.data.mul_(config.init_scale / DEFAULT_INIT_SCALE)

        self._set_param_names()
        self._compute_degrees()
        self._pool_context: PoolContext | None = None

    def _set_param_names(self) -> None:
        for key, weight in self._layer_weights.items():
            _set_param_name(weight, f"{key}_weight")
            _set_param_name(self._layer_biases[key], f"{key}_bias")
        _set_param_name(self._head.weight, "head_weight")
        if self._head.bias is not None:
            _set_param_name(self._head.bias, "head_bias")

    def _degrees(self, edge_index: Tensor, num_nodes: int) -> Tensor:
        """In-degrees with the self connection folded in ``(A + I)``.

        Mean aggregation without a self connection replaces every node's
        features with its neighbours' mean, so a node's own signal survives
        only as a weight product and a source-only node collapses to zero.
        """
        dst = edge_index[1]
        deg = torch.zeros(num_nodes, dtype=torch.long, device=dst.device)
        deg.scatter_add_(0, dst, torch.ones_like(dst))
        return deg + 1

    def _compute_degrees(self) -> None:
        """Pre-compute neighbor counts for (A + I) mean aggregation."""
        num_nodes = int(self._edge_index.max().item()) + 1
        self.register_buffer(
            "_deg", self._degrees(self._edge_index, num_nodes), persistent=False
        )

    @staticmethod
    def _graph_counts(batch: Tensor) -> Tensor:
        """Nodes per graph for a PyG batch vector."""
        counts = torch.zeros(
            int(batch.max().item()) + 1, dtype=torch.float32, device=batch.device
        )
        counts.scatter_add_(0, batch, torch.ones_like(batch, dtype=torch.float32))
        return counts

    def pool_context(self) -> PoolContext | None:
        """``(node → graph, nodes per graph, mean)`` of the last batched call.

        Persists past the call on purpose: a credit that walks the error back
        through a pooled readout needs the pooling map, which is not in the
        activation stack. Node-mode calls clear it.
        """
        return self._pool_context

    def _pool(self, h: Tensor, batch: Tensor) -> Tensor:
        """Reduce the node stack onto its graphs with the configured readout.

        The import is local: torch_geometric's package import reaches a
        deprecated ``torch.jit.script`` path (unsupported on Python 3.14) and
        its LLM datasets, which a non-graph cell must not pay.
        """
        from computronium._dependencies import require

        pools = require("torch_geometric.nn")
        if self.config.pooling == "sum":
            return pools.global_add_pool(h, batch)
        return pools.global_mean_pool(h, batch)

    @contextmanager
    def _batched(self, x: Tensor, edge_index: Tensor, batch: Tensor):
        """Scope the edge index, degrees and pooling map to one graph batch.

        Node count comes from the activation rows, not from ``edge_index.max()``:
        PyG appends trailing isolated nodes after the last edge, and a degree
        vector sized from the edges alone then broadcasts against a wider
        activation (``1201 vs 1134``) or leaves those nodes unnormalised.
        """
        original = (self._edge_index, self._deg)
        device = x.device
        self._edge_index = edge_index.to(device)
        self._deg = self._degrees(self._edge_index, x.shape[0])
        self._pool_context = PoolContext(
            batch, self._graph_counts(batch), mean=self.config.pooling == "mean"
        )
        try:
            yield
        finally:
            self._edge_index, self._deg = original

    @property
    def num_nodes(self) -> int:
        return int(self._edge_index.max().item()) + 1

    def node_depths(self, metric: DepthMetric) -> Tensor:
        """Per-node effective depth under ``metric`` (R11.3.13).

        Depth-scaled (μPC) studies on graph topologies key off this instead
        of layer counts, which understate path length on non-layered graphs.
        """
        return metric.per_node(self.num_nodes)

    def _move_edge_index(self, device: torch.device) -> None:
        """Move degree buffer to device (edge_index is a registered buffer)."""
        if hasattr(self, "_deg") and self._deg.device != device:
            self._deg = self._deg.to(device)

    @property
    def params(self) -> dict[str, Tensor]:
        params: dict[str, Tensor] = {}
        for key, weight in self._layer_weights.items():
            params[f"{key}_weight"] = weight
            params[f"{key}_bias"] = self._layer_biases[key]
        params["head_weight"] = self._head.weight
        params["head_bias"] = self._head.bias
        return params

    def _aggregate(self, h: Tensor) -> Tensor:
        """Mean over neighbours and self: ``(A + I)`` in PyG edge order.

        ``edge_index[0]`` sends, ``edge_index[1]`` receives, so a node's new
        features average its in-neighbours' features with its own.
        """
        src, dst = self._edge_index
        aggr = h.clone()
        aggr.index_add_(0, dst, h[src])
        return aggr / self._deg.unsqueeze(1).to(h.dtype)

    def _stack(self, x: Tensor, op: Callable[[Tensor, Tensor], Tensor]) -> Tensor:
        """Apply stacked graph layers with substrate operator for feature transform."""
        self._move_edge_index(x.device)
        h = x
        for i in range(len(self._layer_weights)):
            weight = self._layer_weights[f"layer_{i}"]
            bias = self._layer_biases[f"layer_{i}"]
            # Feature transformation via substrate operator
            h = op(h, weight)
            # Out-of-place: in-place adds pin the downstream settle graph
            h = h + bias  # ruff: ignore[non-augmented-assignment]
            # Non-linearity
            h = torch.relu(h)
            # Neighborhood aggregation
            h = self._aggregate(h)
        return h

    def forward(
        self,
        x: Tensor,
        substrate: Substrate | None = None,
        edge_index: Tensor | None = None,
        batch: Tensor | None = None,
    ) -> Tensor:
        """Forward pass supporting both node and graph classification.

        Node classification (Planetoid): forward(x, substrate) - uses stored edge_index
        Graph classification (TUDataset): forward(x, edge_index, batch) - uses provided edge_index and batch
        """
        if substrate is None and edge_index is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()

        # Graph classification mode: edge_index and batch provided
        if edge_index is not None and batch is not None:
            with self._batched(x, edge_index, batch):
                op = (
                    substrate.get_forward_operator()
                    if substrate is not None
                    else lambda a, w: a @ w.T
                )
                h = self._pool(self._stack(x, op), batch)
                return op(h, self._head.weight) + self._head.bias

        # Node classification mode: use stored edge_index
        self._pool_context = None
        if x.shape[0] != self.num_nodes:
            raise ValueError(
                f"graph node-mode forward got {x.shape[0]} rows for a "
                f"{self.num_nodes}-node static edge index; a batched graph input "
                "must pass edge_index and batch, because an unbatched caller "
                "feeds node rows to a foreign edge list (an out-of-bounds index "
                "on CUDA, a caught warning on CPU)"
            )
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        op = substrate.get_forward_operator()
        h = self._stack(x, op)
        return op(h, self._head.weight) + self._head.bias

    def route(self, activations: Tensor) -> Tensor:
        """Single-step routing through the graph (for settling dynamics)."""
        h = self._stack(activations, lambda a, w: a @ w.T)
        return h @ self._head.weight.T + self._head.bias

    def settle_blocks(
        self, x: Tensor, substrate: Substrate, *args, **kwargs
    ) -> list[Tensor]:
        """Activity stack for settling: ``[x, h_1, ..., h_L, logits]``.

        Graph classification pools the node stack per graph before the head,
        so the logits are batch-sized while the hidden acts are node-sized.
        """
        edge_index = kwargs.get("edge_index")
        batch = kwargs.get("batch")
        if edge_index is None or batch is None:
            return self.forward_with_intermediates(x, substrate)

        op = (
            substrate.get_forward_operator()
            if substrate is not None
            else lambda a, w: a @ w.T
        )
        with self._batched(x, edge_index, batch):
            acts = [x]
            h = x
            for i in range(len(self._layer_weights)):
                weight = self._layer_weights[f"layer_{i}"]
                bias = self._layer_biases[f"layer_{i}"]
                h = op(h, weight)
                h = h + bias  # ruff: ignore[non-augmented-assignment]
                h = torch.relu(h)
                h = self._aggregate(h)
                acts.append(h)
            out = op(self._pool(acts[-1], batch), self._head.weight)
            acts.append(out + self._head.bias)
            return acts

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        # A batched graph input has no node-mode reading: the readout is pooled
        # and aggregation needs that batch's edges. Delegate so the act stack
        # matches ``forward`` instead of aggregating over the static edge list.
        if kwargs.get("edge_index") is not None and kwargs.get("batch") is not None:
            return self.settle_blocks(x, substrate, *args, **kwargs)
        op = substrate.get_forward_operator()
        self._move_edge_index(x.device)

        acts = [x]
        h = x
        for i in range(len(self._layer_weights)):
            weight = self._layer_weights[f"layer_{i}"]
            bias = self._layer_biases[f"layer_{i}"]
            h = op(h, weight)
            h = h + bias  # ruff: ignore[non-augmented-assignment]
            h = torch.relu(h)
            h = self._aggregate(h)
            acts.append(h)

        out = op(h, self._head.weight) + self._head.bias
        acts.append(out)
        return acts

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        for name, param in new_params.items():
            if name.endswith("_weight") and name.startswith("layer_"):
                self._layer_weights[name[: -len("_weight")]].data.copy_(param)
            elif name.endswith("_bias") and name.startswith("layer_"):
                self._layer_biases[name[: -len("_bias")]].data.copy_(param)
            elif name == "head_weight":
                self._head.weight.data.copy_(param)
            elif name == "head_bias":
                self._head.bias.data.copy_(param)

    def transition_modules(self) -> list[nn.Module]:
        return [self._head]

    @property
    def layered_params(self) -> LayeredParams:
        """Return layered params for settle kernel (R11.1.4)."""
        from computronium.ontology._settle_kernel import (
            LayeredParams,
            group_transitions,
        )

        # Build module list in order: linears and activations
        modules: list[nn.Module] = []
        for i in range(len(self._layer_weights)):
            weight = self._layer_weights[f"layer_{i}"]
            bias = self._layer_biases[f"layer_{i}"]
            # Create a synthetic linear module for transition grouping
            linear = nn.Linear(weight.shape[1], weight.shape[0], bias=True)
            linear.weight = weight
            linear.bias = bias
            modules.append(linear)
            modules.append(nn.ReLU())
        modules.append(self._head)

        linears = [m for m in modules if isinstance(m, nn.Linear)]
        activations = [m for m in modules if not isinstance(m, nn.Linear)]
        recurrent = getattr(self, "_recurrent_weight", None)

        return LayeredParams(
            weights=tuple(layer.weight for layer in linears),
            biases=tuple(layer.bias for layer in linears),
            activations=tuple(activations),
            recurrent_weight=recurrent if isinstance(recurrent, Tensor) else None,
            transitions=group_transitions(modules),
            residual=bool(getattr(self, "residual", False)),
        )

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for graph geometry.

        All layers use standard per-sample batch dimension [B, features].
        Note: GraphGeometry operates on node-level features [num_nodes, features]
        which are batched as [B, num_nodes, features] and flattened to [B*num_nodes, features]
        for the substrate operator. The layout reflects the per-node feature shape.
        """
        num_nodes = self.num_nodes
        layers: list[LayerLayout] = []
        # Input (per node)
        layers.append(
            LayerLayout(
                name="input",
                batch_mode="sample",
                feature_shape=(num_nodes, self.config.input_dim),
            )
        )
        # Hidden layers (per node)
        for i, c_out in enumerate(self.config.hidden_dims):
            layers.append(
                LayerLayout(
                    name=f"hidden_{i}",
                    batch_mode="sample",
                    feature_shape=(num_nodes, c_out),
                )
            )
        # Output/readout (per node, then pooled/classified)
        layers.append(
            LayerLayout(
                name="output",
                batch_mode="sample",
                feature_shape=(self.config.output_dim,),
                is_readout=True,
            )
        )
        return ActivationLayout(
            layers=tuple(layers), batch_size=batch_size, pool=self._pool_context
        )


class _AttentionBlock(nn.Module):
    """One pre-norm transformer block: MHA + FFN, substrate-routed projections."""

    q_weight: nn.Parameter
    k_weight: nn.Parameter
    v_weight: nn.Parameter
    o_weight: nn.Parameter
    ffn1_weight: nn.Parameter
    ffn2_weight: nn.Parameter
    ln1: nn.LayerNorm
    ln2: nn.LayerNorm

    def __init__(self, h: int, init_scale: float):
        super().__init__()
        scale = init_scale / DEFAULT_INIT_SCALE
        uniform = 1.0 / h**0.5
        self.q_weight = nn.Parameter(torch.randn(h, h) * uniform)
        self.k_weight = nn.Parameter(torch.randn(h, h) * uniform)
        self.v_weight = nn.Parameter(torch.randn(h, h) * uniform)
        self.o_weight = nn.Parameter(torch.randn(h, h) * uniform)
        ffn_hidden = h * 4
        self.ffn1_weight = nn.Parameter(torch.randn(ffn_hidden, h) * uniform)
        self.ffn2_weight = nn.Parameter(
            torch.randn(h, ffn_hidden) * (1.0 / ffn_hidden) ** 0.5
        )
        if init_scale != DEFAULT_INIT_SCALE:
            for param in self.parameters():
                param.data.mul_(scale)
        self.ln1 = nn.LayerNorm(h)
        self.ln2 = nn.LayerNorm(h)


@geometry_backend("attention")
class AttentionGeometry(nn.Module):
    """Attention topology: multi-head self-attention blocks.

    Implements a stacked transformer-style architecture where each block consists of:
    1. Multi-head self-attention with substrate-routed projections
    2. Feed-forward network (MLP) with substrate-routed projections
    3. Residual connections and layer normalization

    The attention projections (Q, K, V, O) and FFN weights are routed through
    the substrate's forward operator, keeping substrate physics in the loop.
    """

    _blocks: nn.ModuleList
    _input_projection: nn.Linear
    _output_projection: nn.Linear
    _num_heads: int
    _head_dim: int
    _hidden_dim: int
    _dropout: float

    def __init__(self, config: GeometryConfig):
        super().__init__()
        self.config = config
        self._num_heads = config.num_heads
        hidden_dim = config.hidden_dims[0] if config.hidden_dims else config.input_dim

        # Validate attention config (P1 fix for TODO39)
        if hidden_dim % config.num_heads != 0:
            raise ValueError(
                f"AttentionGeometry: hidden_dim ({hidden_dim}) must be divisible by "
                f"num_heads ({config.num_heads})"
            )
        if (
            config.head_dim is not None
            and config.head_dim * config.num_heads != hidden_dim
        ):
            raise ValueError(
                f"AttentionGeometry: head_dim ({config.head_dim}) * num_heads "
                f"({config.num_heads}) = {config.head_dim * config.num_heads} "
                f"must equal hidden_dim ({hidden_dim})"
            )

        self._head_dim = config.head_dim or (hidden_dim // config.num_heads)
        self._hidden_dim = hidden_dim
        self._dropout = config.attention_dropout

        # Input projection to hidden_dim
        self._input_projection = nn.Linear(config.input_dim, self._hidden_dim)
        if config.init_scale != DEFAULT_INIT_SCALE:
            self._input_projection.weight.data.mul_(
                config.init_scale / DEFAULT_INIT_SCALE
            )

        # Build attention blocks
        self._blocks = nn.ModuleList()
        for i in range(config.num_layers):
            block = self._build_attention_block(i, config)
            self._blocks.append(block)

        # Output projection
        self._output_projection = nn.Linear(self._hidden_dim, config.output_dim)
        if config.init_scale != DEFAULT_INIT_SCALE:
            self._output_projection.weight.data.mul_(
                config.init_scale / DEFAULT_INIT_SCALE
            )

        self._set_param_names()

    @property
    def _typed_blocks(self) -> list[_AttentionBlock]:
        return list(self._blocks)  # type: ignore[arg-type]

    def _build_attention_block(
        self, block_idx: int, config: GeometryConfig
    ) -> _AttentionBlock:
        """Build a single attention block with MHA + FFN."""
        block = _AttentionBlock(self._hidden_dim, config.init_scale)
        _set_param_name(block.q_weight, f"block_{block_idx}_q_weight")
        _set_param_name(block.k_weight, f"block_{block_idx}_k_weight")
        _set_param_name(block.v_weight, f"block_{block_idx}_v_weight")
        _set_param_name(block.o_weight, f"block_{block_idx}_o_weight")
        _set_param_name(block.ffn1_weight, f"block_{block_idx}_ffn1_weight")
        _set_param_name(block.ffn2_weight, f"block_{block_idx}_ffn2_weight")
        return block

    def _set_param_names(self) -> None:
        _set_param_name(self._input_projection.weight, "input_proj_weight")
        if self._input_projection.bias is not None:
            _set_param_name(self._input_projection.bias, "input_proj_bias")
        _set_param_name(self._output_projection.weight, "output_proj_weight")
        if self._output_projection.bias is not None:
            _set_param_name(self._output_projection.bias, "output_proj_bias")

    @property
    def params(self) -> dict[str, Tensor]:
        params = {}
        # Input/output projections
        for name, param in self._input_projection.named_parameters():
            params[f"input_proj.{name}"] = param
        for name, param in self._output_projection.named_parameters():
            params[f"output_proj.{name}"] = param
        # Attention blocks
        for i, block in enumerate(self._typed_blocks):
            for key in (
                "q_weight",
                "k_weight",
                "v_weight",
                "o_weight",
                "ffn1_weight",
                "ffn2_weight",
            ):
                params[f"block_{i}_{key}"] = getattr(block, key)
        return params

    def _multi_head_attention(
        self,
        x: Tensor,
        q_weight: Tensor,
        k_weight: Tensor,
        v_weight: Tensor,
        o_weight: Tensor,
        op: Callable[[Tensor, Tensor], Tensor],
    ) -> Tensor:
        """Compute multi-head attention with substrate operator."""
        b, n, h = x.shape
        nh = self._num_heads
        hd = self._head_dim

        # Project to Q, K, V
        q = op(x.reshape(-1, h), q_weight).view(b, n, nh, hd).transpose(1, 2)
        k = op(x.reshape(-1, h), k_weight).view(b, n, nh, hd).transpose(1, 2)
        v = op(x.reshape(-1, h), v_weight).view(b, n, nh, hd).transpose(1, 2)

        # Scaled dot-product attention
        attn_scores = torch.matmul(q, k.transpose(-2, -1)) / (hd**0.5)
        attn_weights = torch.softmax(attn_scores, dim=-1)
        if self._dropout > 0 and self.training:
            attn_weights = torch.nn.functional.dropout(attn_weights, p=self._dropout)

        attn_out = torch.matmul(attn_weights, v)
        attn_out = attn_out.transpose(1, 2).contiguous().view(b, n, h)

        # Output projection
        return op(attn_out.reshape(-1, h), o_weight).view(b, n, h)

    def _ffn(
        self,
        x: Tensor,
        ffn1_weight: Tensor,
        ffn2_weight: Tensor,
        op: Callable[[Tensor, Tensor], Tensor],
    ) -> Tensor:
        """Feed-forward network with substrate operator."""
        b, n, h = x.shape
        # First linear + ReLU
        hidden = torch.relu(op(x.reshape(-1, h), ffn1_weight))
        # Second linear
        out = op(hidden, ffn2_weight).view(b, n, h)
        return out

    def forward(self, x: Tensor, substrate: Substrate | None = None) -> Tensor:
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        op = substrate.get_forward_operator()

        # Flatten input if needed (e.g., [B, C, H, W] -> [B, C*H*W])
        h = x.flatten(1) if x.dim() > 2 else x

        # Input projection
        h = op(h, self._input_projection.weight)
        if self._input_projection.bias is not None:
            h = h + self._input_projection.bias  # ruff: ignore[non-augmented-assignment]
        # Treat flat input as single token: [B, H] -> [B, 1, H]
        h = h.unsqueeze(1) if h.dim() == 2 else h  # [B, 1, H] for single token

        # Pass through attention blocks
        for block in self._typed_blocks:
            # Attention with residual
            residual = h
            h = block.ln1(h)
            attn_out = self._multi_head_attention(
                h,
                block.q_weight,
                block.k_weight,
                block.v_weight,
                block.o_weight,
                op,
            )
            h = residual + attn_out

            # FFN with residual
            residual = h
            h = block.ln2(h)
            ffn_out = self._ffn(h, block.ffn1_weight, block.ffn2_weight, op)
            h = residual + ffn_out

        # Output projection (take first/last token or mean pool)
        h = h.mean(dim=1) if h.dim() == 3 else h  # [B, H]
        out = op(h, self._output_projection.weight)
        if self._output_projection.bias is not None:
            out = out + self._output_projection.bias  # ruff: ignore[non-augmented-assignment]
        return out

    def route(self, activations: Tensor) -> Tensor:
        """Single-step routing through attention blocks (for settling dynamics)."""
        # For route, we use direct matmul instead of substrate operator

        def op(a: Tensor, w: Tensor) -> Tensor:
            return a @ w.T

        h = activations
        if h.dim() == 2:
            h = h.unsqueeze(1)
        for block in self._typed_blocks:
            residual = h
            h = block.ln1(h)
            attn_out = self._multi_head_attention(
                h,
                block.q_weight,
                block.k_weight,
                block.v_weight,
                block.o_weight,
                op,
            )
            h = residual + attn_out

            residual = h
            h = block.ln2(h)
            ffn_out = self._ffn(h, block.ffn1_weight, block.ffn2_weight, op)
            h = residual + ffn_out

        h = h.mean(dim=1) if h.dim() == 3 else h
        out = h @ self._output_projection.weight.T
        if self._output_projection.bias is not None:
            out = out + self._output_projection.bias  # ruff: ignore[non-augmented-assignment]
        return out

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        op = substrate.get_forward_operator()

        # Flatten input if needed (e.g., [B, C, H, W] -> [B, C*H*W])
        h = x.flatten(1) if x.dim() > 2 else x
        h = op(h, self._input_projection.weight)
        if self._input_projection.bias is not None:
            h = h + self._input_projection.bias  # ruff: ignore[non-augmented-assignment]
        h = h.unsqueeze(1) if h.dim() == 2 else h
        acts = [h.squeeze(1) if h.shape[1] == 1 else h]

        for block in self._typed_blocks:
            residual = h
            h = block.ln1(h)
            attn_out = self._multi_head_attention(
                h,
                block.q_weight,
                block.k_weight,
                block.v_weight,
                block.o_weight,
                op,
            )
            h = residual + attn_out
            acts.append(h.mean(dim=1) if h.dim() == 3 else h)

            residual = h
            h = block.ln2(h)
            ffn_out = self._ffn(h, block.ffn1_weight, block.ffn2_weight, op)
            h = residual + ffn_out
            acts.append(h.mean(dim=1) if h.dim() == 3 else h)

        h = h.mean(dim=1) if h.dim() == 3 else h
        out = op(h, self._output_projection.weight)
        if self._output_projection.bias is not None:
            out = out + self._output_projection.bias  # ruff: ignore[non-augmented-assignment]
        acts.append(out)
        return acts

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        for name, param in new_params.items():
            if name.startswith("input_proj."):
                pname = name.replace("input_proj.", "")
                if hasattr(self._input_projection, pname):
                    getattr(self._input_projection, pname).data.copy_(param)
            elif name.startswith("output_proj."):
                pname = name.replace("output_proj.", "")
                if hasattr(self._output_projection, pname):
                    getattr(self._output_projection, pname).data.copy_(param)
            elif name.startswith("block_"):
                parts = name.split("_")
                if len(parts) >= 3:
                    block_idx = int(parts[1])
                    param_name = "_".join(parts[2:])
                    if block_idx < len(self._blocks) and hasattr(
                        self._blocks[block_idx], param_name
                    ):
                        getattr(self._blocks[block_idx], param_name).data.copy_(param)

    def transition_modules(self) -> list[nn.Module]:
        modules: list[nn.Module] = [self._input_projection, self._output_projection]
        for block in self._typed_blocks:
            modules.extend([block.ln1, block.ln2])
        return modules

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for attention geometry.

        All layers use standard per-sample batch dimension [B, features].
        The attention blocks process sequences of length 1 (flattened input),
        so the layout is per-sample.
        """
        layers: list[LayerLayout] = []
        # Input projection
        layers.append(
            LayerLayout(
                name="input_proj",
                batch_mode="sample",
                feature_shape=(self._hidden_dim,),
            )
        )
        # Attention blocks (each block has attention + FFN)
        for i in range(self.config.num_layers):
            layers.append(
                LayerLayout(
                    name=f"block_{i}_attn",
                    batch_mode="sample",
                    feature_shape=(self._hidden_dim,),
                )
            )
            layers.append(
                LayerLayout(
                    name=f"block_{i}_ffn",
                    batch_mode="sample",
                    feature_shape=(self._hidden_dim,),
                )
            )
        # Output projection
        layers.append(
            LayerLayout(
                name="output_proj",
                batch_mode="sample",
                feature_shape=(self.config.output_dim,),
                is_readout=True,
            )
        )
        return ActivationLayout(layers=tuple(layers), batch_size=batch_size)


@geometry_backend("spatial_lattice")
class SpatialLattice3DGeometry(nn.Module):
    """3D Spatial Lattice topology: local connectivity on a 3D grid.

    Implements a neural cube where each site connects to its neighbors within
    a radius. Uses message passing similar to GraphGeometry but with
    structured 3D lattice connectivity. The substrate operator is applied
    for feature transformations at each site.
    """

    _site_weights: nn.ParameterDict
    _site_biases: nn.ParameterDict
    _input_projection: nn.Linear
    _output_projection: nn.Linear
    _lattice_dims: tuple[int, int, int]
    _num_sites: int
    _radius: int
    _neighbors: dict[int, list[int]]  # precomputed neighbor lists

    def __init__(self, config: GeometryConfig):
        super().__init__()
        self.config = config
        self._lattice_dims = config.lattice_dims
        self._radius = config.connectivity_radius
        d, h, w = self._lattice_dims
        self._num_sites = d * h * w

        # Input projection: flatten lattice sites into feature vectors
        first_hidden = (
            config.hidden_dims[0] if config.hidden_dims else config.output_dim
        )
        self._input_projection = nn.Linear(
            config.input_dim, self._num_sites * first_hidden
        )
        if config.init_scale != DEFAULT_INIT_SCALE:
            self._input_projection.weight.data.mul_(
                config.init_scale / DEFAULT_INIT_SCALE
            )

        # Build site-specific weights for each layer
        self._site_weights = nn.ParameterDict()
        self._site_biases = nn.ParameterDict()

        # Number of hidden layers = len(hidden_dims)
        # Each layer transforms per-site features
        num_hidden_layers = len(config.hidden_dims)
        for layer_idx in range(num_hidden_layers):
            c_in = first_hidden if layer_idx == 0 else config.hidden_dims[layer_idx - 1]
            c_out = config.hidden_dims[layer_idx]

            for site in range(self._num_sites):
                weight = nn.Parameter(torch.randn(c_out, c_in) * (1.0 / c_in) ** 0.5)
                if config.init_scale != DEFAULT_INIT_SCALE:
                    weight.data.mul_(config.init_scale / DEFAULT_INIT_SCALE)
                self._site_weights[f"layer_{layer_idx}_site_{site}"] = weight
                bias = nn.Parameter(torch.zeros(c_out))
                self._site_biases[f"layer_{layer_idx}_site_{site}"] = bias

        # Output projection: maps flattened site features to output_dim
        # Always needed when we have multiple sites and want single output vector
        final_features = self._num_sites * config.hidden_dims[-1]
        self._output_projection = nn.Linear(final_features, config.output_dim)
        if config.init_scale != DEFAULT_INIT_SCALE:
            self._output_projection.weight.data.mul_(
                config.init_scale / DEFAULT_INIT_SCALE
            )

        # Precompute neighbor lists for each site
        self._compute_neighbors()

        self._set_param_names()

    def _compute_neighbors(self) -> None:
        """Precompute neighbor indices for each lattice site."""
        d, h, w = self._lattice_dims
        self._neighbors = {}

        for dz in range(d):  # ruff: ignore[too-many-nested-blocks]
            for dy in range(h):
                for dx in range(w):
                    site = (dz * h + dy) * w + dx
                    neighbors = []
                    for ndz in range(
                        max(0, dz - self._radius), min(d, dz + self._radius + 1)
                    ):
                        for ndy in range(
                            max(0, dy - self._radius), min(h, dy + self._radius + 1)
                        ):
                            for ndx in range(
                                max(0, dx - self._radius), min(w, dx + self._radius + 1)
                            ):
                                if ndz == dz and ndy == dy and ndx == dx:
                                    continue
                                nbr = (ndz * h + ndy) * w + ndx
                                neighbors.append(nbr)
                    self._neighbors[site] = neighbors

    def _set_param_names(self) -> None:
        if self._input_projection is not None:
            _set_param_name(self._input_projection.weight, "input_proj_weight")
            if self._input_projection.bias is not None:
                _set_param_name(self._input_projection.bias, "input_proj_bias")
        if self._output_projection is not None:
            _set_param_name(self._output_projection.weight, "output_proj_weight")
            if self._output_projection.bias is not None:
                _set_param_name(self._output_projection.bias, "output_proj_bias")
        for key, weight in self._site_weights.items():
            _set_param_name(weight, f"{key}_weight")
            _set_param_name(self._site_biases[key], f"{key}_bias")

    @property
    def params(self) -> dict[str, Tensor]:
        params = {}
        if self._input_projection is not None:
            for name, param in self._input_projection.named_parameters():
                params[f"input_proj.{name}"] = param
        if self._output_projection is not None:
            for name, param in self._output_projection.named_parameters():
                params[f"output_proj.{name}"] = param
        params.update({f"{k}_weight": v for k, v in self._site_weights.items()})
        params.update({f"{k}_bias": v for k, v in self._site_biases.items()})
        return params

    def _propagate_layer(
        self,
        x: Tensor,  # [B, num_sites, c_in]
        layer_idx: int,
        op: Callable[[Tensor, Tensor], Tensor],
    ) -> Tensor:
        """Apply one layer of site-wise transformations with neighbor aggregation."""
        b, n, c_in = x.shape
        c_out = self._site_weights[f"layer_{layer_idx}_site_0"].shape[0]
        out = torch.zeros(b, n, c_out, device=x.device, dtype=x.dtype)

        for site in range(n):
            # Aggregate neighbors + self
            nbrs = self._neighbors[site]
            if nbrs:
                nbr_acts = x[:, nbrs, :]  # [B, num_nbrs, c_in]
                # Mean aggregation over neighbors
                agg = nbr_acts.mean(dim=1)
            else:
                agg = torch.zeros(b, c_in, device=x.device, dtype=x.dtype)
            # Include self
            agg = agg + x[:, site, :]  # ruff: ignore[non-augmented-assignment]

            # Transform via substrate operator
            weight = self._site_weights[f"layer_{layer_idx}_site_{site}"]
            bias = self._site_biases[f"layer_{layer_idx}_site_{site}"]
            out[:, site, :] = op(agg, weight) + bias
            out[:, site, :] = torch.relu(out[:, site, :])

        return out

    def forward(self, x: Tensor, substrate: Substrate | None = None) -> Tensor:
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        op = substrate.get_forward_operator()

        # Flatten input if needed (e.g., [B, C, H, W] -> [B, C*H*W])
        h = x.flatten(1) if x.dim() > 2 else x

        # Input projection and reshape to [B, num_sites, hidden_dim]
        h = self._input_projection(h)
        h = h.view(h.shape[0], self._num_sites, -1)

        # Pass through lattice layers
        for layer_idx in range(len(self.config.hidden_dims)):
            h = self._propagate_layer(h, layer_idx, op)

        # Flatten and project to output
        h = h.flatten(1)
        h = op(h, self._output_projection.weight)
        if self._output_projection.bias is not None:
            h = h + self._output_projection.bias  # ruff: ignore[non-augmented-assignment]
        return h

    def route(self, activations: Tensor) -> Tensor:
        """Single-step routing through lattice (for settling dynamics)."""
        b, n, c_in = activations.shape
        h = activations

        for layer_idx in range(len(self.config.hidden_dims)):
            c_out = self._site_weights[f"layer_{layer_idx}_site_0"].shape[0]
            out = torch.zeros(b, n, c_out, device=h.device, dtype=h.dtype)

            for site in range(n):
                nbrs = self._neighbors[site]
                if nbrs:
                    nbr_acts = h[:, nbrs, :]
                    agg = nbr_acts.mean(dim=1)
                else:
                    agg = torch.zeros(b, c_in, device=h.device, dtype=h.dtype)
                agg = agg + h[:, site, :]  # ruff: ignore[non-augmented-assignment]

                weight = self._site_weights[f"layer_{layer_idx}_site_{site}"]
                bias = self._site_biases[f"layer_{layer_idx}_site_{site}"]
                out[:, site, :] = agg @ weight.T + bias
                out[:, site, :] = torch.relu(out[:, site, :])

            h = out
            c_in = c_out

        # Flatten and project to output
        h = h.flatten(1)
        h = h @ self._output_projection.weight.T  # ruff: ignore[non-augmented-assignment]
        if self._output_projection.bias is not None:
            h = h + self._output_projection.bias  # ruff: ignore[non-augmented-assignment]
        return h

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        if substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            substrate = DigitalSubstrate()
        op = substrate.get_forward_operator()

        # Flatten input if needed (e.g., [B, C, H, W] -> [B, C*H*W])
        h = x.flatten(1) if x.dim() > 2 else x

        h = self._input_projection(h)
        h = h.view(h.shape[0], self._num_sites, -1)
        acts = [h.flatten(1)]

        for layer_idx in range(len(self.config.hidden_dims)):
            h = self._propagate_layer(h, layer_idx, op)
            acts.append(h.flatten(1))

        h = h.flatten(1)
        h = op(h, self._output_projection.weight)
        if self._output_projection.bias is not None:
            h = h + self._output_projection.bias  # ruff: ignore[non-augmented-assignment]
        acts.append(h)
        return acts

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        for name, param in new_params.items():
            if name.startswith("input_proj."):
                pname = name.replace("input_proj.", "")
                if hasattr(self._input_projection, pname):
                    getattr(self._input_projection, pname).data.copy_(param)
            elif name.startswith("output_proj."):
                pname = name.replace("output_proj.", "")
                if hasattr(self._output_projection, pname):
                    getattr(self._output_projection, pname).data.copy_(param)
            elif name.endswith("_weight") and name.startswith("layer_"):
                key = name[: -len("_weight")]
                if key in self._site_weights:
                    self._site_weights[key].data.copy_(param)
            elif name.endswith("_bias") and name.startswith("layer_"):
                key = name[: -len("_bias")]
                if key in self._site_biases:
                    self._site_biases[key].data.copy_(param)

    def transition_modules(self) -> list[nn.Module]:
        modules = []
        if self._input_projection is not None:
            modules.append(self._input_projection)
        if self._output_projection is not None:
            modules.append(self._output_projection)
        return modules

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for spatial lattice geometry.

        All layers use standard per-sample batch dimension [B, features].
        Each site has its own features, flattened into a single vector per sample.
        """
        d, h, w = self._lattice_dims
        num_sites = d * h * w
        first_hidden = (
            self.config.hidden_dims[0]
            if self.config.hidden_dims
            else self.config.output_dim
        )

        layers: list[LayerLayout] = []
        # Input projection output (flattened sites)
        layers.append(
            LayerLayout(
                name="input_proj",
                batch_mode="sample",
                feature_shape=(num_sites * first_hidden,),
            )
        )
        # Hidden layers (flattened sites)
        for i, c_out in enumerate(self.config.hidden_dims):
            layers.append(
                LayerLayout(
                    name=f"layer_{i}",
                    batch_mode="sample",
                    feature_shape=(num_sites * c_out,),
                )
            )
        # Output projection output (readout)
        layers.append(
            LayerLayout(
                name="output_proj",
                batch_mode="sample",
                feature_shape=(self.config.output_dim,),
                is_readout=True,
            )
        )
        return ActivationLayout(layers=tuple(layers), batch_size=batch_size)


@geometry_backend("nca")
class NcaGeometry(nn.Module):
    """Neural cellular automaton: one shared cell MLP on a 2D grid (G-axis).

    The W8.1 reference recipe (TODO.ntm_nca.md §11.4-§11.5): each cell
    perceives the 3x3 neighborhood of every state channel (plus an
    optional per-cell label grid) and a shared MLP emits a tanh-bounded
    state delta (``|delta| <= delta_scale``) applied under a stochastic
    per-cell mask — unbounded additive state (no clamp; a clamp at ANY
    ceiling is a saturation attractor, §11.3). The rollout is a sequence
    of ``step`` calls; credit is per-step state-space MSE with the state
    DETACHED between steps (zero-history local) or BPTT through the
    full unrolled graph. Because the weights are shared, the per-site
    pseudo-gradients from all cells are summed into one update — the
    update rules (EuclideanUpdate / RiemannianOrthogonalUpdate) see a
    single matrix per weight, matching the "weight"-substring contract
    in ``apply_pseudo_gradients``.
    """

    _cell_hidden: nn.Linear
    _cell_delta: nn.Linear
    _readout: nn.Linear | None

    def __init__(self, config: GeometryConfig):
        super().__init__()
        self.config = config
        hidden = config.hidden_dims[0] if config.hidden_dims else 32
        in_dim = config.input_dim * 9 + config.label_channels
        self._cell_hidden = nn.Linear(in_dim, hidden)
        # Delta output channels = state channels (input_dim)
        self._cell_delta = nn.Linear(hidden, config.input_dim)
        # Readout layer for classification: projects flattened state to output_dim
        state_size = config.input_dim * config.grid_hw[0] * config.grid_hw[1]
        if config.output_dim != state_size:
            self._readout = nn.Linear(state_size, config.output_dim)
            nn.init.normal_(self._readout.weight, std=state_size**-0.5)
            nn.init.zeros_(self._readout.bias)
        else:
            self._readout = None
        # Probe-calibrated init (w8_nca_local `_params`): fan-in-scaled
        # randn weights, zero biases — the small-delta tanh regime the
        # W8.1 distill recipe was validated in.
        nn.init.normal_(self._cell_hidden.weight, std=in_dim**-0.5)
        nn.init.normal_(self._cell_delta.weight, std=hidden**-0.5)
        nn.init.zeros_(self._cell_hidden.bias)
        nn.init.zeros_(self._cell_delta.bias)
        self._set_param_names()

    def _set_param_names(self) -> None:
        _set_param_name(self._cell_hidden.weight, "cell_hidden_weight")
        if self._cell_hidden.bias is not None:
            _set_param_name(self._cell_hidden.bias, "cell_hidden_bias")
        _set_param_name(self._cell_delta.weight, "cell_delta_weight")
        if self._cell_delta.bias is not None:
            _set_param_name(self._cell_delta.bias, "cell_delta_bias")
        if self._readout is not None:
            _set_param_name(self._readout.weight, "readout_weight")
            _set_param_name(self._readout.bias, "readout_bias")

    @property
    def params(self) -> dict[str, Tensor]:
        params = {
            "cell_hidden_weight": self._cell_hidden.weight,
            "cell_hidden_bias": self._cell_hidden.bias,
            "cell_delta_weight": self._cell_delta.weight,
            "cell_delta_bias": self._cell_delta.bias,
        }
        if self._readout is not None:
            params["readout_weight"] = self._readout.weight
            params["readout_bias"] = self._readout.bias
        return params

    def perceive(self, states: Tensor, labels: Tensor | None = None) -> Tensor:
        """(B, C, H, W) states (+ optional (B, L, H, W) labels) -> (B*H*W, C*9+L)."""
        b, _c, h, w = states.shape
        pad = nn.functional.pad(states, (1, 1, 1, 1))
        nb = torch.cat(
            [pad[:, :, y : y + h, x : x + w] for y in range(3) for x in range(3)],
            dim=1,
        )
        if labels is not None and self.config.label_channels > 0:
            nb = torch.cat([nb, labels[:, : self.config.label_channels]], dim=1)
        return nb.permute(0, 2, 3, 1).reshape(b * h * w, -1)

    def _delta(
        self, states: Tensor, labels: Tensor | None, substrate: Substrate | None = None
    ) -> Tensor:
        return self._delta_flat(self.perceive(states, labels), substrate)

    def _apply_delta(
        self, states: Tensor, delta_flat: Tensor, mask: Tensor | None
    ) -> Tensor:
        """Apply per-cell deltas under the update mask (one CA update)."""
        # rows are (B*H*W, C) in (b, h, w) order -> (B, C, H, W)
        delta = delta_flat.view(*states.shape[:1], *states.shape[-2:], -1).permute(
            0, 3, 1, 2
        )
        m = (
            mask
            if mask is not None
            else (
                torch.rand(states.shape[0], *states.shape[-2:], device=states.device)
                < self.config.mask_prob
            ).to(states.dtype)
        )
        return states + delta * m.reshape(-1, 1, *states.shape[-2:])

    def step(
        self,
        states: Tensor,
        labels: Tensor | None = None,
        mask: Tensor | None = None,
        substrate: Substrate | None = None,
    ) -> Tensor:
        """One CA update: states += mask * delta(states).

        Args:
            states: (B, C, H, W) state grid
            labels: Optional (B, L, H, W) per-cell label grid
            mask: Optional (B, H, W) update mask; sampled at ``mask_prob``
                when absent (functional damping, §11.4)
            substrate: Optional substrate; both cell MLP layers run through
                its forward operator, so off ``digital`` the cell physics
                changes the state delta (TODO90 B10)
        """
        if states.dim() != 4 or states.shape[-2:] != tuple(self.config.grid_hw):
            raise ValueError(
                f"NcaGeometry expects states (B, C, {self.config.grid_hw[0]}, "
                f"{self.config.grid_hw[1]}), got {tuple(states.shape)}"
            )
        delta = self._delta(states, labels, substrate)
        return self._apply_delta(states, delta, mask)

    def rollout(
        self,
        states: Tensor,
        steps: int,
        labels: Tensor | None = None,
        grad: bool = False,
        substrate: Substrate | None = None,
    ) -> Tensor:
        """Run ``steps`` CA updates from ``states`` (autograd optional)."""
        ctx = torch.enable_grad() if grad else torch.no_grad()
        with ctx:
            for _ in range(steps):
                states = self.step(states, labels, substrate=substrate)
        return states

    def distill_init(
        self,
        target_states: Tensor,
        labels: Tensor | None = None,
        seed_states: Tensor | None = None,
        n_mixes: int = 10,
        steps: int = 1500,
        lr: float = 1e-2,
    ) -> float:
        """Supervised distillation of the ideal proportional controller
        ``delta* = clamp(target - state, +/- delta_scale)`` into the cell
        MLP (§11.4: BPTT-from-scratch cannot find a stable growth field
        from a seed; the distilled field has the target as an exact fixed
        point). ``seed_states`` optionally anchors the mixture at the
        rollout's initial condition. Returns the final distillation MSE."""
        target = target_states.detach()
        xs, ys = [], []
        for _ in range(n_mixes):
            m1 = torch.rand(()).item()
            m3 = torch.rand(()).item()
            st = (
                m1 * target
                + (1 - m1) * m3 * torch.rand_like(target) * 0.5
                + (1 - m1) * (1 - m3) * seed_states.detach()
                if seed_states is not None
                else m1 * target + (1 - m1) * m3 * torch.rand_like(target) * 0.5
            )
            xs.append(st)
            ys.append(
                (target - st).clamp(-self.config.delta_scale, self.config.delta_scale)
            )
        # Pin the exact fixed point (and the seed) so the distilled field
        # has ZERO output at the target — the growth-and-hold guarantee.
        xs.append(target)
        ys.append(torch.zeros_like(target))
        if seed_states is not None:
            xs.append(seed_states.detach())
            ys.append(
                (target - seed_states.detach()).clamp(
                    -self.config.delta_scale, self.config.delta_scale
                )
            )
        labels_mix = None
        if labels is not None:
            n_extra = 1 + (seed_states is not None)
            labels_mix = torch.cat([labels] * (n_mixes + n_extra))
        x = self.perceive(torch.cat(xs), labels_mix)
        y = torch.cat(ys).permute(0, 2, 3, 1).reshape(-1, self.config.output_dim)
        opt = torch.optim.Adam(self.parameters(), lr=lr)
        loss = torch.zeros(())
        for _ in range(steps):
            loss = (self._delta_flat(x) - y).pow(2).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
        return float(loss.detach())

    def _delta_flat(self, x: Tensor, substrate: Substrate | None = None) -> Tensor:
        h = torch.relu(_substrate_linear(x, self._cell_hidden, substrate))
        delta = _substrate_linear(h, self._cell_delta, substrate)
        return self.config.delta_scale * torch.tanh(delta)

    def _reshape_to_grid(self, x: Tensor) -> tuple[Tensor, bool]:
        """Reshape flattened input to (B, C, H, W) grid if needed.

        Returns:
            (reshaped_tensor, was_flattened)
        """
        if x.dim() == 2:
            b, f = x.shape
            c = self.config.input_dim  # channels
            h, w = self.config.grid_hw
            expected = c * h * w
            if f == expected:
                return x.view(b, c, h, w), True
            # If dimensions don't match, try to project or pad
            # For now, raise a clear error
            raise ValueError(
                f"NcaGeometry: flattened input has {f} features, "
                f"but grid requires {expected} (C={c}, H={h}, W={w})"
            )
        return x, False

    def _reshape_from_grid(self, x: Tensor, was_flattened: bool) -> Tensor:
        """Reshape grid output back to flattened if input was flattened."""
        if was_flattened and x.dim() == 4:
            return x.flatten(1)
        return x

    def _apply_readout(
        self, state_grid: Tensor, substrate: Substrate | None = None
    ) -> Tensor:
        """Apply readout layer to flattened state grid through the substrate."""
        if self._readout is not None:
            flat = state_grid.flatten(1)
            return _substrate_linear(flat, self._readout, substrate)
        return state_grid.flatten(1)

    def forward(self, x: Tensor, substrate: Substrate | None = None) -> Tensor:
        x_grid, was_flat = self._reshape_to_grid(x)
        state_grid = self.step(x_grid, substrate=substrate)
        # Return state grid for settling dynamics and primitives tests
        return self._reshape_from_grid(state_grid, was_flat)

    def route(self, activations: Tensor, substrate: Substrate | None = None) -> Tensor:
        act_grid, was_flat = self._reshape_to_grid(activations)
        out = self.step(act_grid, substrate=substrate)
        # Route returns state grid for settling dynamics
        return self._reshape_from_grid(out, was_flat)

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        own = self.params
        for name, param in new_params.items():
            if name in own:
                own[name].data.copy_(param)

    def transition_modules(self) -> list[nn.Module]:
        modules: list[nn.Module] = [self._cell_hidden, self._cell_delta]
        if self._readout is not None:
            modules.append(self._readout)
        return modules

    def cell_readout_shape(self) -> tuple[int, int]:
        """``(channels, cells per sample)`` the readout consumes.

        The readout is sample-mode over the flattened post-step grid, so a
        credit that folds its error back to cells needs the split. Declared
        here rather than inferred from act shapes.
        """
        h, w = self.config.grid_hw
        return self.config.input_dim, h * w

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for NCA geometry.

        The first three layers use cell-mode batch [B*H*W, features] because
        NCA processes each cell independently. The flattened state and the
        readout use sample-mode batch as they span the whole grid.
        """
        h, w = self.config.grid_hw
        c = self.config.input_dim
        hidden = self.config.hidden_dims[0] if self.config.hidden_dims else 32
        in_dim = c * 9 + self.config.label_channels

        layers: list[LayerLayout] = []
        # Perceived (per cell: 3x3 neighborhood)
        layers.append(
            LayerLayout(
                name="perceived",
                batch_mode="cell",
                feature_shape=(in_dim,),
            )
        )
        # Hidden layer (per cell)
        layers.append(
            LayerLayout(
                name="hidden",
                batch_mode="cell",
                feature_shape=(hidden,),
            )
        )
        # Delta (per cell, output channels = state channels)
        layers.append(
            LayerLayout(
                name="delta",
                batch_mode="cell",
                feature_shape=(c,),
            )
        )
        # Post-step state (per sample, flattened grid) — the readout's input
        layers.append(
            LayerLayout(
                name="state",
                batch_mode="sample",
                feature_shape=(c * h * w,),
            )
        )
        # Readout/logits (per sample, flattened grid)
        layers.append(
            LayerLayout(
                name="output",
                batch_mode="sample",
                feature_shape=(self.config.output_dim,),
                is_readout=True,
            )
        )
        return ActivationLayout(
            layers=tuple(layers),
            batch_size=batch_size,
            spatial_dims=(h, w),
        )

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        x_grid, _ = self._reshape_to_grid(x)
        perceived = self.perceive(x_grid)
        acts = [perceived]
        hidden = torch.relu(_substrate_linear(perceived, self._cell_hidden, substrate))
        acts.append(hidden)
        delta = self._delta_flat(perceived, substrate)
        acts.append(delta)
        # The readout consumes the flattened post-step state, so that state is
        # the act the readout weight is credited against. Without it the act
        # chain skips the weight's input (the FA/credit width contract).
        state_grid = self._apply_delta(x_grid, delta, None)
        acts.append(state_grid.flatten(1))
        acts.append(self._apply_readout(state_grid, substrate))
        return acts


@geometry_backend("ntm")
class NtmGeometry(nn.Module):
    """Neural Turing machine: LSTM controller + content-addressed external
    memory (G-axis; TODO.ntm_nca.md W8.5, r6 recipe).

    One step: the controller consumes ``[input; previous read]`` and emits
    logits plus read/write keys, add and erase vectors; the read address is
    ``softmax(beta * cos(mem, k_r))`` (retrievable content must be
    non-negative — signed content is unretrievable by cosine softmax,
    §11.10) and the write is erase-then-add weighted by the write address.
    Memory initializes to static per-slot identity embeddings (cold-start
    addressing impossibility: with ~0 init all writes land on ONE slot).

    Credit seam: ``step`` accepts already-detached ``state``/``mem`` — the
    zero-history local recipe (per-step losses, no tensor crosses the
    timestep boundary) is a loop of detached ``step`` calls; BPTT is
    ``episode(..., grad=True)`` through the full unrolled graph.
    """

    _controller: nn.LSTM
    _read_key: nn.Linear
    _write_key: nn.Linear
    _add: nn.Linear
    _erase: nn.Linear
    _out: nn.Linear

    def __init__(self, config: GeometryConfig):
        super().__init__()
        self.config = config
        hidden = config.hidden_dims[0] if config.hidden_dims else 32
        self._controller = nn.LSTM(config.input_dim + config.mem_width, hidden)
        self._read_key = nn.Linear(hidden, config.mem_width)
        self._write_key = nn.Linear(hidden, config.mem_width)
        self._add = nn.Linear(hidden, config.mem_width)
        self._erase = nn.Linear(hidden, config.mem_width)
        self._out = nn.Linear(hidden + config.mem_width, config.output_dim)
        self._beta = nn.Parameter(torch.tensor(config.beta_init))
        # Register stateful buffers so .to(device) moves them
        self.register_buffer("_state_h", torch.empty(0), persistent=False)
        self.register_buffer("_state_c", torch.empty(0), persistent=False)
        self.register_buffer("_mem", torch.empty(0), persistent=False)
        self.register_buffer("_read", torch.empty(0), persistent=False)
        self._set_param_names()

    def _reset_buffers(self) -> None:
        """Clear the stateful buffers used by forward()."""
        # Reset to empty tensors on the same device as _beta
        device = self._beta.device
        self._state_h = torch.empty(0, device=device)
        self._state_c = torch.empty(0, device=device)
        self._mem = torch.empty(0, device=device)
        self._read = torch.empty(0, device=device)

    def _set_param_names(self) -> None:
        # nn.LSTM weight attributes are typed Tensor | Module in stubs
        w_ih = cast("Tensor", self._controller.weight_ih_l0)
        w_hh = cast("Tensor", self._controller.weight_hh_l0)
        _set_param_name(w_ih, "controller_weight_ih_l0")
        _set_param_name(w_hh, "controller_weight_hh_l0")
        if self._controller.bias_ih_l0 is not None:
            _set_param_name(
                cast("Tensor", self._controller.bias_ih_l0), "controller_bias_ih_l0"
            )
        if self._controller.bias_hh_l0 is not None:
            _set_param_name(
                cast("Tensor", self._controller.bias_hh_l0), "controller_bias_hh_l0"
            )
        for mod, name in (
            (self._read_key, "read_key"),
            (self._write_key, "write_key"),
            (self._add, "add"),
            (self._erase, "erase"),
            (self._out, "out"),
        ):
            _set_param_name(mod.weight, f"{name}_weight")
            if mod.bias is not None:
                _set_param_name(mod.bias, f"{name}_bias")

    @property
    def params(self) -> dict[str, Tensor]:
        return {
            "controller_weight_ih_l0": cast("Tensor", self._controller.weight_ih_l0),
            "controller_weight_hh_l0": cast("Tensor", self._controller.weight_hh_l0),
            "controller_bias_ih_l0": cast("Tensor", self._controller.bias_ih_l0),
            "controller_bias_hh_l0": cast("Tensor", self._controller.bias_hh_l0),
            "read_key_weight": self._read_key.weight,
            "read_key_bias": self._read_key.bias,
            "write_key_weight": self._write_key.weight,
            "write_key_bias": self._write_key.bias,
            "add_weight": self._add.weight,
            "add_bias": self._add.bias,
            "erase_weight": self._erase.weight,
            "erase_bias": self._erase.bias,
            "out_weight": self._out.weight,
            "out_bias": self._out.bias,
            "beta": self._beta,
        }

    def init_mem(self, batch: int) -> Tensor:
        """Static per-slot identity embeddings (r6 cold-start fix, Q4
        collision fix): with ``mem_slots <= mem_width`` slot ``s`` carries
        0.5 on channel ``s`` — exact one-hot identities; with more slots
        than width the folded ``s % mem_width`` embeddings COLLIDE (slots
        s and s+mem_width tie cos=1.0 and split every read — the §11.14
        decode-precision defect), so distinct fixed-seed unit vectors are
        used instead. Position is retrievable before any write; erase+add
        overwrites it."""
        slots, width = self.config.mem_slots, self.config.mem_width
        device = self._beta.device
        if slots <= width:
            base = torch.zeros(slots, width, device=device)
            base[
                torch.arange(slots, device=device), torch.arange(slots, device=device)
            ] = 0.5
        else:
            g = torch.Generator().manual_seed(0)
            base = torch.randn(slots, width, generator=g).to(device)
            base = 0.5 * base / base.norm(dim=-1, keepdim=True)
        return base.unsqueeze(0).expand(batch, slots, width)

    def init_state(self, batch: int) -> tuple[Tensor, Tensor]:
        device = self._beta.device
        return (
            torch.zeros(1, batch, self._controller.hidden_size, device=device),
            torch.zeros(1, batch, self._controller.hidden_size, device=device),
        )

    def _address(self, mem: Tensor, key: Tensor) -> Tensor:
        cos = nn.functional.cosine_similarity(
            mem, key.unsqueeze(1).expand_as(mem), dim=-1
        )
        return torch.softmax(self._beta * cos, dim=-1)

    def step(
        self,
        x: Tensor,
        state: tuple[Tensor, Tensor] | None = None,
        mem: Tensor | None = None,
        prev_read: Tensor | None = None,
    ) -> tuple[Tensor, Tensor, Tensor, Tensor, Tensor, tuple[Tensor, Tensor]]:
        """One NTM timestep.

        Args:
            x: (B, input_dim) controller input for this step
            state: Optional (h, c) LSTM state (zeros when absent)
            mem: Optional (B, slots, width) memory (slot embeddings when
                absent)
            prev_read: Optional (B, mem_width) read vector from the
                previous step (zeros when absent) — concatenated to ``x``
                as the controller input, per the r6 recipe

        Returns:
            (logits, read, mem_next, a_w, a_r, state_next)
        """
        if x.dim() != 2 or x.shape[-1] != self.config.input_dim:
            raise ValueError(
                f"NtmGeometry expects x (B, {self.config.input_dim}), "
                f"got {tuple(x.shape)}"
            )
        if state is None:
            state = self.init_state(x.shape[0])
        if mem is None:
            mem = self.init_mem(x.shape[0])
        if prev_read is None:
            prev_read = torch.zeros(
                x.shape[0], self.config.mem_width, device=x.device, dtype=x.dtype
            )
        h_c, state_next = self._controller(
            torch.cat([x, prev_read], dim=-1).unsqueeze(0), state
        )
        h = h_c.squeeze(0)
        a_r = self._address(mem, self._read_key(h))
        read = torch.einsum("bs,bsw->bw", a_r, mem)
        a_w = self._address(mem, self._write_key(h))
        add_v = torch.tanh(self._add(h))
        erase_v = torch.sigmoid(self._erase(h))
        mem_next = mem * (1 - a_w.unsqueeze(2) * erase_v.unsqueeze(1)) + (
            a_w.unsqueeze(2) * add_v.unsqueeze(1)
        )
        logits = self._out(torch.cat([h, read], dim=-1))
        return logits, read, mem_next, a_w, a_r, state_next

    def episode(
        self,
        inputs: Tensor,
        state: tuple[Tensor, Tensor] | None = None,
        mem: Tensor | None = None,
        grad: bool = False,
    ) -> tuple[Tensor, Tensor]:
        """Run a full sequence (B, T, input_dim) of controller+memory steps.

        Returns (logits (B, T, output_dim), final mem). With ``grad=True``
        the whole graph is retained (BPTT); each step's memory input is the
        previous step's ``mem_next`` — detach between steps for the
        zero-history local regime.
        """
        cur_mem = mem if mem is not None else self.init_mem(inputs.shape[0])
        cur_read: Tensor | None = None
        ctx = torch.enable_grad() if grad else torch.no_grad()
        with ctx:
            logits_list = []
            for t in range(inputs.shape[1]):
                logits, cur_read, cur_mem, _a_w, _a_r, state = self.step(
                    inputs[:, t], state, cur_mem, cur_read
                )
                logits_list.append(logits)
        return torch.stack(logits_list, dim=1), cur_mem

    def reset(self, batch: int) -> None:
        """Clear the stateful convenience buffers used by ``forward``."""
        self._reset_buffers()

    def forward(self, x: Tensor, substrate: Substrate | None = None) -> Tensor:
        # Handle sequence input (B, T, input_dim) directly via episode
        if x.dim() == 3 and x.shape[-1] == self.config.input_dim:
            logits, _mem = self.episode(x)
            return logits
        # Flatten input if needed (e.g., [B, C, H, W] -> [B, C*H*W])
        if x.dim() > 2:
            x = x.flatten(1)
        if x.dim() == 2:
            # Check if buffers need reinitialization (batch size changed)
            if self._state_h.numel() == 0 or self._state_h.shape[1] != x.shape[0]:
                self._state_h, self._state_c = self.init_state(x.shape[0])
                self._mem = self.init_mem(x.shape[0])
                self._read = torch.zeros(
                    x.shape[0], self.config.mem_width, device=x.device, dtype=x.dtype
                )
            prev_read = self._read if self._read.numel() > 0 else None
            (
                logits,
                self._read,
                self._mem,
                _a_w,
                _a_r,
                (self._state_h, self._state_c),
            ) = self.step(x, (self._state_h, self._state_c), self._mem, prev_read)
            return logits
        logits, _mem = self.episode(x)
        return logits

    def route(self, activations: Tensor) -> Tensor:
        return self.forward(activations)

    def update_params(self, new_params: dict[str, Tensor]) -> None:
        own = self.params
        for name, param in new_params.items():
            if name in own:
                own[name].data.copy_(param)

    def transition_modules(self) -> list[nn.Module]:
        return [
            self._controller,
            self._read_key,
            self._write_key,
            self._add,
            self._erase,
            self._out,
        ]

    def activation_layout(self, batch_size: int) -> ActivationLayout:
        """Return the activation layout for NTM geometry.

        All layers use standard per-sample batch dimension [B, features].
        """
        layers: list[LayerLayout] = []
        # Input (controller input: input_dim + mem_width)
        layers.append(
            LayerLayout(
                name="controller_input",
                batch_mode="sample",
                feature_shape=(self.config.input_dim + self.config.mem_width,),
            )
        )
        # Controller hidden state
        hidden = self.config.hidden_dims[0] if self.config.hidden_dims else 32
        layers.append(
            LayerLayout(
                name="controller_hidden",
                batch_mode="sample",
                feature_shape=(hidden,),
            )
        )
        # Read vector
        layers.append(
            LayerLayout(
                name="read",
                batch_mode="sample",
                feature_shape=(self.config.mem_width,),
            )
        )
        # Output logits
        layers.append(
            LayerLayout(
                name="output",
                batch_mode="sample",
                feature_shape=(self.config.output_dim,),
                is_readout=True,
            )
        )
        return ActivationLayout(layers=tuple(layers), batch_size=batch_size)

    def forward_with_intermediates(
        self, x: Tensor, substrate: Substrate | None = None, *args, **kwargs
    ) -> list[Tensor]:
        # Flatten input if needed (e.g., [B, C, H, W] -> [B, C*H*W])
        if x.dim() > 2:
            x = x.flatten(1)
        if x.dim() != 2:
            raise ValueError(
                "forward_with_intermediates expects one (B, input_dim) step"
            )
        # Use registered buffers _state_h, _state_c (not _state)
        if self._state_h.numel() == 0 or self._state_h.shape[1] != x.shape[0]:
            state = self.init_state(x.shape[0])
        else:
            state = (self._state_h, self._state_c)
        mem = self._mem if self._mem.numel() > 0 else self.init_mem(x.shape[0])
        read = self._read if self._read.numel() > 0 else None
        h_c, _state_next = self._controller(
            torch.cat(
                [
                    x,
                    read
                    if read is not None
                    else torch.zeros(
                        x.shape[0],
                        self.config.mem_width,
                        device=x.device,
                        dtype=x.dtype,
                    ),
                ],
                dim=-1,
            ).unsqueeze(0),
            state,
        )
        h = h_c.squeeze(0)
        a_r = self._address(mem, self._read_key(h))
        read = torch.einsum("bs,bsw->bw", a_r, mem)
        return [x, h, read, self._out(torch.cat([h, read], dim=-1))]


def geometry_from_config(config: GeometryConfig) -> Geometry:
    """Instantiate the geometry implementation named by ``config.topology_type``."""
    return _GEOMETRY_REGISTRY.build(config.topology_type.lower(), config)
