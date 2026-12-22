"""System Composition: 6-D Ontology (S ⊗ G ⊗ D ⊗ M ⊗ C ⊗ U)."""

from __future__ import annotations

import logging
import warnings
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import (
    TYPE_CHECKING,
    Final,
    Protocol,
    Self,
    TypeVar,
    cast,
    runtime_checkable,
)

import torch
from torch import Tensor, nn

from computronium.core.exceptions import StructuralVoidError
from computronium.ontology.credit import (
    CreditAssignment,
    CreditAssignmentConfig,
    GradientCredit,
)
from computronium.ontology.dynamics import (
    InstantaneousDynamics,
    StateDynamics,
    StateDynamicsConfig,
)
from computronium.ontology.geometry import (
    FeedforwardGeometry,
    Geometry,
    GeometryConfig,
    geometry_init_gains,
)
from computronium.ontology.substrate import (
    SPARSITY_DOMAIN,
    AnalogSubstrate,
    DigitalSubstrate,
    MemristiveSubstrate,
    NeuromorphicSubstrate,
    OpticalSubstrate,
    QuantumSubstrate,
    Substrate,
    SubstrateConfig,
)
from computronium.ontology.update import (
    EuclideanUpdate,
    ParameterUpdate,
    ParameterUpdateConfig,
)
from computronium.state import PlasticityConfig

#: The declared void rules the cell path refuses too (TODO128 R3).
#:
#: The constraint registry is the one home for a structural refusal; these
#: are the rules a measurement corroborated. The sweep corroborated the
#: three credit rules (measured 2026-12-09 on ``sweep128b``: 165, 45 and 27
#: rows, no ``ok``); the stored rows corroborated the three inert-axis
#: rules (the substrate, projector and goodness measurements cited on each
#: rule), the routing random-projection measurement (TODO143) added the
#: gated-mixture rule, and the stored digits/mnist/split_mnist/xor rows
#: showed the pc_alm credit at chance under other dynamics (TODO143). A
#: rule the measurements contradict is *not* adopted here: it is a semantics
#: question for its own round, and the drift census keeps it counted.
_ADOPTED_DECLARED_RULES: Final[frozenset[str]] = frozenset({
    "readout_replacing_plasticity_gradient_credit",
    "surrogate_credit_requires_routing_geometry",
    "sequence_credit_requires_recurrent_geometry",
    "local_goodness_energy_minimization",
    "random_projections_layered_geometry",
    "ntm_substrate_inert",
    "diffusion_dynamics_credit",
    "routing_geometry_random_projections",
    "pc_alm_credit_dynamics",
    "estimator_credit_requires_instantaneous_dynamics",
    "settle_aware_credit_requires_settling_dynamics",
    "diffusion_estimator_credit_requires_diffusion_dynamics",
})

# Declared structural voids: credits that assume sample-mode activations cannot
# run on an NCA geometry's cell-mode activations [B*H*W, C] with instantaneous
# dynamics. This tuple is the one source: ``SystemConfig.validate`` refuses
# these coordinates and the constraint registry projects the same names into
# its rows (TODO90 B9). Adding a credit here changes both at once.
NCA_CELL_MODE_CREDITS: Final[tuple[str, ...]] = ("homeostatic", "pc_alm")

# Geometries with no layer stack for the settle kernel to iterate, so every
# settling dynamic is refused at compose time ("Energy-based settling requires
# a layered geometry", measured 2026-11-13 TODO91 S6). This set is the one
# source: ``SystemConfig.validate`` refuses these coordinates and the
# constraint registry projects the same names into its rows. ``graph`` is
# deliberately absent — measured, graph + energy_minimization settles.
# ``routing`` joins them: a hard top-k selection is a discrete mixture, not
# a layer the settle math can iterate.
NONLAYERED_GEOMETRIES: Final[frozenset[str]] = frozenset({
    "attention",
    "spatial_lattice",
    "nca",
    "ntm",
    "tile",
    "tile_mesh",
    "conv",
    "causal_transformer",
    "routing",
})

# Dynamics that need a layer stack to settle.
SETTLING_DYNAMICS: Final[frozenset[str]] = frozenset({
    "energy_minimization",
    "predictive_settling",
    "error_predictive_coding",
    "pc_alm",
    "diffusion",
    "spike_integration",
    "lazy",
})

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Iterator

    from computronium.acceleration.kernel_backend import KernelBackend

logger = logging.getLogger(__name__)

# ============================================================
# SystemState: Mutable state for 5-D pipeline
# ============================================================


@dataclass(frozen=False, slots=True)
class SystemState:
    """Mutable state carried through the 5-layer pipeline.

    This is the single state object threaded through Substrate → Geometry
    → StateDynamics → CreditAssignment → ParameterUpdate. Each layer reads
    and writes a defined subset of fields.

    Attributes:
        x: Input batch
        y: Target batch
        activations: Current layer activations (list for multi-layer, tensor for single)
        free_state: Settled free-phase state
        nudged_state: Settled nudged-phase state
        pseudo_gradients: Computed pseudo-gradients per layer
        energy: Current energy value
        loss: Current loss value
        metrics: Accumulated metrics dict
        spike_counts: Per-step per-neuron spike counts (for spiking dynamics)
        spike_rasters: Per-layer per-step spike rasters [layer][step] = [batch, neurons]
            (for timing-asymmetric STDP credit assignment)
        dual_vars: Dual variables (Lagrange multipliers) per layer for PC-ALM
            dynamics. List of tensors [B, D_l] matching layer structure.
        graph_kwargs: Batched-graph forward inputs (``edge_index``, ``batch``)
            the pipeline stamped on settled states, for credits that re-run
            the geometry forward (estimator credits, TODO136 F11).
    """

    x: Tensor | None = None
    y: Tensor | None = None
    activations: list[Tensor] | Tensor | None = None
    free_state: list[Tensor] | Tensor | None = None
    nudged_state: list[Tensor] | Tensor | None = None
    pseudo_gradients: list[Tensor] | None = None
    energy: Tensor | float | None = None
    loss: Tensor | float | None = None
    metrics: dict[str, float] = None  # type: ignore[assignment]
    spike_counts: list[Tensor] | None = None
    spike_rasters: list[list[Tensor]] | None = None
    dual_vars: list[Tensor] | None = None
    graph_kwargs: dict[str, Tensor] | None = None

    def __post_init__(self):
        if self.metrics is None:
            self.metrics = {}


# ============================================================
# Phase enum (re-exported for convenience)
# ============================================================


Phase = StrEnum(
    "Phase",
    {
        "FREE": "free",
        "NUDGED": "nudged",
    },
)


# ============================================================
# System Protocol: The 5-Layer Tensor Product
# ============================================================


def detach_geometry_state(geometry: object) -> None:
    """Truncate the autograd graph a geometry's buffers carry between steps.

    A geometry with persistent buffers (the NTM's memory and controller state)
    stores the previous step's graph in them. A training loop that backs up
    once per environment step frees that graph, so the next backward fails;
    the loop calls this at its step boundary, as truncated BPTT does.
    Parameters are never touched.
    """
    from torch import nn

    if isinstance(geometry, nn.Module):
        for module in geometry.modules():
            for name, buffer in tuple(module.named_buffers(recurse=False)):
                if buffer.grad_fn is not None:
                    # Replace the buffer: a view's autograd metadata survives
                    # ``detach_`` and a ``.data`` assignment, so only a new
                    # tensor detaches it (the LSTM state is a squeeze).
                    setattr(module, name, buffer.detach())


TS = TypeVar("TS", bound=Substrate)
TG = TypeVar("TG", bound=Geometry)
TD = TypeVar("TD", bound=StateDynamics)
TC = TypeVar("TC", bound=CreditAssignment)
TU = TypeVar("TU", bound=ParameterUpdate)


@runtime_checkable
class System(Protocol[TS, TG, TD, TC, TU]):
    """Composable computronium system: S ⊗ G ⊗ D ⊗ C ⊗ U.

    The tensor product of five orthogonal primitives. Every model in the
    zoo is a coordinate in this 5-D space. The System orchestrates the
    strict pipeline:

        Substrate.forward_op → Geometry.route → StateDynamics.settle
        → CreditAssignment.compute_pseudo_gradient → ParameterUpdate.step

    Type parameters ensure only valid compositions compile:
    - SpikingDynamics requires STDP CreditAssignment
    - EnergyMinimization requires ThermodynamicContrast
    - TileMesh Geometry requires Tile-aware StateDynamics
    """

    substrate: TS
    geometry: TG
    dynamics: TD
    credit: TC
    update: TU
    _kernel_backend: KernelBackend | None
    # The task's declared loss (``DomainTask.compute_loss``), or ``None`` for
    # the cross-entropy fallback. Declared where the task and the system meet
    # (composition), never inferred from the output width.
    loss_fn: Callable[[Tensor, Tensor], Tensor] | None

    def train_step(self, x: Tensor, y: Tensor, **graph_kwargs) -> dict[str, float]:
        """Execute one training step through the family-neutral pipeline.

        Extra keyword arguments (e.g., edge_index, batch for graph classification)
        are forwarded to geometry.forward and dynamics.settle.
        """
        from computronium.core.pipeline import run_train_step

        return run_train_step(
            self.substrate,
            self.geometry,
            self.dynamics,
            self.credit,
            self.update,
            x,
            y,
            loss_fn=getattr(self, "loss_fn", None),
            **graph_kwargs,
        )

    def forward(self, x: Tensor, *args, **kwargs) -> Tensor:
        """Inference forward pass (free phase only, no weight updates).

        Supports additional arguments for graph classification:
        forward(x, edge_index, batch) -> passes through to geometry.forward
        """
        from computronium.core.pipeline import run_forward

        return run_forward(
            self.substrate, self.geometry, self.dynamics, x, *args, **kwargs
        )

    def __call__(self, x: Tensor) -> Tensor:
        """Call the system like a model: ``system(x)``."""
        ...

    def detach_state(self) -> None:
        """Truncate the graph the geometry carries between per-step updates.

        A training loop that backs up once per environment step (RL's
        one-step actor-critic) frees the previous step's graph; a geometry
        with persistent buffers would then fail its next backward. The loop
        calls this at its step boundary, as truncated BPTT does.
        """
        ...

    @property
    def training(self) -> bool:
        """PyTorch compatibility: training mode flag."""
        ...

    def train(self, mode: bool = True) -> Self:
        """Set training mode (nn.Module compat)."""
        ...

    def eval(self) -> Self:
        """Set evaluation mode (nn.Module compat)."""
        ...

    def zero_grad(self, set_to_none: bool = True) -> None:
        """Clear parameter gradients (nn.Module compat)."""
        ...

    def parameters(self) -> Iterable[Tensor]:
        """Iterate over learnable parameters (nn.Module compat)."""
        ...

    @property
    def device(self) -> torch.device:
        """Return the device where parameters are located (nn.Module compat)."""
        ...

    def to(self, device: torch.device | str) -> Self:
        """Move system to device (nn.Module compat)."""
        ...

    def attach_kernel_backend(self, backend: KernelBackend) -> None:
        """Attach a kernel backend for accelerated training.

        The backend will be bound to this system's geometry via
        ``backend.bind_system(self)``.
        """
        ...

    def detach_kernel_backend(self) -> None:
        """Drop the attached rung; ``train_step`` returns to the reference."""
        ...

    def to_spec(self) -> dict[str, object]:
        """Serialize the System to a specification dictionary.

        Returns:
            Dictionary containing schema_version and all 5 axis configs.
        """
        ...

    @classmethod
    def from_spec(cls, spec: dict[str, object]) -> System[TS, TG, TD, TC, TU]:
        """Reconstruct a System from a specification dictionary.

        Args:
            spec: Dictionary with schema_version and 5 axis configs.

        Returns:
            A composed System instance.
        """
        ...


# ============================================================
# SystemConfig: Validated Composition of 6-D Ontology
# ============================================================


# Coordinate-based tolerances for validation
# Keyed by (credit_type, dynamics_type) tuple for precise matching
COORDINATE_TOLERANCES: dict[tuple[str, str], tuple[float, float]] = {
    ("thermodynamic_contrast", "energy_minimization"): (0.15, 1e-2),  # EqProp
    ("equilibrium", "energy_minimization"): (0.15, 1e-2),  # EqProp variants
    ("thermodynamic_contrast", "predictive_settling"): (0.1, 5e-3),  # PC
    ("local_goodness", "predictive_settling"): (0.05, 1e-3),  # FF/PEPITA
    ("pepita", "instantaneous"): (0.05, 1e-3),  # PEPITA
    ("local_goodness", "instantaneous"): (0.05, 1e-3),  # Forward-Forward
    ("random_projections", "instantaneous"): (0.1, 5e-3),  # FA/DFA
    ("temporal_trace", "instantaneous"): (0.2, 1e-2),  # Hebbian
    ("temporal_trace", "spike_integration"): (0.2, 1e-2),  # SNN/STDP
    ("target_inversion", "instantaneous"): (0.1, 5e-3),  # Target Prop
    ("gradient", "instantaneous"): (0.01, 1e-4),  # Backprop
}

DEFAULT_TOLERANCES: tuple[float, float] = (0.1, 1e-3)


# The axis-value compatibility tables. Each is the one table for its rule:
# ``SystemConfig.validate`` reads it and the declarative constraint row is
# its projection (``seed_registries`` builds the predicate from the same
# tuple), so the planner and the trainer cannot disagree.
RECURRENT_DYNAMICS: Final[frozenset[str]] = frozenset({
    "energy_minimization",
    "predictive_settling",
    "error_predictive_coding",
    "pc_alm",
    "diffusion",
    "instantaneous",
})
THERMO_CREDITS: Final[frozenset[str]] = frozenset({
    "thermodynamic_contrast",
    "equilibrium",
})
THERMO_CREDIT_DYNAMICS: Final[frozenset[str]] = frozenset({
    "energy_minimization",
    "predictive_settling",
    "error_predictive_coding",
    "lazy",
    "pc_alm",
    "diffusion",
})
SPIKE_INTEGRATION_CREDITS: Final[frozenset[str]] = frozenset({
    "temporal_trace",
    "spiking",
    "target_inversion",
    "target_prop",
})
QUANTUM_DYNAMICS: Final[frozenset[str]] = frozenset({
    "energy_minimization",
    "instantaneous",
    "diffusion",
})
PREDICTIVE_SETTLING_CREDITS: Final[frozenset[str]] = frozenset({
    "thermodynamic_contrast",
    "equilibrium",
    "local_goodness",
    "forward_only",
    "target_inversion",
})
# Credits that read a dense ``Linear`` stack directly (``_stack``). The local
# family, plus ``local_supervision`` whose name predates it. Their only legal
# geometry is ``LOCAL_STACK_GEOMETRIES``.
LOCAL_STACK_CREDITS: Final[frozenset[str]] = frozenset({
    "local_goodness",
    "forward_only",
    "pepita",
    "local_contrastive",
    "local_supervision",
})
LOCAL_STACK_GEOMETRIES: Final[frozenset[str]] = frozenset({"feedforward"})
# Credits that pair each weight with the act it *produces* (target
# propagation's transpose feedback, STDP's correlation). The causal
# transformer's chain carries inputs only, so these have no partner act there.
TRANSFORMER_UNPAIRED_CREDITS: Final[frozenset[str]] = frozenset({
    "target_inversion",
    "temporal_trace",
})
# Credits whose per-head form the multi-head attention mix breaks (measured
# shape mismatch, TODO89).
ATTENTION_INCOMPATIBLE_CREDITS: Final[frozenset[str]] = frozenset({
    "pepita",
    "local_goodness",
    "local_contrastive",
    "forward_only",
})
# PC-ALM's dual/ALM settle runs over these credits and layer stacks.
PC_ALM_CREDITS: Final[frozenset[str]] = frozenset({
    "pc_alm",
    "thermodynamic_contrast",
})
PC_ALM_GEOMETRIES: Final[frozenset[str]] = frozenset({
    "feedforward",
    "recurrent",
    "tile_mesh",
})
#: The explicit-Euler stability bound of the PC-ALM primal-dual iteration: the
#: stacked (primal, dual) step has curvature ``1 + rho``, so the gain
#: ``step_size * (1 + rho)`` must stay below 2. Above it the settle diverges
#: (measured 2026-11-20: non-finite activations at step 6 for step_size=1.0,
#: rho=1.0). A declared ceiling refuses the box by name instead of crashing the
#: cell (TODO97 S9d).
PC_ALM_GAIN_CEILING: Final[float] = 2.0
#: The measured stability ceilings per dynamics primitive, one table for every
#: axis (TODO118 P2). A row exists only after its measurement: the pc_alm
#: dual step is the first (0.5 and 0.2 non-finite at step 29, 0.05 completes,
#: bracket (0.05, 0.2) untested). The lazy settle step is the second (measured
#: 2026-12-05 at the vision base box, L0/1 epoch/full batch/seed 0, CPU: 3.0
#: completes at val_acc 0.0892, 10.0 and 100.0 fail with a non-finite loss;
#: bracket (3, 10) untested). A dynamics with a numeric step/beta knob and no
#: row is a **gap**, not a silent default; the census names it:
#: ``energy_minimization.step_size`` stays a gap because 10.0 still trains
#: (val_acc 0.1842) and only its derived ``val_ppl`` overflows.
STABILITY_CEILINGS: Final = MappingProxyType({
    "pc_alm": MappingProxyType({"beta": 0.2}),
    "lazy": MappingProxyType({"step_size": 10.0}),
})


def stability_ceiling(dynamics: str, knob: str) -> float | None:
    """The measured stability ceiling for a dynamics knob, or ``None``.

    A dynamics with a numeric step/beta knob and no row is a gap: the census
    names it and the pilot that closes it, never an invented ceiling.
    """
    return STABILITY_CEILINGS.get(dynamics, {}).get(knob)


def _edge_index_node_count(edge_index: object) -> int | None:
    """Node count of an ``edge_index`` in either list or tensor form."""
    to_list = getattr(edge_index, "tolist", None)
    if callable(to_list):
        edge_index = to_list()  # pyright: ignore[reportUnknownVariableType]
    if not isinstance(edge_index, list):
        return None
    indices: list[int] = []
    for row in cast("list[object]", edge_index):
        if not isinstance(row, list | tuple):
            continue
        indices.extend(int(value) for value in row if isinstance(value, int | float))
    if not indices:
        return None
    return max(indices) + 1


# The PC-ALM credit reads ``dual_vars``, which only ``pc_alm`` dynamics
# writes; with any other dynamics it degenerates to a zero update.
PC_ALM_DUAL_CREDITS: Final[frozenset[str]] = frozenset({"pc_alm"})
PC_ALM_CREDIT_DYNAMICS: Final[frozenset[str]] = frozenset({"pc_alm"})
#: Estimator credits evaluate the geometry's forward closure at ``(x, y)`` and
#: never read the settled state. Measured 2026-12-16: ``forward_tangent`` on
#: ``recurrent+instantaneous`` and ``recurrent+diffusion`` gives bit-identical
#: pseudo-gradients, so a settling dynamics is inert in the estimator update.
#: The family declares its compatibility here: instantaneous only.
ESTIMATOR_CREDITS: Final[frozenset[str]] = frozenset({
    "forward_tangent",
    "score_function",
    "zeroth_order",
    "surrogate",
})
INSTANTANEOUS_DYNAMICS: Final[frozenset[str]] = frozenset({"instantaneous"})
#: The settle-aware estimator reads the FREE state's settled activation stack;
#: a settling dynamics is the one source of that state.
SETTLE_AWARE_CREDITS: Final[frozenset[str]] = frozenset({
    "settle_aware_estimator",
})
#: The diffusion estimator solves the Langevin drift's stationary mean; only
#: the diffusion dynamics owns that fixed point.
DIFFUSION_ESTIMATOR_CREDITS: Final[frozenset[str]] = frozenset({
    "diffusion_estimator",
})
DIFFUSION_ESTIMATOR_DYNAMICS: Final[frozenset[str]] = frozenset({"diffusion"})
# Fast-weight plasticity modulates per-sample activations ``[B, fw_dim]``;
# these geometries give per-cell (nca/ntm) or tiled (tile/tile_mesh)
# activations instead.
NO_FAST_WEIGHT_GEOMETRIES: Final[frozenset[str]] = frozenset({
    "nca",
    "ntm",
    "tile",
    "tile_mesh",
})
#: The fast-weight projection is a dense orthonormal matrix of
#: ``input_dim × output_dim × fast_weight_dim`` entries. Measured 2026-12-18:
#: 22,947,840 entries (cifar10) completes; 336,568,320 entries
#: (dvs_gestures) kills the worker by signal 9. The ceiling sits between them
#: and refuses the oversized outer product at compose time.
FAST_WEIGHT_PROJECTION_CEILING: Final[int] = 100_000_000
#: A recurrent stack multiplies its default init gain by
#: ``init_scale / 0.1`` per hidden layer; its recurrent matrix
#: ``N(0, 1) * init_scale * 0.1`` has spectral gain scaling with
#: ``sqrt(width)``. Measured 2026-12-18: a 9-layer 582-wide recurrent
#: stack at ``geometry.init_scale=2.098`` starts at a 2.302e16 loss; the
#: default 0.1 reads 3.286 / val_ppl 26.73. The two ceilings sit between
#: the default and the overshoot and refuse the box at compose time.
GEOMETRY_INIT_GAIN_CEILING: Final[float] = 100.0
RECURRENT_INIT_GAIN_CEILING: Final[float] = 2.0
#: Spike integration stores one raster per (layer, step, node, neuron).
#: Measured 2026-12-18: pubmed (19,717 nodes) at 1509 wide, 11 layers
#: and 116 steps is 37.96B entries and dies by signal 9; its base box
#: (64 wide, 2 layers, 30 steps) is 77.5M entries and composes. The
#: ceiling sits between them and refuses the oversized graph settle.
GRAPH_SPIKE_RASTER_CEILING: Final[int] = 100_000_000
#: OrthoAdam's matrix step is a unit polar direction scaled by
#: ``ortho_lr`` (per-element displacement). The declared calibration
#: range is {1e-3, 3e-3, 1e-2}; measured 2026-12-18: an 11-layer
#: 1840-wide stack at ``ortho_lr=0.5916`` reads 1.227e8 val_loss after
#: one update, while 0.003 reads 3.297 / val_ppl 27.04. The ceiling sits
#: above the calibrated range and below the overshoot.
ORTHO_ADAM_DISPLACEMENT_CEILING: Final[float] = 0.02

__all__ = [
    "ATTENTION_INCOMPATIBLE_CREDITS",
    "DIFFUSION_ESTIMATOR_CREDITS",
    "DIFFUSION_ESTIMATOR_DYNAMICS",
    "ESTIMATOR_CREDITS",
    "FAST_WEIGHT_PROJECTION_CEILING",
    "GEOMETRY_INIT_GAIN_CEILING",
    "GRAPH_SPIKE_RASTER_CEILING",
    "INSTANTANEOUS_DYNAMICS",
    "LOCAL_STACK_CREDITS",
    "LOCAL_STACK_GEOMETRIES",
    "NO_FAST_WEIGHT_GEOMETRIES",
    "ORTHO_ADAM_DISPLACEMENT_CEILING",
    "PC_ALM_CREDITS",
    "PC_ALM_CREDIT_DYNAMICS",
    "PC_ALM_DUAL_CREDITS",
    "PC_ALM_GAIN_CEILING",
    "PC_ALM_GEOMETRIES",
    "PREDICTIVE_SETTLING_CREDITS",
    "QUANTUM_DYNAMICS",
    "RECURRENT_DYNAMICS",
    "RECURRENT_INIT_GAIN_CEILING",
    "SETTLE_AWARE_CREDITS",
    "SPIKE_INTEGRATION_CREDITS",
    "STABILITY_CEILINGS",
    "THERMO_CREDITS",
    "THERMO_CREDIT_DYNAMICS",
    "TRANSFORMER_UNPAIRED_CREDITS",
    "ModelAdapter",
    "Phase",
    "System",
    "SystemConfig",
    "SystemState",
    "detach_geometry_state",
    "stability_ceiling",
]


@dataclass(frozen=True, slots=True)
class SystemConfig:
    """Validated composition of 6-D ontology — single source of truth for a system.

    Composes the six orthogonal axes (S ⊗ G ⊗ D ⊗ M ⊗ C ⊗ U) and provides
    validated, cross-validated access. The 6th axis (M = Plasticity) enables
    meta-dynamics and fast plastic state evolution.
    """

    substrate: SubstrateConfig
    geometry: GeometryConfig
    dynamics: StateDynamicsConfig
    plasticity: PlasticityConfig
    credit: CreditAssignmentConfig
    update: ParameterUpdateConfig

    def __init__(
        self,
        substrate: SubstrateConfig,
        geometry: GeometryConfig,
        dynamics: StateDynamicsConfig,
        credit: CreditAssignmentConfig,
        update: ParameterUpdateConfig,
        plasticity: PlasticityConfig | None = None,
    ):
        object.__setattr__(self, "substrate", substrate)
        object.__setattr__(self, "geometry", geometry)
        object.__setattr__(self, "dynamics", dynamics)
        object.__setattr__(self, "credit", credit)
        object.__setattr__(self, "update", update)
        object.__setattr__(
            self,
            "plasticity",
            plasticity if plasticity is not None else PlasticityConfig.null(),
        )

    def validate(self) -> None:
        """Cross-axis validation (hard constraints only).

        Raises:
            StructuralVoidError: If the declared axes cannot compose (a
                pairing ``validate`` forbids, or a topology the cell does not
                supply); it is a refusal, not a broken primitive.
        """
        # Geometry-Dynamics compatibility
        self._validate_recurrent_geometry_dynamics()
        self._validate_nonlayered_geometry_dynamics()
        self._validate_diffusion_dynamics_geometry()
        self._validate_spike_integration_credit()
        self._validate_graph_spike_raster_ceiling()
        self._validate_predictive_settling_credit()
        self._validate_pc_alm_dynamics()
        self._validate_residual_connections()
        self._validate_geometry_init_stability()
        self._validate_nca_cell_mode_credits()

        # Geometry-Plasticity compatibility
        self._validate_fast_weight_plasticity_geometry()
        self._validate_fast_weight_projection_ceiling()

        # Credit-Geometry compatibility
        self._validate_local_contrastive_geometry()
        self._validate_hybrid_geometry()
        self._validate_attention_geometry_compatibility()
        self._validate_transformer_pairing_credit()
        self._validate_temporal_credit_sequence()

        # Credit-Dynamics compatibility
        self._validate_thermodynamic_contrast_dynamics()

        # Beta matching (soft constraints, log only)
        self._validate_beta_matching_energy_minimization()
        self._validate_beta_matching_pc_alm()

        # Substrate-Dynamics compatibility
        self._validate_neuromorphic_substrate_dynamics()
        self._validate_analog_substrate_noise()
        self._validate_complex_substrate_credit()
        self._validate_quantum_substrate_dynamics()
        self._validate_sparse_substrate_update()
        self._validate_ternary_substrate_credit()
        self._validate_diffusion_substrate_noise()

        # Geometry-Substrate compatibility
        self._validate_spatial_neuromorphic_geometry_substrate()
        self._validate_tile_mesh_sparse_substrate()
        self._validate_tile_geometry_input_dim()

        # Special case validations
        self._validate_gradient_credit_beta_clamp()
        self._validate_per_element_displacement_step_size()
        self._validate_ortho_adam_displacement_ceiling()
        self._validate_energy_minimization_momentum_update()

        # The registry's corroborated structural voids, derived not retyped
        self._validate_adopted_declared_rules()

    # --- Validation Helpers ---

    def _require_when(
        self,
        condition: bool,
        allowed_values: Collection[str],
        axis_name: str,
        actual_value: str,
        context: str = "",
    ) -> None:
        """Refuse the declaration if condition is true and actual_value not in allowed_values."""
        if condition and actual_value not in allowed_values:
            ctx = f" ({context})" if context else ""
            raise StructuralVoidError(
                f"{axis_name}={actual_value!r} requires one of {sorted(allowed_values)!r}{ctx}"
            )

    def _forbid_when(
        self,
        condition: bool,
        forbidden_values: Collection[str],
        axis_name: str,
        actual_value: str,
        context: str = "",
    ) -> None:
        """Refuse the declaration if condition is true and actual_value in forbidden_values."""
        if condition and actual_value in forbidden_values:
            ctx = f" ({context})" if context else ""
            raise StructuralVoidError(
                f"{axis_name}={actual_value!r} is incompatible{ctx}"
            )

    def _require_all_when(
        self,
        condition: bool,
        requirements: dict[str, set[str]],
        context: str = "",
    ) -> None:
        """Refuse the declaration if condition is true and any requirement not met.

        requirements maps axis_name -> allowed_values for that axis.
        """
        if not condition:
            return
        for axis_name, allowed in requirements.items():
            actual = getattr(self, axis_name)
            # Handle nested attributes like geometry.topology_type
            if "." in axis_name:
                obj_name, attr_name = axis_name.split(".", 1)
                obj = getattr(self, obj_name)
                actual = getattr(obj, attr_name)
            self._require_when(True, allowed, axis_name, actual, context)

    def _forbid_any_when(
        self,
        condition: bool,
        forbidden: dict[str, set[str]],
        context: str = "",
    ) -> None:
        """Refuse the declaration if condition is true and any forbidden value is present."""
        if not condition:
            return
        for axis_name, forbidden_vals in forbidden.items():
            actual = getattr(self, axis_name)
            if "." in axis_name:
                obj_name, attr_name = axis_name.split(".", 1)
                obj = getattr(self, obj_name)
                actual = getattr(obj, attr_name)
            self._forbid_when(True, forbidden_vals, axis_name, actual, context)

    # --- Geometry-Dynamics Validation Methods ---

    def _validate_recurrent_geometry_dynamics(self) -> None:
        """Recurrent geometry requires energy-based, PC-family, diffusion, or instantaneous dynamics."""
        self._require_when(
            condition=self.geometry.topology_type in {"recurrent"},
            allowed_values=RECURRENT_DYNAMICS,
            axis_name="dynamics.dynamics_type",
            actual_value=self.dynamics.dynamics_type,
            context=f"recurrent geometry (topology_type={self.geometry.topology_type!r})",
        )

    def _validate_nonlayered_geometry_dynamics(self) -> None:
        """Non-layered geometries cannot host settling dynamics."""
        self._forbid_when(
            condition=self.geometry.topology_type in NONLAYERED_GEOMETRIES,
            forbidden_values=SETTLING_DYNAMICS,
            axis_name="dynamics.dynamics_type",
            actual_value=self.dynamics.dynamics_type,
            context=f"{self.geometry.topology_type!r} geometry cannot host settling dynamics",
        )

    def _validate_diffusion_dynamics_geometry(self) -> None:
        """Diffusion dynamics requires an energy-based, single-batch geometry.

        A time-major geometry (``sequence=True``, which a credit's
        ``requires_sequence`` declaration sets) unrolls its own time axis, so
        the Langevin interaction energy sees a 3-D activation stack and refuses
        it (measured: diffusion × eligibility_prop × recurrent raised
        ``size of tensor a (3) must match tensor b (4)`` in
        ``_compute_interaction_energy``). Diffusion iterates to a fixed point
        over one batch; the two time axes cannot coexist.
        """
        self._require_when(
            condition=self.dynamics.dynamics_type == "diffusion",
            allowed_values={"recurrent"},
            axis_name="geometry.topology_type",
            actual_value=self.geometry.topology_type,
            context="diffusion dynamics requires recurrent geometry",
        )
        if self.dynamics.dynamics_type == "diffusion" and self.geometry.sequence:
            msg = (
                "diffusion dynamics settle one batch; a time-major geometry "
                "(geometry.sequence=True) unrolls a second time axis, which "
                "the Langevin interaction energy cannot read"
            )
            raise StructuralVoidError(msg)

    def _validate_spike_integration_credit(self) -> None:
        """Spike integration dynamics requires temporal trace or target inversion credit."""
        self._require_when(
            condition=self.dynamics.dynamics_type == "spike_integration",
            allowed_values=SPIKE_INTEGRATION_CREDITS,
            axis_name="credit.credit_type",
            actual_value=self.credit.credit_type,
            context="spike integration dynamics",
        )

    def _validate_graph_spike_raster_ceiling(self) -> None:
        """Refuse a graph spike raster larger than the measured memory ceiling."""
        if (
            self.geometry.topology_type != "graph"
            or self.dynamics.dynamics_type != "spike_integration"
        ):
            return
        connectivity = self.geometry.connectivity
        if not isinstance(connectivity, dict):
            return
        nodes = _edge_index_node_count(connectivity.get("edge_index"))
        if nodes is None:
            return
        widths = (*self.geometry.hidden_dims, int(self.geometry.output_dim))
        entries = nodes * sum(widths) * int(self.dynamics.max_steps)
        if entries > GRAPH_SPIKE_RASTER_CEILING:
            raise StructuralVoidError(
                f"graph spike_integration on {nodes} nodes stores {entries} "
                f"raster entries ({nodes} x {sum(widths)} neurons x "
                f"{self.dynamics.max_steps} steps), above the measured memory "
                f"ceiling {GRAPH_SPIKE_RASTER_CEILING}: pubmed at 1509 wide, "
                "11 layers and 116 steps (37.96B entries) was killed, its base "
                "box (77.5M) composes; reduce max_steps, hidden_dim or num_layers"
            )

    def _validate_geometry_init_stability(self) -> None:
        """Refuse a recurrent init outside its depth/width-scaled gain ceilings."""
        if self.geometry.topology_type != "recurrent":
            return
        stack_gain, recurrent_gain = geometry_init_gains(self.geometry)
        if stack_gain > GEOMETRY_INIT_GAIN_CEILING:
            raise StructuralVoidError(
                f"recurrent geometry with init_scale={self.geometry.init_scale:g} "
                f"over {len(self.geometry.hidden_dims)} hidden layers has stack "
                f"gain {stack_gain:.3g}, above the measured stability ceiling "
                f"{GEOMETRY_INIT_GAIN_CEILING:g}: a 9-layer 582-wide stack at "
                "2.098 started at a 2.302e16 loss, while 0.1 reads 3.286; "
                "lower init_scale or the depth"
            )
        if recurrent_gain > RECURRENT_INIT_GAIN_CEILING:
            raise StructuralVoidError(
                f"recurrent geometry with init_scale={self.geometry.init_scale:g} "
                f"has recurrent spectral gain {recurrent_gain:.3g}, above the "
                f"measured stability ceiling {RECURRENT_INIT_GAIN_CEILING:g}: "
                "the matrix is N(0,1) * init_scale * 0.1, so its norm scales "
                "with sqrt(width); lower init_scale or the width"
            )

    def _validate_predictive_settling_credit(self) -> None:
        """Predictive settling dynamics requires compatible credit."""
        self._require_when(
            condition=self.dynamics.dynamics_type
            in {"predictive_settling", "error_predictive_coding"},
            allowed_values=PREDICTIVE_SETTLING_CREDITS,
            axis_name="credit.credit_type",
            actual_value=self.credit.credit_type,
            context=f"{self.dynamics.dynamics_type} dynamics",
        )

    def _validate_pc_alm_dynamics(self) -> None:
        """PC-ALM dynamics requires its credit family and a layered geometry."""
        self._require_when(
            condition=self.dynamics.dynamics_type == "pc_alm",
            allowed_values=PC_ALM_CREDITS,
            axis_name="credit.credit_type",
            actual_value=self.credit.credit_type,
            context="PC-ALM dynamics",
        )
        self._require_when(
            condition=self.dynamics.dynamics_type == "pc_alm",
            allowed_values=PC_ALM_GEOMETRIES,
            axis_name="geometry.topology_type",
            actual_value=self.geometry.topology_type,
            context="PC-ALM dynamics requires layered geometry",
        )
        gain = self.dynamics.step_size * (1.0 + self.dynamics.rho)
        if self.dynamics.dynamics_type == "pc_alm" and gain >= PC_ALM_GAIN_CEILING:
            raise StructuralVoidError(
                f"PC-ALM dynamics with step_size={self.dynamics.step_size:g} and "
                f"rho={self.dynamics.rho:g} has gain step_size*(1+rho)={gain:g}, "
                f"at or above the settle's stability bound "
                f"{PC_ALM_GAIN_CEILING:g}"
            )
        self._validate_settle_ceiling()

    def _validate_settle_ceiling(self) -> None:
        """Refuse a settle knob at or above its measured stability ceiling."""
        for knob in ("beta", "step_size"):
            ceiling = stability_ceiling(self.dynamics.dynamics_type, knob)
            value = getattr(self.dynamics, knob, None)
            if ceiling is None or not isinstance(value, int | float):
                continue
            if value < ceiling:
                continue
            raise StructuralVoidError(
                f"{self.dynamics.dynamics_type} dynamics with {knob}={value:g} is "
                f"at or above the measured stability ceiling {ceiling:g}: the "
                f"settle diverges above it, so name a {knob} below the ceiling"
            )

    def _validate_residual_connections(self) -> None:
        """Residual connections only supported on feedforward geometry."""
        if (
            getattr(self.geometry, "residual", False)
            and self.geometry.topology_type != "feedforward"
        ):
            raise StructuralVoidError(
                f"Residual connections (residual=True) require feedforward geometry, "
                f"got topology_type={self.geometry.topology_type!r}"
            )

    def _validate_nca_cell_mode_credits(self) -> None:
        """NCA + instantaneous dynamics refuses credits that read sample-mode activations."""
        if (
            self.geometry.topology_type == "nca"
            and self.dynamics.dynamics_type == "instantaneous"
            and self.credit.credit_type in NCA_CELL_MODE_CREDITS
        ):
            raise StructuralVoidError(
                "NCA geometry with instantaneous dynamics incompatible with "
                f"{self.credit.credit_type} credit (cell-mode activations)"
            )

    def _validate_fast_weight_plasticity_geometry(self) -> None:
        """Fast-weight plasticity needs per-sample activations these geometries lack."""
        self._forbid_when(
            condition=self.geometry.topology_type in NO_FAST_WEIGHT_GEOMETRIES,
            forbidden_values={"fast_weights"},
            axis_name="plasticity.plasticity_type",
            actual_value=self.plasticity.plasticity_type,
            context=(
                f"{self.geometry.topology_type!r} geometry gives per-cell or "
                "tiled activations, not per-sample"
            ),
        )

    def _validate_fast_weight_projection_ceiling(self) -> None:
        """Refuse a fast-weight projection larger than the measured ceiling."""
        if self.plasticity.plasticity_type != "fast_weights":
            return
        dims = self.plasticity.plastic_state_dims or {}
        fast_weight_dim = int(dims.get("fast_weights", 512))
        entries = (
            int(self.geometry.input_dim)
            * int(self.geometry.output_dim)
            * fast_weight_dim
        )
        if entries > FAST_WEIGHT_PROJECTION_CEILING:
            raise StructuralVoidError(
                f"fast_weights projects {entries} outer-product entries "
                f"({self.geometry.input_dim} x {self.geometry.output_dim} x "
                f"{fast_weight_dim}), above the measured memory ceiling "
                f"{FAST_WEIGHT_PROJECTION_CEILING}: dvs_gestures at "
                "336,568,320 entries was killed, cifar10 at 22,947,840 "
                "completes; reduce fast_weight_dim or use a smaller input"
            )

    def _validate_thermodynamic_contrast_dynamics(self) -> None:
        """Thermodynamic contrast credit requires energy-based or PC-family dynamics."""
        self._require_when(
            condition=self.credit.credit_type in THERMO_CREDITS,
            allowed_values=THERMO_CREDIT_DYNAMICS,
            axis_name="dynamics.dynamics_type",
            actual_value=self.dynamics.dynamics_type,
            context=f"{self.credit.credit_type!r} credit reads an energy settle",
        )

    # --- Beta Matching (Soft Constraints) ---

    def _validate_beta_matching_energy_minimization(self) -> None:
        """Energy minimization dynamics requires matching beta between dynamics and credit."""
        if self.dynamics.dynamics_type == "energy_minimization":
            if abs(self.dynamics.beta - self.credit.beta) > 1e-6:
                logger.debug(
                    "Beta mismatch: dynamics.beta=%s != credit.beta=%s. "
                    "This may cause incorrect gradient scaling in EqProp.",
                    self.dynamics.beta,
                    self.credit.beta,
                )

    def _validate_beta_matching_pc_alm(self) -> None:
        """PC-ALM's dual scale is one declaration, so a box cannot name two.

        ``credit.beta`` normalizes the weight update and ``dynamics.beta``
        scales the dual step; composition derives the first from the second
        when the box names only the dynamics (TODO115 P8). A box that names
        both must name them equal — a warning let a phantom ladder through
        (L0 byte-identical at 0.05/0.5/5.0), so this is a refusal.
        """
        if self.dynamics.dynamics_type != "pc_alm":
            return
        if self.credit.credit_type not in PC_ALM_DUAL_CREDITS:
            return
        if abs(self.dynamics.beta - self.credit.beta) <= 1e-6:
            return
        raise StructuralVoidError(
            f"PC-ALM dual scale is declared twice: dynamics.beta="
            f"{self.dynamics.beta:g} != credit.beta={self.credit.beta:g}. "
            "Name only dynamics.beta; the credit takes its scale from it."
        )

    # --- Substrate-Dynamics Validation Methods ---

    def _validate_neuromorphic_substrate_dynamics(self) -> None:
        """Neuromorphic substrate requires temporal dynamics."""
        if self.substrate.substrate_type == "neuromorphic":
            if self.dynamics.dynamics_type not in {
                "spike_integration",
                "energy_minimization",
                "diffusion",
            }:
                raise StructuralVoidError(
                    f"Neuromorphic substrate requires temporal dynamics "
                    f"(spike_integration, energy_minimization, or diffusion), "
                    f"got {self.dynamics.dynamics_type!r}"
                )

    def _validate_analog_substrate_noise(self) -> None:
        """Analog substrate with noise warns on instantaneous dynamics."""
        if self.substrate.precision == "float32" and self.substrate.noise_level > 0.0:
            if self.dynamics.dynamics_type == "instantaneous":
                logger.debug(
                    "Analog substrate with noise_level=%s "
                    "used with instantaneous dynamics. Noise only applied once at input. "
                    "Consider energy_minimization or diffusion dynamics for continuous noise injection.",
                    self.substrate.noise_level,
                )

    def _validate_complex_substrate_credit(self) -> None:
        """Complex substrate works best with thermodynamic contrast or backprop."""
        if (
            self.substrate.precision == "float32"
            and getattr(self.substrate, "_complex_emulated", False)
            and self.credit.credit_type
            not in {
                "thermodynamic_contrast",
                "equilibrium",
                "gradient",
                "backprop",
            }
        ):
            logger.debug(
                "Complex substrate used with %s credit. "
                "Best results with thermodynamic_contrast (holomorphic EqProp) "
                "or gradient (holomorphic backprop).",
                self.credit.credit_type,
            )

    def _validate_quantum_substrate_dynamics(self) -> None:
        """Quantum substrate requires compatible dynamics and beta matching."""
        if self.substrate.precision == "complex64":
            if self.dynamics.dynamics_type not in QUANTUM_DYNAMICS:
                raise StructuralVoidError(
                    f"Quantum substrate requires energy_minimization, instantaneous, "
                    f"or diffusion dynamics, got {self.dynamics.dynamics_type!r}"
                )
            if self.credit.credit_type in {"thermodynamic_contrast", "equilibrium"}:
                if abs(self.dynamics.beta - self.credit.beta) > 1e-6:
                    logger.debug(
                        "Quantum substrate with thermodynamic contrast: "
                        "beta mismatch dynamics.beta=%s != credit.beta=%s. "
                        "Phase-sensitive gradients require matched beta.",
                        self.dynamics.beta,
                        self.credit.beta,
                    )

    def _validate_sparse_substrate_update(self) -> None:
        """Refuse an out-of-domain sparsity; warn on RiemannianOrthogonalUpdate."""
        # ``SPARSITY_DOMAIN`` is the one declaration: ``hyperparameters()``
        # reads it for the ladder, this refusal reads it for legality — a
        # point outside it is refused at compose instead of training into a
        # ``runtime_error`` row (TODO127 D19/I9: sparsity 5.0 and 50.0 pruned
        # every weight and died inside GradientCredit).
        lo, hi = SPARSITY_DOMAIN
        if not lo <= self.substrate.sparsity <= hi:
            raise StructuralVoidError(
                f"sparsity={self.substrate.sparsity!r} is outside the declared "
                f"substrate.sparsity domain [{lo}, {hi}]"
            )
        if self.substrate.sparsity > 0.5:
            if self.update.update_type == "riemannian_orthogonal":
                logger.debug(
                    "Sparse substrate (sparsity=%s) with "
                    "RiemannianOrthogonalUpdate may densify weights. "
                    "Consider SpectralConstrainedUpdate or ElasticConsolidationUpdate.",
                    self.substrate.sparsity,
                )

    def _validate_ternary_substrate_credit(self) -> None:
        """Ternary-like substrate works best with thermodynamic contrast or backprop."""
        if (
            self.substrate.precision == "float32"
            and self.substrate.sparsity == 0.0
            and self.substrate.weight_bounds == (-1.0, 1.0)
        ) and self.credit.credit_type not in {
            "thermodynamic_contrast",
            "equilibrium",
            "gradient",
            "backprop",
        }:
            logger.debug(
                "Ternary-like substrate used with %s credit. "
                "Best results with thermodynamic_contrast (Ternary EqProp) "
                "or gradient (Ternary backprop with STE).",
                self.credit.credit_type,
            )

    def _validate_diffusion_substrate_noise(self) -> None:
        """Diffusion dynamics requires substrate noise_level > 0."""
        if self.dynamics.dynamics_type == "diffusion":
            if self.substrate.noise_level == 0.0:
                warnings.warn(
                    f"Diffusion dynamics (Langevin) with substrate "
                    f"noise_level={self.substrate.noise_level} has no noise term, so "
                    f"the dynamics degenerates to deterministic relaxation; set a "
                    f"positive noise_level on the substrate for proper sampling.",
                    UserWarning,
                    stacklevel=2,
                )

    def _validate_local_contrastive_geometry(self) -> None:
        """Credits that read a dense ``Linear`` stack require feedforward geometry."""
        geom_type = getattr(self.geometry, "config", self.geometry).topology_type
        self._require_when(
            condition=self.credit.credit_type in LOCAL_STACK_CREDITS,
            allowed_values=LOCAL_STACK_GEOMETRIES,
            axis_name="geometry.topology_type",
            actual_value=geom_type,
            context=f"{self.credit.credit_type!r} credit reads the layer stack",
        )

    def _validate_hybrid_geometry(self) -> None:
        """The hybrid's split is a dense stack boundary; refuse other shapes."""
        if self.credit.credit_type != "hybrid":
            return
        geom_type = getattr(self.geometry, "config", self.geometry).topology_type
        if geom_type != "feedforward":
            raise StructuralVoidError(
                f"HybridCredit (credit_type='hybrid') requires a feedforward "
                f"layer stack with split_layer at a Linear, got {geom_type!r}"
            )

    def _validate_attention_geometry_compatibility(self) -> None:
        """Attention geometry refuses the credits whose per-head shape it breaks."""
        geom_type = getattr(self.geometry, "config", self.geometry).topology_type
        self._forbid_when(
            condition=geom_type == "attention",
            forbidden_values=ATTENTION_INCOMPATIBLE_CREDITS,
            axis_name="credit.credit_type",
            actual_value=self.credit.credit_type,
            context="known shape mismatch in multi-head attention",
        )

    def _validate_transformer_pairing_credit(self) -> None:
        """Credits that pair a weight with the act it produces need a chain
        the transformer's does not provide.

        The transformer's activation chain carries one act per weight (the
        act the weight consumes) plus the logits: the fused QKV widens the
        error space to 3d before the attention narrows it back, and the
        vision readout pools the sequence. A credit that pairs each weight
        with the act it *produces* — the target propagation's transpose
        feedback, the STDP correlation — therefore has no partner act, and
        the coordinate cannot train. Reject it here rather than let it
        crash on a shape mismatch mid-epoch.
        """
        if self.credit.credit_type not in TRANSFORMER_UNPAIRED_CREDITS:
            return
        geom_type = getattr(self.geometry, "config", self.geometry).topology_type
        self._forbid_when(
            condition=geom_type == "causal_transformer",
            forbidden_values=TRANSFORMER_UNPAIRED_CREDITS,
            axis_name="credit.credit_type",
            actual_value=self.credit.credit_type,
            context="the causal_transformer chain carries inputs only",
        )

    def _validate_temporal_credit_sequence(self) -> None:
        """A temporal credit reads a time-major state; the geometry owns the axis.

        The credit's contract is ``x (time, batch, input)`` and
        ``y (time, batch)`` (TODO93 §19). The structural half — the
        geometry must be recurrent — is declared once in the constraint
        registry (``sequence_credit_requires_recurrent_geometry``) and
        evaluated by ``_validate_adopted_declared_rules``. What remains
        here is the flag the registry cannot read: a recurrent geometry
        the composer built for its credit must carry ``sequence=True``,
        or the credit fails loud inside the cell.
        """
        if not self.credit.requires_sequence:
            return
        if self.geometry.topology_type != "recurrent":
            return
        if self.geometry.sequence:
            return
        raise StructuralVoidError(
            f"{self.credit.credit_type!r} credit reads a sequence "
            "(time, batch, input); a recurrent geometry with sequence=True "
            f"owns that axis, got geometry={self.geometry.topology_type!r} "
            f"with sequence={self.geometry.sequence}"
        )

    # --- Geometry-Substrate Validation Methods ---

    def _validate_spatial_neuromorphic_geometry_substrate(self) -> None:
        """Spatial/neuromorphic geometry works best with neuromorphic substrate."""
        if self.geometry.topology_type in {"spatial_lattice", "neuromorphic", "fabric"}:
            if not (
                self.substrate.precision == "float16" and self.substrate.sparsity > 0.9
            ):
                logger.debug(
                    "Spatial/neuromorphic geometry (%s) "
                    "works best with neuromorphic substrate (float16, high sparsity). "
                    "Current substrate: precision=%s, sparsity=%s",
                    self.geometry.topology_type,
                    self.substrate.precision,
                    self.substrate.sparsity,
                )

    def _validate_tile_mesh_sparse_substrate(self) -> None:
        """Tile mesh with sparse substrate warns about structured sparsity."""
        if (
            self.geometry.topology_type in {"tile_mesh", "tile"}
            and self.substrate.sparsity > 0.5
        ):
            logger.debug(
                "Sparse substrate (sparsity=%s) "
                "with tile mesh geometry may benefit from structured sparsity (N:M or block) "
                "for efficient matmul.",
                self.substrate.sparsity,
            )

    def _validate_tile_geometry_input_dim(self) -> None:
        """Refuse tile/tile_mesh geometry when input_dim creates excessive tiles.

        For 'tile' (layered): creates ceil(input_dim / neurons_per_tile) input tiles.
        For 'tile_mesh' (fixed mesh): uses tiles_per_layer input tiles, but the
        input projection is (input_dim, tiles_per_layer * neurons_per_tile), which
        becomes impractical for very large input_dim.

        With default neurons_per_tile=8, an input_dim of 40960 (dvs_gestures) creates
        5120 tiles for 'tile', which is infeasible. A reasonable limit is 200 input tiles.
        """
        if self.geometry.topology_type not in {"tile", "tile_mesh"}:
            return

        input_dim = self.geometry.input_dim
        neurons_per_tile = self.geometry.neurons_per_tile or 8

        if self.geometry.topology_type == "tile":
            input_compression = self.geometry.input_compression or 0
            effective_dim = input_compression if input_compression > 0 else input_dim
            num_input_tiles = (effective_dim + neurons_per_tile - 1) // neurons_per_tile
        else:  # tile_mesh
            tiles_per_layer = self.geometry.tiles_per_layer or 4
            num_input_tiles = tiles_per_layer
            # Check input projection size for tile_mesh
            input_proj_size = input_dim * tiles_per_layer * neurons_per_tile
            # Practical limit: ~1M parameters for input projection
            if input_proj_size > 1_000_000:
                raise StructuralVoidError(
                    f"geometry='tile_mesh' with input_dim={input_dim}, "
                    f"tiles_per_layer={tiles_per_layer}, neurons_per_tile={neurons_per_tile} "
                    f"creates an input projection of {input_proj_size:,} parameters, "
                    f"exceeding the practical ceiling of 1,000,000. "
                    f"Reduce input_dim or use 'tile' with input_compression."
                )

        # Measured ceiling: 200 input tiles (≈1600 neurons at 8/tile) is the practical limit
        MAX_INPUT_TILES = 200
        if num_input_tiles > MAX_INPUT_TILES:
            raise StructuralVoidError(
                f"geometry={self.geometry.topology_type!r} with input_dim={input_dim} "
                f"and neurons_per_tile={neurons_per_tile} creates {num_input_tiles} input tiles, "
                f"exceeding the practical ceiling of {MAX_INPUT_TILES}. "
                f"Use input_compression or increase neurons_per_tile."
            )

    # --- Special Case Validations ---

    def _validate_gradient_credit_beta_clamp(self) -> None:
        """Gradient/backprop credit with beta >= 1.0 has zero pseudo-gradient."""
        if (
            self.credit.credit_type in {"gradient", "backprop"}
            and self.credit.beta >= 1.0
        ):
            raise StructuralVoidError(
                f"credit_type={self.credit.credit_type!r} with beta={self.credit.beta} "
                f"has an exactly-zero pseudo-gradient (the nudged output is fully "
                f"clamped to the target); use beta < 1.0."
            )

    def _validate_per_element_displacement_step_size(self) -> None:
        """Per-element-displacement update rules warn on gradient-relative step_size range."""
        if (
            self.update.step_semantics == "per_element_displacement"
            and self.update.step_size > 0.05
        ):
            warnings.warn(
                f"update_type={self.update.update_type} uses per-element-displacement "
                f"step semantics (step_size IS the displacement); "
                f"step_size={self.update.step_size} is in the gradient-relative lr range "
                f"and likely an overshoot mislabel.",
                UserWarning,
                stacklevel=2,
            )

    def _validate_ortho_adam_displacement_ceiling(self) -> None:
        """Refuse an ortho_adam matrix displacement at or above its ceiling."""
        if (
            self.update.update_type == "ortho_adam"
            and self.update.ortho_lr >= ORTHO_ADAM_DISPLACEMENT_CEILING
        ):
            raise StructuralVoidError(
                f"ortho_adam with ortho_lr={self.update.ortho_lr:g} is at or "
                f"above the measured displacement ceiling "
                f"{ORTHO_ADAM_DISPLACEMENT_CEILING:g}: an 11-layer 1840-wide "
                "stack at 0.5916 reads 1.227e8 val_loss after one update, "
                "while 0.003 reads 3.297 / val_ppl 27.04; keep ortho_lr in "
                "the calibrated range"
            )

    def _validate_energy_minimization_momentum_update(self) -> None:
        """EnergyMinimizationDynamics with momentum warns on RiemannianOrthogonalUpdate."""
        if (
            self.dynamics.dynamics_type == "energy_minimization"
            and self.dynamics.momentum > 0.0
            and self.update.update_type == "riemannian_orthogonal"
        ):
            logger.debug(
                "EnergyMinimizationDynamics with momentum=%s "
                "combined with RiemannianOrthogonalUpdate may cause instability. "
                "Consider EuclideanUpdate with momentum.",
                self.dynamics.momentum,
            )

    def _validate_adopted_declared_rules(self) -> None:
        """Refuse the registry's corroborated structural voids.

        The registry is the one home (TODO128 R3): this reads the rules a
        sweep corroborated and evaluates them over this config's own six
        declared names, so a refusal is derived and never retyped. A rule
        that reads an axis or a hyperparameter this config does not carry
        is skipped, exactly as the search space skips it.
        """
        from computronium.experiment.legality.dsl import CoordinateContext, evaluate
        from computronium.experiment.legality.engine import void_rules
        from computronium.experiment.schema.coordinate import Coordinate
        from computronium.experiment.schema.seed_registries import (
            ensure_registries_seeded,
        )

        # An unseeded registry answers "no rule" for a refused pair, so the
        # gate seeds the declared space once before it asks (TODO117 P2).
        ensure_registries_seeded()
        names = _declared_axes(self)
        if names is None:
            return
        context = CoordinateContext(Coordinate(**names, params={}))
        for rule in void_rules():
            if rule.name not in _ADOPTED_DECLARED_RULES:
                continue
            if not evaluate(rule.predicate, context):
                raise StructuralVoidError(f"{rule.name}: {rule.description}")


# ============================================================
# ModelAdapter: Wrap existing models as System compositions
# ============================================================


def _declared_axes(config: SystemConfig) -> dict[str, str] | None:
    """The six names ``config`` declares, read from the configs themselves.

    Each axis config names its own row in the single field whose name ends
    ``_type`` (geometry's is ``topology_type``), so the mapping is derived
    and never transcribed. A config that does not carry exactly one such
    field is not decidable here, and the caller skips the derivation.
    """
    from dataclasses import fields

    names: dict[str, str] = {}
    for axis in ("substrate", "geometry", "dynamics", "plasticity", "credit", "update"):
        value = getattr(config, axis)
        try:
            candidates = [f.name for f in fields(value) if f.name.endswith("_type")]
        except TypeError:
            return None
        if len(candidates) != 1:
            return None
        names[axis] = str(getattr(value, candidates[0]))
    return names


class ModelAdapter:
    """Adapt an existing ``nn.Module`` to the 5-D System interface.

    Inference priority:
    1. Model attributes (backend, gradient_method, max_steps, etc.)
    2. Heuristics from class name
    3. Defaults (DigitalSubstrate, FeedforwardGeometry, InstantaneousDynamics, etc.)
    """

    def __init__(self, model: nn.Module):
        self.model = model

    def _get_coordinate_tolerances(self) -> tuple[float, float]:
        """Get coordinate-specific tolerances from the adapted system's axes."""
        # Build a temporary system to read the coordinate axes
        system = self.to_system()
        credit_type = system.credit.config.credit_type
        dynamics_type = system.dynamics.config.dynamics_type
        return COORDINATE_TOLERANCES.get(
            (credit_type, dynamics_type), DEFAULT_TOLERANCES
        )

    def to_system(
        self,
    ) -> System[Substrate, Geometry, StateDynamics, CreditAssignment, ParameterUpdate]:
        """Project model into 5-D ontology (best-effort inference)."""
        substrate = self._infer_substrate()
        geometry = self._infer_geometry()
        dynamics = self._infer_dynamics()
        credit = self._infer_credit()
        update = self._infer_update()

        return _AdaptedSystem(  # type: ignore[return-value]
            substrate=substrate,
            geometry=geometry,
            dynamics=dynamics,
            credit=credit,
            update=update,
            model=self.model,
        )

    def _infer_substrate(self) -> Substrate:
        # Priority 1: Model attributes
        substrate = self._infer_substrate_from_backend()
        if substrate is not None:
            return substrate

        return DigitalSubstrate(
            SubstrateConfig(
                precision="float32",
                noise_level=0.0,
                weight_bounds=None,
                sparsity=0.0,
                device="cpu",
            )
        )

    def _infer_substrate_from_backend(self) -> Substrate | None:
        # Check model attributes for backend hints
        if hasattr(self.model, "backend"):
            backend = getattr(self.model, "backend", "").lower()
            if "analog" in backend:
                return AnalogSubstrate(SubstrateConfig.analog())
            if "memrist" in backend:
                return MemristiveSubstrate(SubstrateConfig.memristive())
            if "neuromorph" in backend:
                return NeuromorphicSubstrate(SubstrateConfig.neuromorphic())
            if "optical" in backend or "photonic" in backend:
                return OpticalSubstrate(SubstrateConfig.optical())
            if "quantum" in backend:
                return QuantumSubstrate(SubstrateConfig.quantum())
        return None

    _NON_FORWARD_LINEAR_MARKERS = ("feedback", "recurrent", "b_", "fa_")

    def _probe_linear_dims(self) -> tuple[int, ...] | None:
        """Chain the model's forward Linear layers into (input, *hidden, output).

        Walks registered modules in order, skipping non-forward Linears
        (FA feedback, recurrent). Returns None when the shapes don't form
        a single feedforward chain.
        """
        module_names = {id(mod): name for name, mod in self.model.named_modules()}
        linears = [
            m
            for m in self.model.modules()
            if isinstance(m, nn.Linear)
            and not any(
                marker in module_names[id(m)].lower()
                for marker in self._NON_FORWARD_LINEAR_MARKERS
            )
        ]
        if not linears:
            return None
        dims = [linears[0].in_features, linears[0].out_features]
        for layer in linears[1:]:
            if layer.in_features != dims[-1]:
                return None
            dims.append(layer.out_features)
        return tuple(dims)

    def _infer_geometry(self) -> Geometry:
        dims = self._probe_linear_dims()
        if dims is not None:
            input_dim, *hidden_dims, output_dim = dims
        elif (input_dim := getattr(self.model, "input_dim", None)) is not None and (
            output_dim := getattr(self.model, "output_dim", None)
        ) is not None:
            hidden_dims = []
        else:
            raise TypeError(
                f"Cannot infer geometry for {type(self.model).__name__}: "
                "no Linear chain and no input_dim/output_dim attributes. "
                "Register the model with explicit ontology geometry metadata."
            )
        return FeedforwardGeometry(
            GeometryConfig.feedforward(
                input_dim=input_dim,
                output_dim=output_dim,
                hidden_dims=tuple(hidden_dims),
            )
        )

    def _infer_dynamics(self) -> StateDynamics:
        # Simplified: return InstantaneousDynamics
        return InstantaneousDynamics(StateDynamicsConfig.instantaneous())

    def _infer_credit(self) -> CreditAssignment:
        # Simplified: return GradientCredit
        return GradientCredit(CreditAssignmentConfig.gradient())

    def _infer_update(self) -> ParameterUpdate:
        # Simplified: return EuclideanUpdate
        return EuclideanUpdate(ParameterUpdateConfig.euclidean())

    def validate(
        self,
        x: Tensor | None = None,
        y: Tensor | None = None,
        rtol: float | None = None,
        atol: float | None = None,
    ) -> dict[str, object]:
        """Validate the 5-D projection against the legacy model.

        Runs a forward/backward pass on both the legacy model and the adapted
        System, comparing key metrics (loss, gradients) to ensure the ontology
        projection preserves the model's learning behavior.

        Args:
            x: Input tensor. If None, generates synthetic data based on
               inferred input_dim.
            y: Target tensor. If None, generates synthetic labels based on
               inferred output_dim.
            rtol: Relative tolerance for metric comparison. If None, uses
                  family-specific tolerance from FAMILY_TOLERANCES.
            atol: Absolute tolerance for metric comparison. If None, uses
                  family-specific tolerance from FAMILY_TOLERANCES.

        Returns:
            Dictionary with validation results:
            - "passed": bool indicating if all checks passed
            - "legacy_metrics": metrics from legacy model train_step
            - "system_metrics": metrics from System train_step
            - "differences": dict of metric differences
            - "details": additional diagnostic info
        """
        # Use coordinate-specific tolerances if not explicitly provided
        if rtol is None or atol is None:
            coord_rtol, coord_atol = self._get_coordinate_tolerances()
            rtol = rtol if rtol is not None else coord_rtol
            atol = atol if atol is not None else coord_atol

        # Generate test data if not provided
        if x is None:
            input_dim = getattr(self.model, "input_dim", 10)
            x = torch.randn(4, input_dim)
        if y is None:
            output_dim = getattr(self.model, "output_dim", 3)
            y = torch.randint(0, output_dim, (x.shape[0],))

        # Ensure model is in train mode
        self.model.train()

        # Run legacy model train_step
        legacy_metrics: dict[str, object] = {}
        legacy_train_step = getattr(self.model, "train_step", None)
        if callable(legacy_train_step):
            try:
                legacy_result = legacy_train_step(x, y)
                if legacy_result is not None:
                    legacy_metrics = legacy_result  # type: ignore[assignment]
            except Exception as e:
                legacy_metrics = {"error": str(e)}
        else:
            legacy_metrics = self._standard_metrics(x, y)

        # Run System train_step
        system = self.to_system()
        system_metrics: dict[str, object] = {}
        try:
            system_metrics = system.train_step(x, y)  # type: ignore[assignment]
        except Exception as e:
            system_metrics = {"error": str(e)}

        # Compare metrics
        differences, all_passed = self._compare_metrics(
            legacy_metrics, system_metrics, rtol, atol
        )

        return {
            "passed": all_passed,
            "legacy_metrics": legacy_metrics,
            "system_metrics": system_metrics,
            "differences": differences,
            "details": {
                "rtol": rtol,
                "atol": atol,
                "input_shape": tuple(x.shape),
                "target_shape": tuple(y.shape),
                "credit_type": system.credit.config.credit_type,
                "dynamics_type": system.dynamics.config.dynamics_type,
                "topology_type": system.geometry.config.topology_type,
            },
        }

    def _standard_metrics(self, x: Tensor, y: Tensor) -> dict[str, object]:
        """Loss/accuracy for models without a ``train_step`` method."""
        from computronium.core.losses import compute_loss

        was_training = self.model.training
        self.model.eval()
        with torch.no_grad():
            logits = self.model(x)
            loss = compute_loss(nn.CrossEntropyLoss(), logits, y)
        if was_training:
            self.model.train()
        acc = (logits.argmax(-1) == y).float().mean().item()
        return {"loss": float(loss.item()), "accuracy": acc}

    @staticmethod
    def _compare_metrics(
        legacy: dict[str, object],
        system: dict[str, object],
        rtol: float,
        atol: float,
    ) -> tuple[dict[str, dict[str, object]], bool]:
        """Compare legacy and system metrics, return differences and pass status."""
        differences: dict[str, dict[str, object]] = {}
        all_passed = True

        for key in set(legacy.keys()) | set(system.keys()):
            legacy_val = legacy.get(key)
            system_val = system.get(key)
            if legacy_val is not None and system_val is not None:
                if isinstance(legacy_val, (int, float)) and isinstance(
                    system_val, (int, float)
                ):
                    diff = abs(legacy_val - system_val)
                    rel_diff = diff / (abs(legacy_val) + atol)
                    differences[key] = {
                        "legacy": legacy_val,
                        "system": system_val,
                        "abs_diff": diff,
                        "rel_diff": rel_diff,
                    }
                    if rel_diff > rtol and diff > atol:
                        all_passed = False
                elif isinstance(legacy_val, Tensor) and isinstance(system_val, Tensor):
                    diff = (legacy_val - system_val).abs().max().item()
                    differences[key] = {"abs_diff": diff}
                    if diff > atol:
                        all_passed = False
                else:
                    differences[key] = {
                        "legacy": legacy_val,
                        "system": system_val,
                        "type_mismatch": True,
                    }
                    all_passed = False
            else:
                differences[key] = {
                    "legacy": legacy_val,
                    "system": system_val,
                    "missing": True,
                }
                all_passed = False

        return differences, all_passed


class _AdaptedSystem:
    """Internal adapter wrapping a model as a System."""

    def __init__(
        self,
        substrate: Substrate,
        geometry: Geometry,
        dynamics: StateDynamics,
        credit: CreditAssignment,
        update: ParameterUpdate,
        model: nn.Module,
    ):
        self.substrate = substrate
        self.geometry = geometry
        self.dynamics = dynamics
        self.credit = credit
        self.update = update
        self._model = model
        self._optimizer: torch.optim.Optimizer | None = None
        self._kernel_backend: KernelBackend | None = None
        self.loss_fn: Callable[[Tensor, Tensor], Tensor] | None = None

    def train_step(
        self, x: Tensor, y: Tensor, **graph_kwargs: object
    ) -> dict[str, float]:
        # Delegate to kernel backend if attached
        if self._kernel_backend is not None:
            return self._kernel_backend.train_step(x, y, **graph_kwargs)
        model_train_step = cast(
            "Callable[[Tensor, Tensor], dict[str, float]] | None",
            getattr(self._model, "train_step", None),
        )
        if model_train_step is not None:
            return model_train_step(x, y)
        from computronium.core.trainer import bptt_step

        if self._optimizer is None:
            self._optimizer = torch.optim.SGD(
                self._model.parameters(), lr=self.update.config.step_size
            )
        out = bptt_step(self._model, self._optimizer, x, y)
        logits: Tensor = out["logits"]  # type: ignore[assignment]
        acc = (logits.argmax(-1) == y).float().mean().item()
        loss_raw = out["loss"]
        if not isinstance(loss_raw, int | float | Tensor):
            raise TypeError(f"bptt_step returned non-numeric loss: {type(loss_raw)!r}")
        return {"loss": float(loss_raw), "accuracy": acc}

    def forward(self, x: Tensor, *args: object, **kwargs: object) -> Tensor:
        return self._model(x, *args, **kwargs)

    def __call__(self, x: Tensor, *args: object, **kwargs: object) -> Tensor:
        return self.forward(x, *args, **kwargs)

    @property
    def training(self) -> bool:
        return self._model.training

    def train(self, mode: bool = True) -> Self:
        self._model.train(mode)
        return self

    def eval(self) -> Self:
        self._model.eval()
        return self

    def zero_grad(self, set_to_none: bool = True) -> None:
        self._model.zero_grad(set_to_none)

    def parameters(self) -> Iterator[Tensor]:
        return self._model.parameters()

    def attach_kernel_backend(self, backend: KernelBackend) -> None:
        """Attach a kernel backend for accelerated training."""
        backend.bind_system(self)  # type: ignore[arg-type]
        self._kernel_backend = backend

    def detach_state(self) -> None:
        """Truncate the graph the geometry carries between per-step updates."""
        detach = getattr(self._model, "detach_state", None)
        if callable(detach):
            detach()

    @property
    def device(self) -> torch.device:
        """Return the device where parameters are located (nn.Module compat)."""
        return next(self._model.parameters()).device

    def to(self, device: str | torch.device) -> Self:
        """Move the model to a device (nn.Module compat)."""
        self._model.to(device)
        return self

    def to_spec(self) -> dict[str, object]:
        return {
            "schema_version": "1.0",
            "substrate": self.substrate.config.__dict__,
            "geometry": self.geometry.config.__dict__,
            "dynamics": self.dynamics.config.__dict__,
            "credit": self.credit.config.__dict__,
            "update": self.update.config.__dict__,
        }

    @classmethod
    def from_spec(
        cls, spec: dict[str, object]
    ) -> System[Substrate, Geometry, StateDynamics, CreditAssignment, ParameterUpdate]:
        raise NotImplementedError("Cannot reconstruct adapted system from spec")
