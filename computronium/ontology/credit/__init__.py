"""Layer 4: CreditAssignment — Error Routing & Pseudo-Gradients."""

from __future__ import annotations

import zlib
from abc import abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar, Literal, Protocol, cast, runtime_checkable

import torch
from torch import Tensor, nn

from computronium.core.identity_card import AlgorithmIdentityCard
from computronium.core.losses import (
    class_one_hot,
    cross_entropy,
    mean_squared_error,
    one_hot_like,
)
from computronium.ontology._utils import (
    PoolContext,
    _acts_list,
    _block_transition_acts,
    _fixed_random_matrix,
    _learnable_weight_names,
    _propagate_targets,
    _weight_acts,
    apply_norm,
    output_target,
    pool_context_of,
)
from computronium.ontology.credit._base import (
    FeedbackMatrixMixin,
    InertZerosMixin,
    LearnedFeedbackMixin,
    TileFeedbackMixin,
)
from computronium.ontology.credit._base import (
    Phase as Phase,
)
from computronium.ontology.credit._base import (
    StatefulCredit as StatefulCredit,
)
from computronium.ontology.credit._hybrid import HybridCredit as HybridCredit
from computronium.ontology.credit._local import (
    LocalSupervisionCredit as LocalSupervisionCredit,
)
from computronium.ontology.credit._temporal import (
    EligibilityPropCredit as EligibilityPropCredit,
)
from computronium.ontology.credit._temporal import (
    RTRLReference as RTRLReference,
)
from computronium.ontology.credit._temporal import (
    UnbiasedOnlineRTRLCredit as UnbiasedOnlineRTRLCredit,
)
from computronium.ontology.dynamics._state import state_dual_vars, state_energy

if TYPE_CHECKING:
    from collections.abc import Mapping

    from computronium.ontology.dynamics._state import SettableState
    from computronium.ontology.geometry import (
        Geometry,
        TileBlockGeometry,
        TransformerGeometry,
    )
    from computronium.ontology.geometry import (
        _TransformerBlock as TransformerBlock,
    )
    from computronium.ontology.substrate import Substrate
    from computronium.ontology.update import StatefulUpdate


def tf_blocks(geometry: TransformerGeometry) -> list[TransformerBlock]:
    """The transformer's blocks with their element type recovered.

    ``blocks`` is an untyped ``nn.ModuleList``, so iterating it yields
    ``Module`` and every ``block.ln1`` reads as an unknown attribute. One
    narrow here is cheaper than four casts at the use sites.
    """
    return cast("list[TransformerBlock]", list(geometry.blocks))


def _is_transformer(geometry: Geometry) -> bool:
    """Whether the geometry is the causal transformer.

    The import is local: the ontology's geometry layer imports this
    module, so a module-level import would close the cycle.
    """
    from computronium.ontology.geometry import TransformerGeometry

    return isinstance(geometry, TransformerGeometry)


def _pool_context(geometry: Geometry) -> PoolContext | None:
    """``(node → graph, nodes per graph, mean)`` when the readout pools nodes.

    A graph readout that pools its node stack before the head breaks the
    layered FA contract (node-sized acts, batch-sized error). One source:
    ``_utils.pool_context_of``, shared with the settle kernel (TODO136 F11).
    """
    return pool_context_of(geometry)


def _cell_readout_shape(geometry: Geometry) -> tuple[int, int] | None:
    """``(channels, cells)`` when the readout consumes a flattened cell grid.

    Cell-mode acts live in rows ``[B*H*W, features]`` but the readout runs on
    ``[B, C*H*W]``, so a layered feedback chain cannot span the two. The
    geometry that folds its readout error back to cells advertises the split;
    everything else returns None.
    """
    reader = getattr(geometry, "cell_readout_shape", None)
    if not callable(reader):
        return None
    return cast("tuple[int, int]", reader())


def _fold_cell_targets(
    acts: list[Tensor],
    y: Tensor,
    weight_names: list[str],
    geometry: Geometry,
    cells: tuple[int, int],
) -> tuple[Tensor, Tensor, Tensor] | None:
    """One-hot target folded from the readout back onto cell rows.

    Returns ``(output target [B, classes], state target [B*H*W, C], hidden
    target [B*H*W, hidden])``, or None when the act chain is not the declared
    cell-mode shape (perceived, hidden, delta, state, logits). The readout
    consumes the sample-mode flattened state, so its target folds to one row
    per cell; the delta weight then passes those targets to the hidden act.
    """
    channels, n_cells = cells
    batch = acts[-1].shape[0]
    if len(acts) != 5 or len(weight_names) != 3:
        return None
    if acts[-2].shape != (batch, channels * n_cells):
        return None
    out_target = class_one_hot(y, acts[-1])
    state_target = (
        (out_target @ geometry.params[weight_names[2]])
        .view(batch, channels, n_cells)
        .permute(0, 2, 1)
        .reshape(-1, channels)
    )
    hidden_target = state_target @ geometry.params[weight_names[1]]
    return out_target, state_target, hidden_target


# ============================================================
# CreditAssignment Configuration
# ============================================================


CreditNormMode = Literal["none", "relative", "rms", "beta_adaptive", "spectral"]


@dataclass(frozen=True, slots=True)  # ruff: ignore[too-many-public-methods]
class CreditAssignmentConfig:
    """Configuration for credit assignment.

    Attributes:
        credit_type: "thermodynamic_contrast", "random_projections",
            "local_goodness", "temporal_trace", "target_inversion"
        beta: Nudge strength (for thermodynamic contrast)
        credit_norm: Per-layer credit-signal normalization (TODO12 A4,
            RESEARCH4 Lever 1 — "Muon applied to the backward signal").
            Applied at pseudo-gradient formation: ``relative`` rescales
            each layer's gradient by its settled error magnitude
            ε = (free − nudged)/β; ``rms`` rescales to unit RMS per
            layer; ``beta_adaptive`` is the ePC-native per-layer β
            tuning (unit-scale error, Fix-2 option 2); ``spectral``
            rescales matrix gradients to spectral radius 1 (Fix-2
            option 3). Zeros stay zeros — never fabricates signal.
        feedback_matrix: Optional fixed feedback matrix
            (for random projections)
        local_objective: Local-credit algorithm selection (for
            local_goodness): "ff" runs the Forward-Forward layer-local
            goodness contrast (no inverse pass); "lemma" runs the
            LEMMA per-layer error-modulated update (output differential
            routed through fixed random inverse projections)
        orthogonal_init: Initialize feedback matrices with orthogonal weights
        feedback_scale: Scaling factor for feedback matrices
        readout_error: Augment the FF goodness contrast with CE on the
            free output logits (the "FF hybrid"): pure FF's norm-contrast
            is error-blind — no term sees the target — which refutes it
            on tasks whose difficulty is the output mapping (LM: flat at
            chance across beta/lr/ctx). The readout CE carries the target
            through the shared autograd graph; hidden layers keep the
            layer-local objective
        a_plus: STDP potentiation amplitude (for temporal_trace)
        a_minus: STDP depression amplitude (for temporal_trace)
        tau: STDP time constant (for temporal_trace, legacy)
        tau_pre: STDP pre-synaptic trace time constant (for timing-asymmetric STDP)
        tau_post: STDP post-synaptic trace time constant (for timing-asymmetric STDP)
        learned_feedback: Train the PEPITA inverse projections B as
            credit-internal state via a transport-free reconstruction
            objective (TODO12 B1, RESEARCH4 Fix 1a): each B_i is regressed
            (closed-form ridge, autograd-free) to map the broadcast output
            error e₁ back into the post-synaptic activity space of its
            weight, EMA-blended at ``feedback_lr`` every
            ``feedback_update_every`` steps. Never reads forward weights
            (the L3 transport lock is the guard — B0's legacy-AdaptiveFA
            defect is not inherited)
        adaptive_feedback: Apply the Adaptive-FA rule
            B_i ← B_i + feedback_lr·δ_{i+1}ᵀ a_i on the layered chain
            (the factory's ``create_native_fa_adaptive`` arm). Fixed
            random projections when False.
        fixed_random_inverse: Walk the target with a fixed random inverse
            B_l (seeded by the weight name) instead of ``W_lᵀ``: transpose
            feedback vanishes on vision, and the learned inverse is worse at
            full training. The difference-target correction is kept, so the
            walk is ``t_l = a_l + (t_{l+1} − a_{l+1}) @ B_l`` with B_l
            frozen after its deterministic draw.
        reconstruction_correction: Walk the target with the forward map's own
            reconstruction instead of ``W_lᵀ`` or a random draw: ``B_l`` is
            the polar factor ``U Vᵀ`` of ``W_l = U Σ Vᵀ``, the exact inverse
            ``U Σ⁻¹ Vᵀ`` whitened to unit gain. It carries the weight's
            directions without its spectrum, so the walk stays contractive
            the way a random orthogonal draw does — the two boxes differ
            only in where B points, not in how much it amplifies.
        reconstruction_rank: Singular triplets kept by
            ``reconstruction_correction`` (0 = the full spectrum).
        feedback_lr: EMA rate toward the ridge solution (learned_feedback)
        feedback_update_every: Steps between learned-feedback updates
        label_dim: Width of the trailing label channel the credit reads as its
            target (0 = the credit reads no label channel)
        label_channel: The credit reads its target from the last ``label_dim``
            input features — a one-hot label the harness appends — instead of
            from a phase contrast. The kernel widens the input layer by
            ``label_dim`` and augments every batch; inference sweeps the
            candidates. Set by the credit's own config classmethod, never
            swept: the channel width is the task's class count.
    homeostatic_target: Target row-norm for homeostatic synaptic
        scaling (timing-asymmetric STDP)
    homeostatic_scaling: Gate the homeostatic synaptic-scaling term on
        the timing-asymmetric STDP path (False = naive unconstrained
        rule, F2's collapse regime)
    """

    credit_type: str
    beta: float
    feedback_matrix: Tensor | None
    local_objective: Literal["ff", "lemma"]
    orthogonal_init: bool
    feedback_scale: float
    readout_error: bool = False
    credit_norm: CreditNormMode = "none"
    a_plus: float = 1.0
    a_minus: float = 1.0
    tau: float = 20.0
    tau_pre: float = 0.9
    tau_post: float = 0.9
    homeostatic_target: float = 1.0
    homeostatic_scaling: bool = False
    learned_feedback: bool = False
    adaptive_feedback: bool = False
    fixed_random_inverse: bool = False
    reconstruction_correction: bool = False
    reconstruction_rank: int = 0
    feedback_lr: float = 0.05  # measured insane at 0.5 (‖B‖ collapse, TODO12b H6)
    feedback_update_every: int = 1
    train_biases: bool = False
    label_dim: int = 0
    label_channel: bool = False
    ema_beta: float = 0.99
    stream_norm: bool = True
    contrast_threshold: float = 2.0
    contrast_objective: Literal["gate", "hinge"] = "gate"
    readout_scale: float = 1.0
    sequential_lr: float = 0.0
    grad_clip: float = 1.0  # Per-parameter gradient clipping for pseudo-gradients
    split_layer: int = -1  # Hybrid: stack index where the head starts (-1 auto)
    trunk_lr: float = 1.0  # Hybrid: trunk step multiplier (decoupled trunk LR)
    estimator_samples: int = 8  # Forward tangents, score samples, or FD pairs
    fd_step: float = 1e-2  # Zeroth-order finite-difference step
    aux_head_scale: float = 0.1  # Local-supervision aux head scale
    trace_decay: float = 0.9  # e-prop eligibility-trace decay α
    uoro_seed: int = 0  # UORO's sign/row draw sequence
    requires_sequence: bool = False  # The credit reads x (time, batch, input)

    @classmethod
    def local_contrastive(
        cls,
        *,
        label_dim: int = 10,
        ema_beta: float = 0.99,
        stream_norm: bool = True,
        contrast_threshold: float = 2.0,
        contrast_objective: Literal["gate", "hinge"] = "gate",
        readout_scale: float = 1.0,
        sequential_lr: float = 0.0,
    ) -> CreditAssignmentConfig:
        """Per-layer recomputed FF contrast with EMA-magnitude normalization.

        The O(1)-peak-memory forward-local class (TODO13b W2). Contract:
        inputs must be **label-augmented** (last ``label_dim`` features =
        the one-hot target; b4/`scripts/probes/w2_ema_rung.py` pattern) —
        the good/bad contrast lives in the input label channel, NOT in
        the FREE/NUDGED phases (which are structurally identical at hidden
        layers under instantaneous settle — verified 2026-09-07: hidden
        max|free−nudged| = 0.0 exactly). The output readout layer trains
        on local CE; hidden layers on the softplus-gated goodness
        contrast; every pseudo-gradient is EMA-normalized (the probe-
        confirmed repair for the instantaneous-norm depth collapse).

        ``sequential_lr``: Hinton within-batch layer propagation. When > 0,
        each hidden layer's EMA-normalized update is applied to the
        credit's recompute view before later layers' inputs are formed —
        the b4/`w2_ema_rung` recipe, and the load-bearing mechanism for
        depth (Jacobi ordering collapses d4 0.757 → 0.27, d8 0.512 → 0.14,
        measured 2026-09-07). Must equal the update rule's step size;
        ``0`` gives simultaneous (Jacobi) ordering.

        ``contrast_objective``: ``gate`` = softplus(θ − ΔG) — a layer whose
        goodness contrast inverts (ΔG < −θ) gets exactly zero gradient and
        freezes (the W0 gate-shutdown mechanism, 2026-09-07). ``hinge`` =
        softplus(θ − |ΔG|) — sign-inverted layers keep training until the
        absolute contrast clears θ.
        """
        return cls(
            credit_type="local_contrastive",
            beta=0.5,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            readout_error=True,
            credit_norm="none",
            label_dim=label_dim,
            label_channel=True,
            ema_beta=ema_beta,
            stream_norm=stream_norm,
            contrast_threshold=contrast_threshold,
            contrast_objective=contrast_objective,
            readout_scale=readout_scale,
            sequential_lr=sequential_lr,
        )

    @classmethod
    def thermodynamic_contrast(
        cls,
        *,
        beta: float = 0.5,
        feedback_matrix: Tensor | None = None,
        local_objective: Literal["ff", "lemma"] = "ff",
        orthogonal_init: bool = False,
        feedback_scale: float = 0.01,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        return cls(
            credit_type="thermodynamic_contrast",
            beta=beta,
            feedback_matrix=feedback_matrix,
            local_objective=local_objective,
            orthogonal_init=orthogonal_init,
            feedback_scale=feedback_scale,
            credit_norm=credit_norm,
        )

    @classmethod
    def random_projections(
        cls,
        *,
        beta: float = 0.5,
        feedback_matrix: Tensor | None = None,
        local_objective: Literal["ff", "lemma"] = "ff",
        orthogonal_init: bool = False,
        feedback_scale: float = 0.01,
        adaptive_feedback: bool = False,
    ) -> CreditAssignmentConfig:
        """Random-projection feedback credit (FA/DFA family).

        Warning: this config's ``credit_type`` is only honored by
        ``RandomProjectionsCredit``. Handing it to ``LocalGoodnessCredit``
        silently runs pure FF — the feedback channel is inert there
        (measured 2026-09-07: byte-identical to the ff rung at
        feedback_scale {1e-3, 0.01, 1, 10}).

        Second inertness mode (measured 2026-09-07, W1 lattice cell): on
        geometries whose settle stream omits the raw input or whose
        weight order is not transition-ordered (spatial-lattice family),
        the layered FA contract cannot chain and the credit returns
        all-zeros — a no-op run, indistinguishable from a trained
        failure. Validate the channel is live (rp rows differing from
        the no-training baseline) before reading rp cells on any new
        geometry.
        """
        return cls(
            credit_type="random_projections",
            beta=beta,
            feedback_matrix=feedback_matrix,
            local_objective=local_objective,
            orthogonal_init=orthogonal_init,
            feedback_scale=feedback_scale,
            adaptive_feedback=adaptive_feedback,
        )

    @classmethod
    def local_goodness(  # ruff: ignore[too-many-arguments] (config mirrors the knobs)
        cls,
        *,
        beta: float = 0.5,
        feedback_matrix: Tensor | None = None,
        local_objective: Literal["ff", "lemma"] = "ff",
        orthogonal_init: bool = False,
        feedback_scale: float = 0.01,
        readout_error: bool = False,
        credit_norm: CreditNormMode = "none",
        learned_feedback: bool = False,
        feedback_lr: float = 0.05,
        feedback_update_every: int = 1,
    ) -> CreditAssignmentConfig:
        return cls(
            credit_type="local_goodness",
            readout_error=readout_error,
            credit_norm=credit_norm,
            learned_feedback=learned_feedback,
            feedback_lr=feedback_lr,
            feedback_update_every=feedback_update_every,
            beta=beta,
            feedback_matrix=feedback_matrix,
            local_objective=local_objective,
            orthogonal_init=orthogonal_init,
            feedback_scale=feedback_scale,
        )

    @classmethod
    def temporal_trace(  # ruff: ignore[too-many-arguments] (config mirrors the STDP knobs)
        cls,
        *,
        beta: float = 0.5,
        feedback_matrix: Tensor | None = None,
        local_objective: Literal["ff", "lemma"] = "ff",
        orthogonal_init: bool = False,
        feedback_scale: float = 0.01,
        a_plus: float = 1.0,
        a_minus: float = 0.5,
        tau: float = 20.0,
        tau_pre: float = 0.9,
        tau_post: float = 0.9,
        homeostatic_scaling: bool = False,
        homeostatic_target: float = 1.0,
        grad_clip: float = 1.0,
    ) -> CreditAssignmentConfig:
        """Potentiation/depression weights must differ: the rate-coded
        surrogate correlates the same (pre, post) activity pair in both
        directions, so ``a_plus == a_minus`` yields an identically-zero
        pseudo-gradient.

        For timing-asymmetric STDP (when spike rasters are available),
        ``tau_pre`` and ``tau_post`` control the exponential decay of the
        pre- and post-synaptic eligibility traces.
        """
        return cls(
            credit_type="temporal_trace",
            beta=beta,
            feedback_matrix=feedback_matrix,
            local_objective=local_objective,
            orthogonal_init=orthogonal_init,
            feedback_scale=feedback_scale,
            a_plus=a_plus,
            a_minus=a_minus,
            tau=tau,
            tau_pre=tau_pre,
            tau_post=tau_post,
            homeostatic_scaling=homeostatic_scaling,
            homeostatic_target=homeostatic_target,
            grad_clip=grad_clip,
        )

    @classmethod
    def target_inversion(  # ruff: ignore[too-many-arguments] (config mirrors the knobs)
        cls,
        *,
        beta: float = 0.5,
        feedback_matrix: Tensor | None = None,
        local_objective: Literal["ff", "lemma"] = "ff",
        orthogonal_init: bool = False,
        feedback_scale: float = 0.01,
        learned_feedback: bool = False,
        adaptive_feedback: bool = False,
        fixed_random_inverse: bool = False,
        reconstruction_correction: bool = False,
        reconstruction_rank: int = 0,
        feedback_lr: float = 0.05,
        feedback_update_every: int = 1,
    ) -> CreditAssignmentConfig:
        """Target propagation, optionally with a learned or random inverse.

        ``learned_feedback`` replaces the transpose walk with a per-layer
        inverse regressed from the settled activations, so the backward map is
        no longer ``Wᵀ`` (Difference Target Propagation; Lee et al. 2015).
        The inverse is EMA-blended at ``feedback_lr`` every
        ``feedback_update_every`` steps; ``adaptive_feedback`` selects the
        Adaptive-FA reconstruction rule instead of the ridge solve.
        ``fixed_random_inverse`` freezes the per-layer map at its deterministic
        random draw: the transpose walk is replaced by a random B, and no
        reconstruction update runs. ``reconstruction_correction`` freezes it at
        the weight's own polar factor instead, so the walk carries the forward
        map's directions at the same unit gain. The default box stays
        transpose, so a coordinate that does not name a switch measures the
        original law.
        """
        return cls(
            credit_type="target_inversion",
            beta=beta,
            feedback_matrix=feedback_matrix,
            local_objective=local_objective,
            orthogonal_init=orthogonal_init,
            feedback_scale=feedback_scale,
            learned_feedback=learned_feedback,
            adaptive_feedback=adaptive_feedback,
            fixed_random_inverse=fixed_random_inverse,
            reconstruction_correction=reconstruction_correction,
            reconstruction_rank=reconstruction_rank,
            feedback_lr=feedback_lr,
            feedback_update_every=feedback_update_every,
        )

    @classmethod
    def homeostatic(
        cls,
        *,
        beta: float = 0.5,
        feedback_matrix: Tensor | None = None,
        local_objective: Literal["ff", "lemma"] = "ff",
        orthogonal_init: bool = False,
        feedback_scale: float = 0.01,
    ) -> CreditAssignmentConfig:
        return cls(
            credit_type="homeostatic",
            beta=beta,
            feedback_matrix=feedback_matrix,
            local_objective=local_objective,
            orthogonal_init=orthogonal_init,
            feedback_scale=feedback_scale,
        )

    @classmethod
    def pepita(
        cls,
        *,
        gamma: float = 0.05,
        feedback_matrix: Tensor | None = None,
        grad_clip: float = 1.0,
    ) -> CreditAssignmentConfig:
        """Published PEPITA (Dellaferrera & Kreiman 2022, arXiv 2201.11665).

        Input-modulated second pass: δ = y − softmax(logits₁) is projected
        into input space through ONE fixed random B (out×in),
        x̃ = x + γ·δBᵀ, and the update is the exact autograd gradient of
        CE(f(x̃), y). NOT the per-layer closed-form mode of
        ``local_objective="lemma"`` (LEMMA) — that family is
        mechanism-bound closed (TODO15 §12). γ is the sensitive knob:
        parity with BP holds at γ=0.05 (0.884 vs 0.890, 3 seeds) and
        degrades monotonically toward γ=0.5.
        """
        return cls(
            credit_type="pepita",
            beta=0.5,
            feedback_matrix=feedback_matrix,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=gamma,
            grad_clip=grad_clip,
        )

    @classmethod
    def hybrid(
        cls,
        *,
        split_layer: int = -1,
        gamma: float = 0.05,
        feedback_matrix: Tensor | None = None,
        train_biases: bool = False,
        trunk_lr: float = 1.0,
        grad_clip: float = 1.0,
        orthogonal_init: bool = False,
        learned_feedback: bool = False,
        feedback_lr: float = 0.05,
    ) -> CreditAssignmentConfig:
        """Lockstep-local trunk + exact-gradient head (TODO93 T3b).

        ``split_layer`` indexes the geometry's layer stack and must land on a
        Linear; ``-1`` places the head on the last two Linears. γ is the
        trunk's input-modulation scale (the PEPITA knob, parity at 0.05), and
        the head keeps exact autograd gradients. ``trunk_lr`` multiplies the
        trunk's pseudo-gradients only (T6e): under one Euclidean step size it
        is a decoupled trunk learning rate, so the trunk and the head do not
        share a scale.

        ``orthogonal_init``/``learned_feedback`` are the trunk's direction
        (T6f): an orthonormalized draw, or a ridge fit of B to the batch's
        boundary error (``feedback_lr`` is its EMA rate).
        """
        return cls(
            credit_type="hybrid",
            beta=0.5,
            feedback_matrix=feedback_matrix,
            local_objective="ff",
            orthogonal_init=orthogonal_init,
            learned_feedback=learned_feedback,
            feedback_lr=feedback_lr,
            feedback_scale=gamma,
            split_layer=split_layer,
            trunk_lr=trunk_lr,
            train_biases=train_biases,
            grad_clip=grad_clip,
        )

    @classmethod
    def gradient(
        cls,
        *,
        beta: float = 0.5,
        feedback_matrix: Tensor | None = None,
        local_objective: Literal["ff", "lemma"] = "ff",
        orthogonal_init: bool = False,
        feedback_scale: float = 0.01,
        train_biases: bool = False,
    ) -> CreditAssignmentConfig:
        return cls(
            credit_type="gradient",
            beta=beta,
            feedback_matrix=feedback_matrix,
            local_objective=local_objective,
            orthogonal_init=orthogonal_init,
            feedback_scale=feedback_scale,
            train_biases=train_biases,
        )

    @classmethod
    def forward_tangent(
        cls,
        *,
        estimator_samples: int = 8,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """Unbiased pathwise estimate from random forward-mode tangents."""
        return cls(
            credit_type="forward_tangent",
            beta=0.5,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
            estimator_samples=estimator_samples,
        )

    @classmethod
    def score_function(
        cls,
        *,
        estimator_samples: int = 32,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """Unbiased score-function estimate of an expected task loss."""
        return cls(
            credit_type="score_function",
            beta=0.5,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
            estimator_samples=estimator_samples,
        )

    @classmethod
    def zeroth_order(
        cls,
        *,
        estimator_samples: int = 8,
        fd_step: float = 1e-2,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """Gradient-free SPSA estimate from two forward evaluations per pair."""
        return cls(
            credit_type="zeroth_order",
            beta=0.5,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
            estimator_samples=estimator_samples,
            fd_step=fd_step,
        )

    @classmethod
    def settle_aware_estimator(
        cls,
        *,
        estimator_samples: int = 8,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """Unbiased forward-mode estimate read at the settled free output."""
        return cls(
            credit_type="settle_aware_estimator",
            beta=0.5,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
            estimator_samples=estimator_samples,
        )

    @classmethod
    def diffusion_estimator(
        cls,
        *,
        beta: float = 0.5,
        estimator_samples: int = 8,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """Implicit stationary-mean estimate for a diffusion settle."""
        return cls(
            credit_type="diffusion_estimator",
            beta=beta,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
            estimator_samples=estimator_samples,
        )

    @classmethod
    def surrogate(
        cls,
        *,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """Straight-through surrogate for a hard top-k selection."""
        return cls(
            credit_type="surrogate",
            beta=0.5,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
        )

    @classmethod
    def pc_alm(
        cls,
        *,
        beta: float = 0.5,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """PC-ALM local credit assignment (Seely & Gould 2026, arXiv:2605.31022).

        Uses the dual variables λ from PCALMDynamics to compute local Hebbian
        updates: ΔW_l = -λ_l @ h_{l-1}^T / (batch * beta_dual).

        The dual variables are computed by PCALMDynamics during the primal-dual
        relaxation and stored in the free-phase state's metrics["dual_vars"].

        Args:
            beta: Dual learning rate scale (beta_dual in the paper)
            credit_norm: Per-layer credit normalization mode
        """
        return cls(
            credit_type="pc_alm",
            beta=beta,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
        )

    @classmethod
    def local_supervision(
        cls,
        *,
        aux_head_scale: float = 0.1,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """Deep local supervision: one auxiliary head per hidden layer."""
        return cls(
            credit_type="local_supervision",
            beta=0.5,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
            aux_head_scale=aux_head_scale,
        )

    @classmethod
    def eligibility_prop(
        cls,
        *,
        trace_decay: float = 0.9,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """e-prop: a decaying eligibility trace over a recurrent geometry."""
        return cls(
            credit_type="eligibility_prop",
            beta=0.5,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
            trace_decay=trace_decay,
            requires_sequence=True,
        )

    @classmethod
    def unbiased_rtrl(
        cls,
        *,
        uoro_seed: int = 0,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """UORO: the unbiased rank-1 factored Jacobian over a recurrent cell."""
        return cls(
            credit_type="unbiased_rtrl",
            beta=0.5,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
            uoro_seed=uoro_seed,
            requires_sequence=True,
        )

    @classmethod
    def rtrl_reference(
        cls,
        *,
        credit_norm: CreditNormMode = "none",
    ) -> CreditAssignmentConfig:
        """Exact RTRL: the parity reference for the temporal credits."""
        return cls(
            credit_type="rtrl_reference",
            beta=0.5,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
            credit_norm=credit_norm,
            requires_sequence=True,
        )

    @classmethod
    def hyperparameters(cls, _primitive_name: str = "") -> dict[str, object]:
        """Hyperparameter ranges owned by the credit_assignment axis.

        These are the knobs the credit config reads. The sweep unions the
        hyperparameters() of all primitives named by a coordinate.

        Args:
            primitive_name: The specific credit primitive name for availability predicates.
        """
        from computronium.experiment.legality.dsl import expr_from_string

        return {
            "beta": {
                "domain": (1e-3, 1.0, "log"),
                "availability": expr_from_string(
                    'credit in ["thermodynamic_contrast", "pc_alm"]'
                ),
            },
            # The axis's ladder: declared by every credit primitive's row but
            # accepted by seven, measured 2026-12-07 -- ``beta`` was the same
            # shape of choice and was inactive for six (30 illegal rows), and
            # ``gamma`` was not a parameter at all (10 inert cells), so the
            # axis declares the one knob it ladders instead of taking a first
            # float (TODO127 D18).
            "feedback_scale": {"domain": (1e-3, 10.0, "log"), "primary": True},
            "credit_norm": {
                "domain": ["none", "relative", "rms", "beta_adaptive", "spectral"]
            },
            "local_objective": {"domain": ["ff", "lemma"]},
            "orthogonal_init": {"domain": [True, False]},
            "readout_error": {"domain": [True, False]},
            "learned_feedback": {"domain": [True, False]},
            "adaptive_feedback": {"domain": [True, False]},
            "fixed_random_inverse": {"domain": [True, False]},
            "reconstruction_correction": {"domain": [True, False]},
            "reconstruction_rank": {"domain": (1, 128, "int")},
            "feedback_lr": {"domain": (1e-3, 0.5, "log")},
            "feedback_update_every": {"domain": (1, 10, "int")},
            "a_plus": {
                "domain": (0.1, 5.0, "linear"),
                "availability": expr_from_string('credit == "temporal_trace"'),
            },
            "a_minus": {
                "domain": (0.1, 5.0, "linear"),
                "availability": expr_from_string('credit == "temporal_trace"'),
            },
            "tau_pre": {
                "domain": (0.1, 2.0, "linear"),
                "availability": expr_from_string('credit == "temporal_trace"'),
            },
            "tau_post": {
                "domain": (0.1, 2.0, "linear"),
                "availability": expr_from_string('credit == "temporal_trace"'),
            },
            "homeostatic_target": {
                "domain": (0.5, 2.0, "linear"),
                "availability": expr_from_string('credit == "temporal_trace"'),
            },
            "homeostatic_scaling": {
                "domain": [True, False],
                "availability": expr_from_string('credit == "temporal_trace"'),
            },
            "ema_beta": {
                "domain": (0.9, 0.999, "linear"),
                "availability": expr_from_string('credit == "local_contrastive"'),
            },
            "stream_norm": {
                "domain": [True, False],
                "availability": expr_from_string('credit == "local_contrastive"'),
            },
            "contrast_threshold": {
                "domain": (0.5, 10.0, "linear"),
                "availability": expr_from_string('credit == "local_contrastive"'),
            },
            "contrast_objective": {
                "domain": ["gate", "hinge"],
                "availability": expr_from_string('credit == "local_contrastive"'),
            },
            "readout_scale": {
                "domain": (0.1, 10.0, "log"),
                "availability": expr_from_string('credit == "local_contrastive"'),
            },
            "sequential_lr": {
                "domain": (0.0, 1.0, "linear"),
                "availability": expr_from_string('credit == "local_contrastive"'),
            },
            "train_biases": {
                "domain": [True, False],
                "availability": expr_from_string('credit == "gradient"'),
            },
            "estimator_samples": {
                "domain": [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024],
                "availability": expr_from_string(
                    "credit in "
                    '["forward_tangent", "score_function", "zeroth_order", '
                    '"settle_aware_estimator", "diffusion_estimator"]'
                ),
            },
            "fd_step": {
                "domain": (1e-4, 1.0, "log"),
                "availability": expr_from_string('credit == "zeroth_order"'),
            },
            "trace_decay": {
                "domain": (0.5, 1.0, "linear"),
                "availability": expr_from_string('credit == "eligibility_prop"'),
            },
            "uoro_seed": {
                "domain": (0, 1000, "int"),
                "availability": expr_from_string('credit == "unbiased_rtrl"'),
            },
        }


# ============================================================
# CreditAssignment Protocol
# ============================================================


@runtime_checkable
class CreditAssignment(Protocol):
    """How the network computes the direction of learning (pseudo-gradient).

    Uses only locally available signals to compute a gradient-like update
    direction. The five canonical types:
    - ThermodynamicContrast: (nudged - free) / beta (EqProp)
    - RandomProjections: Fixed/adaptive random feedback matrices (FA, DFA)
    - LocalGoodness: Layer-local contrastive objectives (FF, PEPITA)
    - TemporalTrace: Spike-timing correlations (STDP)
    - TargetInversion: Propagating local targets (Target Prop)

    Capabilities are declared, not assumed:
    - ``phases``: settling phases the rule consumes; the pipeline settles
      only these.
    - ``requires_autograd``: True when the rule needs autograd through
      settling (the default detached/no-grad path is bypassed only then).
    - ``error_blind``: True when no term of the rule reads the target or
      the loss, so on a supervised task it measures chance *by contract*
      — this is a declared boundary, not a bug. The success criterion
      counts error-aware credits (TODO88 N10).
    - ``free_activations``: implemented when the rule owns its free pass.
      The pipeline then calls it instead of ``forward_pass`` and never
      settles a store-all set for the FREE phase: a rule that recomputes
      what its phase reads must not be handed a set it discards (TODO93
      T6b). The returned set is the FREE phase for every reader, so a
      later phase settles from it as it would from the pipeline's forward.

    Output is a list of pseudo-gradients, one per learnable weight layer,
    matching the Geometry's parameter structure.
    """

    config: CreditAssignmentConfig

    phases: ClassVar[tuple[Phase, ...]]
    requires_autograd: ClassVar[bool]
    error_blind: ClassVar[bool]

    # A law that reads a subset of its config declares
    # ``reads(config) -> frozenset[str]``: the config dataclass is shared by
    # every credit, so a field's presence is not evidence the law reads it
    # (TODO97 S9e). A law with no such declaration reads every field it is
    # given; the reader is ``sec_ladder._law_reads``.

    @abstractmethod
    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        """Compute pseudo-gradients from the settled phase states.

        Args:
            states: Phase-keyed settled states; contains exactly the phases
                this rule declares.
            loss: Task loss at the pipeline's output state (None-safe).
            geometry: Network topology (provides layer structure)

        Returns:
            List of pseudo-gradient tensors, one per learnable weight layer
        """
        ...

    # DEFAULT METHOD — non-breaking, only overridden by LocalGoodness/TargetInversion
    def surrogate_objective(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> Tensor:
        """Compute layer-local surrogate loss for gradient checking.

        Only LocalGoodnessCredit and TargetInversionCredit override this.
        Others raise NotImplementedError.
        """
        raise NotImplementedError(
            "Surrogate objective not defined for this credit rule"
        )


class _SurrogateUndefined:
    """Shared default for credit rules without a layer-local objective.

    Implements the CreditAssignment protocol's raising default once;
    structural conformance without duplicating the body per class.
    """

    def surrogate_objective(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> Tensor:
        raise NotImplementedError(
            "Surrogate objective not defined for this credit rule"
        )


# ============================================================
# Default/Reference CreditAssignment Implementations
# ============================================================


class ThermodynamicContrast:
    """Equilibrium Propagation credit assignment: (nudged - free) / beta.

    For feedforward networks, computes parameter pseudo-gradients using the
    contrastive Hebbian rule: ΔW = (free_pre @ free_post - nudged_pre @ nudged_post) / β
    """

    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE, Phase.NUDGED)
    error_blind: ClassVar[bool] = False
    requires_autograd: ClassVar[bool] = False

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="ThermodynamicContrast",
        estimator_kind="gradient_approx",
        bias_reference="exact_tractable",
        reference_equations=(
            "Equilibrium Propagation contrastive Hebbian rule; Scellier & "
            "Bengio (2017), ΔW = (C_free − C_nudged)/β per layer"
        ),
        deviations_from_literature=(
            "contrast normalized by batch size in addition to β",
            "optional credit_norm normalization (none by default, unlike the "
            "canonical unscaled EqProp gradient)",
        ),
        objective_function="nudged free energy − free free energy (surrogate_objective returns that difference)",
        pseudo_gradient_def="ΔW_l = (free_pre_lᵀ free_post_l − nudged_pre_lᵀ nudged_post_l)ᵀ / (β·batch)",
        symmetry_requirements=(
            "reciprocal/symmetric interactions in the settle energy",
        ),
        approximation_parameters=("beta",),
        validated_limits=(
            "gradient equivalence vs BPTT cosine ≥ 0.5 (CE families), MSE families ≥ 0.6",
            "energy non-increasing on symmetric-topology settle (property-locked, Level 4)",
        ),
    )

    @classmethod
    def reads(cls, config: CreditAssignmentConfig) -> frozenset[str] | None:
        """The contrast is exact: no feedback matrix, so no ``feedback_scale``.

        Measured 2026-11-20 (S9e probe): the pseudo-gradient norm is
        bit-identical at 0.001/0.01/0.1, so the knob is inert here.
        """
        del config  # the contrast reads no feedback field, whatever it carries
        return frozenset({"beta", "credit_norm"})

    def __init__(self, config: CreditAssignmentConfig | None = None):
        self.config = config or CreditAssignmentConfig.thermodynamic_contrast()

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        free_state = states.get(Phase.FREE)
        nudged_state = states.get(Phase.NUDGED)
        if free_state is None or nudged_state is None:
            return []
        if free_state.activations is None or nudged_state.activations is None:
            return []

        free_acts = (
            free_state.activations
            if isinstance(free_state.activations, list)
            else [free_state.activations]
        )
        nudged_acts = (
            nudged_state.activations
            if isinstance(nudged_state.activations, list)
            else [nudged_state.activations]
        )

        # Tile meshes: per-transition block contrast scattered to per-edge
        # weights (R11.1.4).
        if (
            block_geometry := _block_transition_acts(free_acts, geometry)
        ) is not None and (len(nudged_acts) == len(free_acts)):
            batch = free_acts[0].shape[0]
            block_grads = [
                (
                    free_acts[i].T @ free_acts[i + 1]
                    - nudged_acts[i].T @ nudged_acts[i + 1]
                ).T
                / self.config.beta
                / batch
                for i in range(len(free_acts) - 1)
            ]
            eps = [
                (free_acts[i + 1] - nudged_acts[i + 1]) / self.config.beta
                for i in range(len(free_acts) - 1)
            ]
            return block_geometry.scatter_block_grads(
                apply_norm(block_grads, self.config.credit_norm, eps)
            )

        weight_names = _learnable_weight_names(geometry.params)
        n_layers = len(free_acts) - 1
        eps = [
            (free_acts[i + 1] - nudged_acts[i + 1]) / self.config.beta
            for i in range(n_layers)
        ]
        grads = []
        # Contrastive Hebbian gradients per weight matrix; activations are
        # ordered [input, hidden1, ..., output].
        for i in range(min(n_layers, len(weight_names))):
            contrast = (
                (
                    free_acts[i].T @ free_acts[i + 1]
                    - nudged_acts[i].T @ nudged_acts[i + 1]
                )
                / self.config.beta
                / free_acts[i].shape[0]
            )
            grads.append(contrast.T)
        # A recurrent self-connection's pre- and post-activation are the same
        # settled hidden state, so its contrast is (h_free h_freeᵀ −
        # h_nudged h_nudgedᵀ). Emitting it is the credit's contract: one
        # pseudo-gradient per learnable weight, including the recurrent one.
        for name in weight_names[len(grads) :]:
            if name != "recurrent_weight":
                raise RuntimeError(
                    "ThermodynamicContrast: no contrast rule for learnable "
                    f"weight {name!r}; the rule would silently skip it"
                )
            free_h = free_acts[-2]
            nudged_h = nudged_acts[-2]
            contrast = (
                (free_h.T @ free_h - nudged_h.T @ nudged_h)
                / self.config.beta
                / free_h.shape[0]
            )
            grads.append(contrast.T)
            eps.append((free_h - nudged_h) / self.config.beta)
        return apply_norm(grads, self.config.credit_norm, eps)

    def surrogate_objective(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> Tensor:
        """Surrogate objective for EqProp: negative free energy difference."""
        free_energy = state_energy(free_state)
        nudged_energy = state_energy(nudged_state)
        if free_energy is not None and nudged_energy is not None:
            return torch.as_tensor(nudged_energy - free_energy)
        return torch.tensor(0.0)


# Alias for backwards compatibility with README/docs
ThermodynamicContrastCredit = ThermodynamicContrast


class RandomProjectionsCredit(FeedbackMatrixMixin, TileFeedbackMixin, InertZerosMixin):
    """Fixed random feedback pathways (FA/DFA) with an autograd readout.

    Top error δ_L = ∂L/∂a_L via autograd on the task loss (no weight
    transport at the readout), propagated down through FIXED random
    through their own fixed feedback. When the settle graph is unavailable
    the signal is zeros — never fabricated noise.
    """

    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE, Phase.NUDGED)
    error_blind: ClassVar[bool] = False
    requires_autograd: ClassVar[bool] = True

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="RandomProjectionsCredit",
        estimator_kind="gradient_approx",
        bias_reference="exact_tractable",
        reference_equations=(
            "Feedback Alignment / Direct Feedback Alignment; Lillicrap et "
            "al. (2016), Nøkland (2016): δ_i = δ_{i+1} @ B_i, fixed random B"
        ),
        deviations_from_literature=(
            "output-layer error taken by autograd on the task loss (DFA "
            "variant), not the pure FA single-random-B form",
            "recurrent self-connections project the last hidden layer's "
            "error through their own fixed feedback",
            "adaptive variant moves B_i ← B_i + feedback_lr·δ_{i+1}ᵀ a_i "
            "on the layered chain; the fixed arm keeps B at its init",
        ),
        objective_function="task loss (readout autograd only; hidden layers receive projected error)",
        pseudo_gradient_def="ΔW_i = δ_{i+1}ᵀ a_i / batch, δ_i = δ_{i+1} @ B_i with B_i = feedback_scale·N(0,1) fixed at first use",
        symmetry_requirements=("none (deliberately asymmetric feedback)",),
        approximation_parameters=("feedback_scale",),
        validated_limits=(
            "gradient-equivalence gates: CE families cos ≥ 0.9 (FA, DirectFA, StochasticFA)",
            "channel-liveness required per geometry: inert feedback channel "
            "returns all-zeros indistinguishable from trained failure (see "
            "CreditAssignmentConfig.random_projections docstring)",
            "cell-mode readout (NCA) folds its sample error back to B*H*W rows: "
            "digits 8x8, 20 epochs x 3 seeds, 0.8907 +/- 0.0009 vs gradient "
            "0.9231 +/- 0.0009 (TODO89 T9)",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        self.config = config or CreditAssignmentConfig.random_projections()
        self._feedback_weights: dict[str, Tensor] = {}
        self._chain_key: tuple[tuple[str, ...], tuple[int, ...]] | None = None

    def compute_pseudo_gradient(  # ruff: ignore[too-many-return-statements]
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        """Compute FA pseudo-gradients through fixed feedback matrices."""
        nudged_state = states.get(Phase.NUDGED)
        if loss is None or nudged_state is None or nudged_state.activations is None:
            return []

        acts = _acts_list(nudged_state.activations)
        weight_names = _learnable_weight_names(geometry.params)
        if len(acts) < 2 or not weight_names:
            return []

        self._sync_feedback_device(geometry)
        if not _is_transformer(geometry):
            self._init_feedback_weights(geometry, acts[-1].device)
        logits = acts[-1]
        if not logits.requires_grad:
            # Settle graph not preserved (e.g. detached settle paths): no
            # error signal exists — zeros, never fabricated signal.
            return self._inert_zeros(geometry, weight_names)

        delta_out = torch.autograd.grad(loss, logits)[0].detach()
        batch = acts[0].shape[0]

        # Tile meshes: feedback blocks assembled per transition, error
        # walked back over the block layout, grads scattered to per-edge
        # weights (R11.1.4). B_e shares its weight's shape, so the layered
        # contract (B maps act_{k+1} widths down to act_k) holds per edge.
        if (block_geometry := _block_transition_acts(acts, geometry)) is not None:
            return self._block_path(acts, delta_out, block_geometry, batch)
        if _is_transformer(geometry):
            return self._transformer_path(acts, weight_names, delta_out, geometry)
        if (pool := _pool_context(geometry)) is not None:
            return self._graph_path(acts, weight_names, delta_out, geometry, pool)
        if (cells := _cell_readout_shape(geometry)) is not None:
            return self._cell_path(acts, weight_names, delta_out, geometry, cells)
        return self._layered_path(acts, weight_names, delta_out, geometry)

    def _cell_path(
        self,
        acts: list[Tensor],
        weight_names: list[str],
        delta_out: Tensor,
        geometry: Geometry,
        cells: tuple[int, int],
    ) -> list[Tensor]:
        """FA across a cell-mode readout (NCA).

        The readout consumes the sample-mode flattened state, so the readout
        error (one row per sample) folds back to one row per cell by inverting
        the flatten. The folded error is the error at the shared cell MLP's
        output, so the per-cell pseudo-gradients sum into its single weight
        update. The update mask scales the state's Jacobian by a positive
        scalar; the fold leaves it out, so only the update's magnitude shifts
        (the direction is unchanged).
        """
        channels, n_cells = cells
        batch = delta_out.shape[0]
        if len(weight_names) != 3 or acts[-2].shape != (batch, channels * n_cells):
            return self._inert_zeros(geometry, weight_names)

        grads: list[Tensor] = [delta_out.T @ acts[-2] / batch]
        err = apply_norm(
            [delta_out @ self._feedback_weights[weight_names[-1]]],
            self.config.credit_norm,
        )[0]
        err = err.view(batch, channels, n_cells).permute(0, 2, 1).reshape(-1, channels)
        rows = err.shape[0]
        for i in range(len(weight_names) - 2, -1, -1):
            grads.append(err.T @ acts[i] / rows)
            if i:
                err = apply_norm(
                    [err @ self._feedback_weights[weight_names[i]]],
                    self.config.credit_norm,
                    [acts[i]],
                )[0]
        grads.reverse()
        return grads

    def _graph_path(
        self,
        acts: list[Tensor],
        weight_names: list[str],
        delta_out: Tensor,
        geometry: Geometry,
        pool: PoolContext,
    ) -> list[Tensor]:
        """FA across a pooled readout (graph classification).

        Node activations are pooled per graph before the head, so the error
        chain splits: the head is credited against the pooled node stack, and
        each node's error is its graph's readout error shared out by the pool's
        transpose (node-count division for a mean pool, broadcast for a sum).
        """
        n_nodes = acts[-2].shape[0]
        if pool.index.numel() != n_nodes:
            return self._inert_zeros(geometry, weight_names)

        head_weight = geometry.params[weight_names[-1]]
        pooled = pool.pool(acts[-2])
        grads: list[Tensor] = [delta_out.T @ pooled / delta_out.shape[0]]
        err = pool.share(delta_out @ head_weight)
        for i in range(len(weight_names) - 2, -1, -1):
            grads.append(err.T @ acts[i] / n_nodes)
            err = apply_norm(
                [err @ self._feedback_weights[weight_names[i]]],
                self.config.credit_norm,
                [acts[i]],
            )[0]
        grads.reverse()
        return grads

    def _init_chain_feedback(
        self,
        geometry: Geometry,
        weight_names: list[str],
        device: torch.device,
    ) -> None:
        """Fixed random feedback shaped by consecutive *error* widths.

        The MLP feedback is weight-shaped because a layer's error width
        equals the next layer's input width. The transformer's does not:
        the fused QKV projection widens the error space to 3d before the
        attention narrows it back to d, so the feedback between two
        consecutive weights is shaped by their error widths, not by
        either weight's shape.
        """
        widths = [int(geometry.params[name].shape[0]) for name in weight_names]
        key = (tuple(weight_names), tuple(widths))
        if key == self._chain_key:
            return
        self._feedback_weights.clear()
        self._chain_key = key
        for i, name in enumerate(weight_names):
            if i == 0:
                continue
            gen = torch.Generator(device=device).manual_seed(zlib.crc32(name.encode()))
            fb = torch.randn(widths[i], widths[i - 1], generator=gen, device=device)
            fb = fb * self.config.feedback_scale
            if self.config.orthogonal_init:
                torch.nn.init.orthogonal_(fb, generator=gen)
                fb = fb * self.config.feedback_scale
            self._feedback_weights[name] = fb

    def _block_path(
        self,
        acts: list[Tensor],
        delta_out: Tensor,
        geometry: TileBlockGeometry,
        batch: int,
    ) -> list[Tensor]:
        """Tile-mesh error walk over assembled feedback blocks."""
        blocks = self._assemble_tile_feedback(geometry)
        err = apply_norm([delta_out], self.config.credit_norm)[0]
        block_grads: list[Tensor] = []
        for i in range(len(acts) - 2, -1, -1):
            block_grads.append(err.T @ acts[i] / batch)
            err = apply_norm([err @ blocks[i]], self.config.credit_norm, [acts[i]])[0]
        block_grads.reverse()
        return geometry.scatter_block_grads(block_grads)

    def _layered_path(
        self,
        acts: list[Tensor],
        weight_names: list[str],
        delta_out: Tensor,
        geometry: Geometry,
    ) -> list[Tensor]:
        """Layered feedback contract: walk error back through fixed B_k.

        B_k must map the act-space of layer k+1 down to layer k.
        Tile/ragged weights (e.g. per-tile matrices not aligned with the
        act widths) break the chain — zeros, never fabricated signal.
        """
        n_trans = len(acts) - 1
        batch = acts[0].shape[0]
        for k in range(n_trans):
            b = self._feedback_weights[weight_names[k]]
            if b.shape[0] != acts[k + 1].shape[-1] or b.shape[1] != acts[k].shape[-1]:
                return self._inert_zeros(geometry, weight_names)

        # Feedback-propagated error at each act layer:
        # err_at[L] = ∂L/∂a_L; err_at[k] = err_at[k+1] @ B_k.
        # During the sweep, err is err_at[i + 1] on entering iteration i.
        grads: list[Tensor] = []
        err = apply_norm([delta_out], self.config.credit_norm)[0]
        hidden_err = err
        for i in range(n_trans - 1, -1, -1):
            grads.append(err.T @ acts[i] / batch)
            if self.config.adaptive_feedback:
                b = self._feedback_weights[weight_names[i]]
                b.add_(
                    self.config.feedback_lr * err.detach().T @ acts[i].detach() / batch
                )
            err = apply_norm(
                [err @ self._feedback_weights[weight_names[i]]],
                self.config.credit_norm,
                [acts[i]],
            )[0]
            if i == n_trans - 1:
                # Error at the last hidden layer: upstream of the recurrent
                # self-connection.
                hidden_err = err
        grads.reverse()
        for _name in weight_names[n_trans:]:
            # Recurrent self-connection at the last hidden layer: its
            # upstream error is the propagated error at that layer.
            grads.append(hidden_err.T @ acts[n_trans - 1] / batch)
        return grads

    def _transformer_path(
        self,
        acts: list[Tensor],
        weight_names: list[str],
        delta_out: Tensor,
        geometry: Geometry,
    ) -> list[Tensor]:
        """Feedback alignment over the transformer's op chain.

        The transformer's chain is not width-uniform: the fused QKV
        projection emits 3d and the attention reduces it back to d, so a
        weight's output error is NOT the next weight's input act (the
        MLP chain's ``acts[k+1]`` convention). Each weight therefore
        carries its own error width (its output width), and the feedback
        between two consecutive weights is shaped by those widths.

        Vision pools the sequence before the readout: the readout error
        lives in sample space (B, V) while the hidden acts live in
        sequence space (B*T, d). The projected sample error is shared by
        the sample's positions — the mean pool's structure.
        """
        n = len(weight_names)
        if len(acts) < n + 1:
            return self._inert_zeros(geometry, weight_names)
        pre = acts[:n]
        for name, act in zip(weight_names, pre):
            if geometry.params[name].shape[1] != act.shape[-1]:
                # The chain does not line up with the weights: the
                # feedback has no act to correlate with.
                return self._inert_zeros(geometry, weight_names)

        # err_at[L] = ∂L/∂a_L; err_at[k] = err_at[k+1] @ B_k, where B_k
        # spans the two consecutive error widths. An error whose width is
        # not the weight's output width means the parameter order is not
        # the forward order (a fused transformer's head may be built before
        # its blocks): zeros, never fabricated signal — the layered path's
        # contract.
        widths = [int(geometry.params[name].shape[0]) for name in weight_names]
        self._init_chain_feedback(geometry, weight_names, delta_out.device)
        grads: list[Tensor] = []
        err = apply_norm([delta_out], self.config.credit_norm)[0]
        for i in range(n - 1, -1, -1):
            act = pre[i]
            if err.shape[-1] != widths[i]:
                return self._inert_zeros(geometry, weight_names)
            grads.append(err.T @ act / act.shape[0])
            if i == 0:
                break
            err = apply_norm(
                [err @ self._feedback_weights[weight_names[i]]],
                self.config.credit_norm,
                [act],
            )[0]
            nxt = pre[i - 1]
            if err.shape[0] != nxt.shape[0]:
                # Sample-space error entering the sequence stream: the
                # mean pool shares one readout error across a sample's
                # positions.
                if nxt.shape[0] % err.shape[0]:
                    return self._inert_zeros(geometry, weight_names)
                err = (
                    err
                    .unsqueeze(1)
                    .expand(-1, nxt.shape[0] // err.shape[0], -1)
                    .reshape(nxt.shape[0], -1)
                )
        grads.reverse()
        return grads

    def surrogate_objective(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> Tensor:
        """Surrogate objective not defined for RandomProjectionsCredit."""
        raise NotImplementedError(
            "Surrogate objective not defined for RandomProjectionsCredit"
        )


class LocalGoodnessCredit(LearnedFeedbackMixin):
    """Layer-local contrastive credit — two realized algorithms.

    ``local_objective="ff"`` (Forward-Forward, Hinton 2022): layer-local
    goodness G_l = mean(acts_l^2); the pseudo-gradient descends
    (G_free − G_nudged) so nudged goodness increases, free goodness
    decreases. Layer-local loss, no inverse pass.

    ``local_objective="lemma"`` (LEMMA, per-layer fixed-B variant): the
    output-layer differential e₁ = nudged_out − free_out is routed back
    through fixed random inverse projections (orthogonal rows, scaled by
    ``feedback_scale``) and each weight receives ΔW ∝ −(e₁ @ Bᵀ)ᵀ a_pre
    from the modulated (nudged) pass — forward differential + inverse
    propagation modulation, closed form, no autograd through the settle.

    NAMING (TODO15 §11): this is NOT the published PEPITA algorithm
    (arXiv 2201.11665 — one input-space B, modulated *second forward
    pass*, autograd update; faithfully replicated at BP parity in
    scripts/probes/pepita_faithful_replication.py, γ=0.05). This
    per-layer closed-form variant is **LEMMA** (Layer-wise
    Error-Modulated local credit); its measured boundaries (0.306
    fixed-B, 0.107 learned-B × Muon, harvest-audited plateau) apply to
    LEMMA only.

    The two are genuinely different algorithms: FF's gradient is the
    autograd derivative of the per-layer goodness contrast; PEPITA's is a
    fixed-random-feedback error modulation. They are NOT interchangeable
    (the D13 record's byte-identical numbers were the defect this
    realization fixes).
    """

    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE, Phase.NUDGED)
    error_blind: ClassVar[bool] = False
    requires_autograd: ClassVar[bool] = True

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="LocalGoodnessCredit",
        estimator_kind="objective_local",
        bias_reference="none",
        reference_equations=(
            "Forward-Forward (Hinton 2022) for local_objective='ff'; LEMMA "
            "per-layer closed-form for 'lemma' (internal, TODO15 §11-12)"
        ),
        deviations_from_literature=(
            "ff: hidden objective is the autograd derivative of the layer "
            "goodness contrast; optional readout CE hybrid "
            "(readout_error=True) carries the target",
            "lemma: fixed random inverse projections (orthogonal rows, "
            "feedback_scale), closed form, no autograd through the settle",
        ),
        objective_function="ff: Σ_l (G_l^free − G_l^nudged) [+ readout CE]; lemma: none (closed-form modulation)",
        pseudo_gradient_def="ff: autograd of Σ (G_free − G_nudged) per layer; lemma: ΔW_l ∝ −(e₁ @ Bᵀ)ᵀ a_pre, e₁ = one_hot(y) − softmax(out) (PEPITA probability-space error)",
        symmetry_requirements=("lemma: fixed random B with orthogonal rows",),
        approximation_parameters=(
            "beta (inert for both modes)",
            "feedback_scale (lemma)",
            "readout_error",
            "credit_norm",
        ),
        validated_limits=(
            "LEMMA fixed-B × Muon 0.306 / learned-B 0.107, harvest-audited plateau (TODO15)",
            "ff: error-blind without readout_error (flat on LM) — readout CE is the target channel",
            "on short-settle coordinates the nudged goodness contrast is "
            "≈3e-3 and the rms-normalized pseudo-gradient is noise-"
            "dominated: free-loss descent ≈ 0 at matched norms (TODO18 5.1)",
        ),
    )

    @classmethod
    def reads(cls, config: CreditAssignmentConfig) -> frozenset[str] | None:
        """FF reads the goodness contrast; lemma routes the error through B.

        The probe measured the ff pseudo-gradient bit-identical at
        0.001/0.01/0.1 (TODO97 S9e), so ``feedback_scale`` binds only in
        lemma mode, where the output differential is projected through B.
        """
        if config.local_objective == "lemma":
            return None
        return frozenset({"credit_norm", "local_objective", "readout_error"})

    def __init__(self, config: CreditAssignmentConfig | None = None):
        self.config = config or CreditAssignmentConfig.local_goodness()
        self._feedback: dict[tuple[str, tuple[int, int], str, str], Tensor] = {}
        self._learned: dict[tuple[str, tuple[int, int], str, str], Tensor] = {}
        self._feedback_step = 0

    def _inverse_projection(
        self, name: str, width: int, out_dim: int, device: str, dtype
    ) -> Tensor:
        """Fixed random inverse projection B: (out_dim, width)."""
        key = (name, (out_dim, width), str(device), str(dtype))
        if key not in self._feedback:
            gen = torch.Generator(device=device)
            gen.manual_seed(zlib.crc32(name.encode()))
            b = torch.empty(out_dim, width, device=device, dtype=torch.float32)
            if self.config.orthogonal_init:
                torch.nn.init.orthogonal_(b, generator=gen)
            else:
                b.normal_(generator=gen)
            self._feedback[key] = b.to(dtype) * self.config.feedback_scale
        return self._feedback[key]

    def _learned_projection(
        self, name: str, width: int, out_dim: int, device: str, dtype
    ) -> Tensor:
        """Credit-internal learned B: (out_dim, width), same deterministic
        init as the fixed projection until the first reconstruction update."""
        key = (name, (out_dim, width), device, str(dtype))
        if key not in self._learned:
            self._learned[key] = self._inverse_projection(
                name, width, out_dim, device, dtype
            ).clone()
        return self._learned[key]

    def _update_learned_feedback(
        self,
        free_acts: list[Tensor],
        e1: Tensor,
        weight_names: list[str],
        n_trans: int,
    ) -> None:
        """Transport-free reconstruction update of the learned B matrices.

        Objective (RESEARCH4 Fix 1a): B_i maps the broadcast output error
        e₁ back into weight i's post-synaptic activity space. The ridge
        solution is the closed-form local regression post @ C ≈ e₁ with
        B_i = Cᵀ — autoencoder-style, autograd-free, reads only settled
        activations and e₁ (never ``param.data``: the L3 transport lock).
        """
        self._feedback_step += 1
        if (self._feedback_step - 1) % max(1, self.config.feedback_update_every):
            return
        for k, name in enumerate(weight_names):
            if k >= n_trans:
                continue
            post = free_acts[k + 1].detach()
            width = post.shape[-1]
            key = (name, (e1.shape[-1], width), str(post.device), str(e1.dtype))
            if key not in self._learned:
                continue
            if not (torch.isfinite(post).all() and torch.isfinite(e1).all()):
                continue  # diverged settle: skip, don't poison B
            a = post.float()
            g = a.T @ a
            lam = 1e-3 * g.diagonal().mean().clamp_min(1e-12)
            c = torch.linalg.solve(
                g + lam * torch.eye(g.shape[0], device=g.device), a.T @ e1.float()
            )
            b_new = (c.T * self.config.feedback_scale).to(e1.dtype)
            if not torch.isfinite(b_new).all():
                continue
            cur = self._learned[key]
            lr = self.config.feedback_lr
            self._learned[key] = ((1.0 - lr) * cur.float() + lr * b_new.float()).to(
                cur.dtype
            )

    @staticmethod
    def _pepita_covariate_stream(
        free_state: SettableState, nudged_acts: list[Tensor]
    ) -> tuple[list[Tensor], int]:
        """PEPITA covariate stream and its offset into the settle acts.

        Stack geometries expose the input as acts[0]; lattice/recurrent
        settles may not, so the raw input is prepended when the widths
        disagree. Each weight then takes as covariate the first
        unconsumed activation matching its in_features — monotone in
        weight order (reproduces the shipped acts[k] pairing on stack
        geometries).
        """
        stream = list(nudged_acts)
        x_in = free_state.x
        if x_in is not None and stream and x_in.shape[-1] != stream[0].shape[-1]:
            stream.insert(0, x_in)
        return stream, len(stream) - len(nudged_acts)

    def _pepita_projection(
        self, name: str, width: int, e1: Tensor, learned: bool, ref: Tensor | None
    ) -> Tensor:
        """Fixed/learned feedback projection of the output error, then
        credit normalization against the covariate reference."""
        out_dim = e1.shape[1]
        if learned:
            b = self._learned_projection(name, width, out_dim, str(e1.device), e1.dtype)
        else:
            b = self._inverse_projection(name, width, out_dim, str(e1.device), e1.dtype)
        return apply_norm(
            [e1 @ b], self.config.credit_norm, [ref] if ref is not None else None
        )[0]

    def _pepita_gradient(
        self,
        free_state: SettableState,
        free_acts: list[Tensor],
        nudged_acts: list[Tensor],
        weight_names: list[str],
        geometry: Geometry,
    ) -> list[Tensor]:
        n_trans = min(len(free_acts), len(nudged_acts)) - 1
        y = free_state.y
        if y is None:
            return [torch.zeros_like(geometry.params[n]) for n in weight_names]
        out = free_acts[-1].detach()
        # Probability-space output error (PEPITA's e = y − ŷ). The raw
        # nudged differential is β·(onehot − logits) under
        # InstantaneousDynamics — dominated by the constant one-hot term,
        # which carries no per-sample error information.
        e1 = (one_hot_like(y, out) - torch.softmax(out, dim=-1)).detach()
        learned = self.config.learned_feedback
        if learned:
            self._update_learned_feedback(free_acts, e1, weight_names, n_trans)
        stream, offset = self._pepita_covariate_stream(free_state, nudged_acts)
        grads: list[Tensor] = []
        cursor = 0
        for k, name in enumerate(weight_names):
            param = geometry.params[name]
            c = next(
                (
                    c
                    for c in range(cursor, len(stream))
                    if stream[c].shape[-1] == param.shape[1]
                ),
                None,
            )
            if c is None or k >= n_trans:
                # No matching input activation (surplus / self-connection
                # weights): no PEPITA route.
                grads.append(torch.zeros_like(param))
                continue
            cursor = c + 1
            ref = free_acts[c - offset] if 0 <= c - offset < len(free_acts) else None
            err = self._pepita_projection(name, param.shape[0], e1, learned, ref)
            grads.append(-(err.T @ stream[c].detach()) / e1.shape[0])
        return grads

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        free_state = states.get(Phase.FREE)
        nudged_state = states.get(Phase.NUDGED)
        if free_state is None or nudged_state is None:
            return []

        free_acts = _acts_list(free_state.activations)
        nudged_acts = _acts_list(nudged_state.activations)
        if not free_acts or not nudged_acts:
            return []

        weight_names = _learnable_weight_names(geometry.params)
        if not weight_names:
            return []

        if self.config.local_objective == "lemma":
            return self._pepita_gradient(
                free_state, free_acts, nudged_acts, weight_names, geometry
            )

        # Layer-local goodness objective summed over act transitions
        # (surplus weights — recurrent self-connections — receive their
        # gradient through the shared hidden-layer goodness).
        n_trans = min(len(free_acts), len(nudged_acts)) - 1
        if n_trans < 1 or not nudged_acts[-1].requires_grad:
            # Settle graph not preserved: no autograd signal — zeros.
            return [torch.zeros_like(geometry.params[n]) for n in weight_names]

        total = torch.zeros((), device=nudged_acts[-1].device)
        for i in range(1, n_trans + 1):
            total += free_acts[i].pow(2).mean() - nudged_acts[i].pow(2).mean()
        y = free_state.y
        if self.config.readout_error and y is not None:
            # FF hybrid: pure FF is error-blind (no term sees the target —
            # measured flat on LM across beta/lr/ctx); the readout CE
            # carries the target through the shared autograd graph while
            # hidden layers keep the layer-local objective.
            total = torch.add(
                total, torch.nn.functional.cross_entropy(free_acts[-1], y)
            )

        params = [geometry.params[n] for n in weight_names]
        grads = torch.autograd.grad(
            total, params, retain_graph=False, create_graph=False, allow_unused=True
        )
        return [
            g if g is not None else torch.zeros_like(p)
            for p, g in zip(params, grads, strict=True)
        ]

    def surrogate_objective(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> Tensor:
        """Sum of layer-local goodness differences."""
        free_acts = _acts_list(free_state.activations)
        nudged_acts = _acts_list(nudged_state.activations)
        if not free_acts or not nudged_acts:
            return torch.tensor(0.0)
        total = torch.tensor(0.0)
        for i in range(1, min(len(free_acts), len(nudged_acts))):
            total = total + free_acts[i].pow(2).mean() - nudged_acts[i].pow(2).mean()
        return total


class LocalContrastiveCredit:
    """Per-layer recomputed goodness-contrast credit — the O(1)-memory FF
    class (TODO13b W2 flagship).

    Contract: ``requires_autograd=False`` — the pipeline settles under
    ``no_grad`` (no whole-stack graph ever exists) and this credit builds
    each layer's autograd graph alone inside ``compute_pseudo_gradient``
    and releases it before building the next (peak saved bytes = ONE
    layer's graph, never the stack — F5's ratchet). The good/bad contrast
    comes from the **label channel in the input** (``label_dim`` trailing
    features; the negative stream rolls the label one class), NOT from
    the FREE/NUDGED phases — under instantaneous settle those are
    bit-identical at hidden layers (measured 2026-09-07), so a phase
    contrast is structurally starved there.

    Per layer: hidden weights descend a softplus-gated goodness contrast
    (threshold ``contrast_threshold``, Hinton-length stream normalization
    when ``stream_norm``); the readout (last linear) descends local CE on
    its recomputed logits. Every pseudo-gradient is divided by a
    bias-corrected per-element EMA of its squared magnitude (``ema_beta``;
    ``ema_beta=0`` disables) — the probe-confirmed repair for the
    instantaneous-normalization depth collapse
    (``scripts/probes/w2_ema_rung.py``: d4 0.757 vs 0.19 instantaneous,
    raw parity; depth 8 trains for the first time in this class). With
    ``sequential_lr`` > 0 the credit also reproduces Hinton's within-batch
    layer propagation — measured 2026-09-07 as the load-bearing depth
    mechanism (Jacobi ordering collapses d4 to 0.27, d8 to 0.14).

    Supports linear-stack geometries (``FeedforwardGeometry``) and
    ``TransformerGeometry`` (per-layer targets through the credit-owned
    label injection; the head trains local per-position CE). Any other
    topology raises at first use rather than silently mis-recomputing.
    """

    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE,)
    error_blind: ClassVar[bool] = False
    requires_autograd: ClassVar[bool] = False

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="LocalContrastiveCredit",
        estimator_kind="objective_local",
        bias_reference="none",
        reference_equations=(
            "Forward-Forward with per-layer recomputation; Hinton (2022), "
            "EMA-normalized rung TODO13b W2 / w2_ema_rung probe"
        ),
        deviations_from_literature=(
            "good/bad contrast comes from the label channel in the input "
            "(label_dim trailing features; negatives roll the label), not "
            "from FREE/NUDGED phases",
            "bias-corrected per-element EMA normalization of hidden "
            "goodness grads; readout rides RAW-magnitude CE (probe "
            "bisection: normalized readout collapses to chance)",
            "optional sequential_lr within-batch layer propagation "
            "(Hinton's recipe) with views built from the update rule's "
            "actual displacement",
            "one-layer-at-a-time autograd graph: peak memory = one layer, "
            "never the stack",
        ),
        objective_function="hidden: softplus-gated goodness contrast per layer; readout: local CE on recomputed logits",
        pseudo_gradient_def="hidden: EMA-normalized autograd of softplus(θ − ΔG_l) w.r.t. W_l; readout: readout_scale · ∂CE/∂W",
        symmetry_requirements=("none",),
        approximation_parameters=(
            "label_dim",
            "ema_beta",
            "contrast_threshold",
            "contrast_objective (gate/hinge)",
            "stream_norm",
            "sequential_lr",
            "readout_scale",
        ),
        validated_limits=(
            "d4 0.757 (raw parity), depth 8 trains only with EMA + "
            "sequential ordering (0.512; Jacobi ordering collapses d8 to 0.14)",
            "linear-stack geometries and TransformerGeometry only; other "
            "topologies raise at first use",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        self.config = config or CreditAssignmentConfig.local_contrastive()
        self._ema: dict[str, Tensor] = {}
        self._step = 0
        self._step_view: dict[int, nn.Linear] = {}
        self._tf_views: dict[str, Tensor] = {}
        self._tf_label_emb: Tensor | None = None
        self._update_rule: StatefulUpdate | None = None

    def set_update_rule(self, update: StatefulUpdate) -> None:
        """Register the system's update rule (wired by ``compose_system``).

        With a rule registered, ``sequential_lr`` recomputation views use
        the rule's ACTUAL per-parameter displacement (TODO14 §8) instead
        of assuming displacement ≈ step_size — a plain-SGD identity that
        is false for the matrix rules and made a failed
        local_contrastive × Muon/OrthoAdam cell ambiguous.
        """
        self._update_rule = update

    def _sequential_view(self, name: str, weight: Tensor, gw: Tensor) -> Tensor:
        """Post-update weight for within-batch (Hinton) propagation.

        Snapshot-replay through the registered update rule when present;
        the legacy plain-SGD step (``sequential_lr`` × grad) otherwise.
        """
        weight = weight.detach()
        if self._update_rule is None:
            return weight - self.config.sequential_lr * gw
        from computronium.ontology.update import actual_parameter_displacement

        disp = actual_parameter_displacement(self._update_rule, {name: weight}, [gw])
        return weight - disp[name]

    def _stack(self, geometry: Geometry) -> list[nn.Module]:
        layers = getattr(geometry, "_layers", None)
        if not layers:
            msg = (
                "LocalContrastiveCredit requires a linear-stack geometry "
                "(FeedforwardGeometry); the settled activations cannot be "
                "recomputed per layer through this topology"
            )
            raise NotImplementedError(msg)
        return list(layers)

    def _linear_index(self, name: str, k: int) -> int:
        parts = name.split("_")
        if len(parts) >= 3 and parts[0] == "layer" and parts[2] == "weight":
            return int(parts[1])
        return k

    def _recompute_prefix(self, x: Tensor, stack: list[nn.Module], upto: int) -> Tensor:
        """no-grad sweep to layer ``upto``'s input (O(depth) compute, O(1) memory).

        Prefix layers already updated this step (``sequential_lr`` > 0) are
        read from ``_step_view`` so later layers see the propagated input —
        Hinton within-batch ordering.
        """
        with torch.no_grad():
            h = x
            for j, prefix_layer in enumerate(stack[:upto]):
                layer = self._step_view.get(j, prefix_layer)
                h = layer(h)
                if self.config.stream_norm and not isinstance(layer, nn.Linear):
                    h = h / (h.norm(dim=-1, keepdim=True) + 1e-12) * h.shape[-1] ** 0.5
        return h

    def _layer_grad(
        self,
        a_pos: Tensor,
        a_neg: Tensor,
        lin: nn.Linear,
        act: nn.Module | None,
    ) -> Tensor:
        """One layer's graph, built and released inside this call."""
        with torch.enable_grad():
            w = lin.weight.detach().requires_grad_(True)
            bias = lin.bias.detach() if lin.bias is not None else None
            g_pos = torch.nn.functional.linear(a_pos, w, bias)
            g_neg = torch.nn.functional.linear(a_neg, w, bias)
            if act is not None:
                g_pos, g_neg = act(g_pos), act(g_neg)
            delta = g_pos.pow(2).mean() - g_neg.pow(2).mean()
            if self.config.contrast_objective == "hinge":
                delta = delta.abs()
            loss = torch.nn.functional.softplus(self.config.contrast_threshold - delta)
            (gw,) = torch.autograd.grad(loss, w)
        return gw

    def _ema_normalize(self, name: str, gw: Tensor) -> Tensor:
        if self.config.ema_beta <= 0.0:
            return gw
        # Element-wise EMA of gw^2, zeros-warm-started, Adam-style bias
        # correction (ema/(1-beta^t)) — the exact recipe the w2_ema_rung
        # probe confirmed (d4 0.757, d8 0.512 at lr 0.3). A ones-warm-start
        # uncorrected EMA leaves the first ~100 steps mis-normalized (t=1
        # step is raw gw) and destabilizes the high-lr regime the EMA rung
        # exists for; a scalar mean likewise distorts the label-channel
        # columns whose gradient magnitude differs from the data columns.
        sq = gw.detach().pow(2)
        cached = self._ema.get(name)
        if cached is not None and cached.device != sq.device:
            # The dry-run probe runs the cell on CPU before the trainer
            # moves geometry to the accelerator; cached EMA state must
            # follow the incoming gradient's device, not stay stranded.
            cached = cached.to(sq.device)
            self._ema[name] = cached
        ema = (
            self.config.ema_beta * cached + (1 - self.config.ema_beta) * sq
            if cached is not None
            else (1 - self.config.ema_beta) * sq
        )
        self._ema[name] = ema
        bias = 1 - self.config.ema_beta**self._step
        # eps INSIDE the sqrt (probe-exact): near-zero gradients must stay
        # near-zero — an outside eps re-amplifies satisfied-gate ~0 grads
        # into full-size destructive steps (the collapse the EMA rung fixes).
        return gw / (ema / bias + 1e-12).sqrt()

    def get_state(self) -> dict[str, dict[str, Tensor]]:
        if not self._ema:
            return {}
        return {
            "ema": {name: t.detach().clone() for name, t in self._ema.items()},
            "step": {"counter": torch.tensor(self._step)},
        }

    def load_state(self, state: dict[str, dict[str, Tensor]]) -> None:
        step_group = state.get("step", {})
        step = step_group.get("counter") if isinstance(step_group, dict) else None
        if not isinstance(step, Tensor):
            msg = "local-contrastive credit state is missing the step counter"
            raise RuntimeError(msg)  # ruff: ignore[type-check-without-type-error] — snapshot protocol precedent
        self._step = int(step.item())
        self._ema = {
            name: tensor.detach().clone()
            for name, tensor in state.get("ema", {}).items()
        }

    def _resolve_layer(
        self, stack: list[nn.Module], i: int
    ) -> tuple[int, nn.Linear, nn.Module | None] | None:
        """(stack index, linear, following activation) for linear number ``i``."""
        count = -1
        for j, layer in enumerate(stack):
            if not isinstance(layer, nn.Linear):
                continue
            count += 1
            if count == i:
                nxt = stack[j + 1] if j + 1 < len(stack) else None
                return j, layer, None if isinstance(nxt, nn.Linear) else nxt
        return None

    def _readout_grad(self, a_pos: Tensor, lin: nn.Linear, y: Tensor) -> Tensor:
        with torch.enable_grad():
            w = lin.weight.detach().requires_grad_(True)
            bias = lin.bias.detach() if lin.bias is not None else None
            logits = torch.nn.functional.linear(a_pos, w, bias)
            (gw,) = torch.autograd.grad(torch.nn.functional.cross_entropy(logits, y), w)
        return gw

    def _augment(self, d: Tensor, lab: Tensor) -> Tensor:
        """Hinton-normalized label-augmented stream: unit DIRECTION, length
        sqrt(dim) — applied to the WHOLE augmented vector for BOTH streams
        (b4 contract; a scale-mismatched negative halves accuracy at d2)."""
        z = torch.cat((d, lab), dim=-1)
        if not self.config.stream_norm:
            return z
        return z / (z.norm(dim=-1, keepdim=True) + 1e-12) * z.shape[-1] ** 0.5

    def _resolve_readout(
        self, geometry: Geometry
    ) -> tuple[list[nn.Module], int, nn.Linear, str] | None:
        """(stack, prefix index, readout linear, bias param name) or None."""
        stack = self._stack(geometry)
        n_linears = sum(isinstance(layer, nn.Linear) for layer in stack)
        resolved = self._resolve_layer(stack, n_linears - 1)
        if resolved is None:
            return None
        stack_idx, lin, _ = resolved
        bias_names = [
            n for n, p in geometry.params.items() if "bias" in n and p is lin.bias
        ]
        if not bias_names:
            return None
        return stack, stack_idx, lin, bias_names[0]

    def compute_bias_pseudo_gradients(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> dict[str, Tensor]:
        """Readout-bias gradient (local CE, raw magnitude × ``readout_scale``).

        The b4/w2_ema_rung recipe trains the readout bias — measured
        2026-09-07 as load-bearing (freezing it collapses d2 0.824 → 0.52,
        d4 0.757 → 0.29). Called by the pipeline after
        ``compute_pseudo_gradient`` so the sequential step-view applies.
        """
        if self.config.readout_scale <= 0.0:
            return {}
        if self._tf_linears(geometry):
            return {}  # transformer head is bias-free — nothing to train
        free_state = states.get(Phase.FREE)
        if free_state is None or free_state.x is None or free_state.y is None:
            return {}
        resolved = self._resolve_readout(geometry)
        if resolved is None:
            return {}
        stack, stack_idx, lin, bias_name = resolved
        x = free_state.x
        label = x[..., -self.config.label_dim :]
        data = x[..., : -self.config.label_dim]
        a_pos = self._recompute_prefix(self._augment(data, label), stack, stack_idx)
        with torch.enable_grad():
            bias = lin.bias.detach().requires_grad_(True)
            logits = torch.nn.functional.linear(a_pos, lin.weight.detach(), bias)
            (gb,) = torch.autograd.grad(
                torch.nn.functional.cross_entropy(logits, free_state.y), bias
            )
        return {bias_name: self.config.readout_scale * gb}

    def compute_pseudo_gradient(  # ruff: ignore[too-many-locals] — protocol axis assembly, kept linear
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        free_state = states.get(Phase.FREE)
        if free_state is None:
            return []
        tf_grads = self._tf_gradient_if_applicable(free_state, geometry)
        if tf_grads is not None:
            return tf_grads
        x = free_state.x
        y = free_state.y
        if x is None or y is None or self.config.label_dim <= 0:
            return []
        stack = self._stack(geometry)
        weight_names = _learnable_weight_names(geometry.params)
        if not weight_names:
            return []

        label = x[..., -self.config.label_dim :]
        data = x[..., : -self.config.label_dim]

        x_pos = self._augment(data, label)
        x_neg = self._augment(data, label.roll(1, 0))
        self._step += 1
        self._step_view = {}
        n_linears = sum(isinstance(layer, nn.Linear) for layer in stack)
        grads: list[Tensor] = []
        for name in weight_names:
            param = geometry.params[name]
            i = self._linear_index(name, len(grads))
            resolved = self._resolve_layer(stack, i)
            if i >= n_linears or resolved is None:
                grads.append(torch.zeros_like(param))
                continue
            stack_idx, lin_i, act_i = resolved
            a_pos = self._recompute_prefix(x_pos, stack, stack_idx)
            a_neg = self._recompute_prefix(x_neg, stack, stack_idx)
            if i == n_linears - 1:  # readout: local CE, b4's separate-readout recipe
                gw = self._readout_grad(a_pos, lin_i, y)
                # Readout rides RAW-magnitude CE gradients: the probe bisection
                # (2026-09-07) shows EMA-normalized or goodness-space readout
                # updates collapse to chance — only raw CE (SGD-style) trains
                # the readout. EMA normalization is for the hidden goodness
                # grads only. ``readout_scale`` folds the probe's separate
                # readout lr (CE x 0.1 vs hidden x 0.3) into the single
                # update-axis lr — one lr cannot serve both gradient scales.
                grads.append(self.config.readout_scale * gw)
                continue
            gw = self._layer_grad(a_pos, a_neg, lin_i, act_i)
            gw = self._ema_normalize(name, gw)
            grads.append(gw)
            if self.config.sequential_lr > 0.0 and i < n_linears - 1:
                # Hinton within-batch propagation: later layers' inputs are
                # formed against this layer's post-update weights (detached
                # view; the real parameters are updated once by the pipeline).
                lin_view = nn.Linear(
                    lin_i.in_features, lin_i.out_features, bias=lin_i.bias is not None
                )
                lin_view.weight = nn.Parameter(
                    self._sequential_view(name, lin_i.weight, gw)
                )
                if lin_i.bias is not None:
                    lin_view.bias = nn.Parameter(lin_i.bias.detach().clone())
                self._step_view[stack_idx] = lin_view
        return grads

    def surrogate_objective(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> Tensor:
        return torch.tensor(0.0)

    # ---------------------------------------------------------------
    # TransformerGeometry path (W2 P4): per-layer targets with zero
    # global signals. The label enters as a credit-owned embedding
    # injected additively at the embedding output (pos = true next
    # tokens, neg = batch-rolled) — the phase contrast is structurally
    # starved under instantaneous settle, so the contrast lives in the
    # label channel exactly as in the MLP contract. Head trains local
    # per-position CE (raw magnitude, readout_scale) — calibrated, so
    # val CE is reportable. Each weight's graph is built and released
    # alone (O(1) peak); sequential_lr propagates within-batch updates
    # through the recompute, keyed by parameter NAME (transformer
    # weights have no positional index contract).
    # ---------------------------------------------------------------

    _tf_label_emb: Tensor | None

    def _tf_linears(self, geometry: Geometry) -> list[tuple[str, nn.Linear]]:
        from computronium.ontology.geometry import TransformerGeometry

        if not isinstance(geometry, TransformerGeometry):
            return []
        if geometry.embed is None:
            return []
        seq: list[tuple[str, nn.Linear]] = [("embed.weight", geometry.embed)]
        for j, block in enumerate(tf_blocks(geometry)):
            seq += [
                (f"blocks.{j}.in_proj.weight", block.in_proj),
                (f"blocks.{j}.out_proj.weight", block.out_proj),
                (f"blocks.{j}.ffn1.weight", block.ffn1),
                (f"blocks.{j}.ffn2.weight", block.ffn2),
            ]
        seq.append(("head.weight", geometry.head))
        return seq

    def _tf_weight(self, geometry: Geometry, name: str, lin: nn.Linear) -> Tensor:
        view = self._tf_views.get(name)
        return lin.weight if view is None else view

    def _tf_label_embedding(
        self, vocab: int, d: int, device: torch.device, dtype: torch.dtype
    ) -> Tensor:
        emb = self._tf_label_emb
        if emb is None or emb.shape != (vocab, d):
            gen = torch.Generator(device="cpu").manual_seed(
                zlib.crc32(b"local_contrastive_label_emb")
            )
            emb = torch.empty(vocab, d, dtype=torch.float32).normal_(generator=gen)
            emb /= emb.shape[1] ** 0.5
            emb = emb.to(device=device, dtype=dtype)
            self._tf_label_emb = emb
        return emb

    def _tf_recompute(
        self,
        geometry: Geometry,
        x: Tensor,
        y_lab: Tensor,
        upto: int,
        b: int,
        t: int,
        linears: list[tuple[str, nn.Linear]],
        inject: bool = True,
    ) -> Tensor:
        """no-grad sweep to the input stream of ordered linear ``upto``.

        O(depth) compute, O(1) memory. ``upto == 0`` returns the one-hot
        token matrix (the embedding's input).
        """
        tf = cast("TransformerGeometry", geometry)
        with torch.no_grad():
            if upto == 0:
                if tf.embed is None:
                    raise ValueError("embed is not initialized")
                onehot = torch.nn.functional.one_hot(x, geometry.config.input_dim)
                return onehot.reshape(b * t, -1).to(tf.embed.weight.dtype)
            d = tf.d_model
            w = {name: self._tf_weight(geometry, name, lin) for name, lin in linears}
            onehot = torch.nn.functional.one_hot(x, geometry.config.input_dim)
            flat = onehot.reshape(b * t, -1).to(w["embed.weight"].dtype)  # type: ignore[index]
            h = torch.nn.functional.linear(flat, w["embed.weight"])  # type: ignore[index]
            label = self._tf_label_embedding(
                geometry.config.input_dim, d, h.device, h.dtype
            )[y_lab]
            h += tf.pe[:t].reshape(1, t, d).expand(b, t, d).reshape(b * t, d)
            h += label
            # No stream norm here: the blocks' own LayerNorms normalize
            # every deeper input, and a norm on the goodness stream would
            # pin G == 1 for both phases — a structurally zero contrast
            # (measured 2026-09-07: embed/label gradients exactly 0).
            for j, block in enumerate(tf_blocks(tf)):
                a1 = torch.nn.functional.layer_norm(
                    h, (d,), block.ln1.weight, block.ln1.bias
                )
                if upto == 1 + 4 * j:  # in_proj's input = a1
                    return a1
                qkv = torch.nn.functional.linear(a1, w[f"blocks.{j}.in_proj.weight"])
                ctx1 = tf._attention(qkv, b, t)
                if upto == 2 + 4 * j:  # out_proj's input = ctx1
                    return ctx1
                h += torch.nn.functional.linear(ctx1, w[f"blocks.{j}.out_proj.weight"])
                a2 = torch.nn.functional.layer_norm(
                    h, (d,), block.ln2.weight, block.ln2.bias
                )
                if upto == 3 + 4 * j:  # ffn1's input = a2
                    return a2
                f1 = torch.nn.functional.gelu(
                    torch.nn.functional.linear(a2, w[f"blocks.{j}.ffn1.weight"])
                )
                if upto == 4 + 4 * j:  # ffn2's input = f1
                    return f1
                h += torch.nn.functional.linear(f1, w[f"blocks.{j}.ffn2.weight"])
            return h  # head's input (upto == last)

    def _tf_layer_grad(
        self,
        geometry: Geometry,
        x: Tensor,
        y_lab: Tensor,
        i: int,
        b: int,
        t: int,
        linears: list[tuple[str, nn.Linear]],
    ) -> Tensor:
        """Goodness-contrast gradient for ordered linear ``i`` (its own
        graph, built and released here)."""
        tf = cast("TransformerGeometry", geometry)
        lin = linears[i][1]
        a_pos = self._tf_recompute(geometry, x, y_lab, i, b, t, linears)
        y_neg = y_lab.view(b, t).roll(1, 0).reshape(b * t)
        a_neg = self._tf_recompute(geometry, x, y_neg, i, b, t, linears)
        with torch.enable_grad():
            w = lin.weight.detach().requires_grad_(True)
            g_pos = torch.nn.functional.linear(a_pos, w)
            g_neg = torch.nn.functional.linear(a_neg, w)
            if i == 0:
                # Goodness excludes pe: the sinusoidal entries (+-1) would
                # swamp the label contrast (pe alone contributes ~1.0 to G,
                # the label ~0.008). pe stays in the recompute stream for
                # the deeper layers; the contrast measures this layer's
                # own output against the (fixed) label injection.
                label_emb = self._tf_label_embedding(
                    geometry.config.input_dim, tf.d_model, a_pos.device, a_pos.dtype
                )
                g_pos += label_emb[y_lab]
                g_neg += label_emb[y_neg]
            elif (i - 1) % 4 == 0:  # in_proj: goodness on attention output
                g_pos = tf._attention(g_pos, b, t)
                g_neg = tf._attention(g_neg, b, t)
            elif i == len(linears) - 1:  # head handled by the readout path
                msg = "head gradients take the readout path"
                raise AssertionError(msg)
            delta = g_pos.pow(2).mean() - g_neg.pow(2).mean()
            if self.config.contrast_objective == "hinge":
                delta = delta.abs()
            loss = torch.nn.functional.softplus(self.config.contrast_threshold - delta)
            (gw,) = torch.autograd.grad(loss, w)
        return gw

    def _tf_readout_grad(
        self,
        geometry: Geometry,
        x: Tensor,
        y: Tensor,
        b: int,
        t: int,
        linears: list[tuple[str, nn.Linear]],
    ) -> Tensor:
        lin = linears[-1][1]
        a = self._tf_recompute(geometry, x, y, len(linears) - 1, b, t, linears)
        with torch.enable_grad():
            w = lin.weight.detach().requires_grad_(True)
            logits = torch.nn.functional.linear(a, w)
            (gw,) = torch.autograd.grad(torch.nn.functional.cross_entropy(logits, y), w)
        return gw

    def _tf_gradient_if_applicable(
        self, free_state: SettableState, geometry: Geometry
    ) -> list[Tensor] | None:
        """Transformer-path dispatch: the label channel is the credit-owned
        injection (label_dim is an MLP-contract knob, unused here); None
        selects the linear-stack path."""
        if not self._tf_linears(geometry):
            return None
        x, y = free_state.x, free_state.y
        if x is None or y is None or x.dim() != 2:
            return []
        return self._tf_gradient(free_state, geometry)

    def _tf_gradient(
        self,
        free_state: SettableState,
        geometry: Geometry,
    ) -> list[Tensor]:
        x = free_state.x
        y = free_state.y
        if x is None or y is None or x.dim() != 2:
            return []
        b, t = x.shape
        y_flat = y.reshape(-1)
        linears = self._tf_linears(geometry)
        n_weight = len(linears) - 1  # head is the readout, not a hidden layer
        self._step += 1
        self._tf_views = {}
        weight_names = _learnable_weight_names(geometry.params)
        name_to_idx = {name: i for i, (name, _) in enumerate(linears)}
        grad_by_name: dict[str, Tensor] = {}
        for name in weight_names:
            i = name_to_idx.get(name)
            if i is None or i >= n_weight:
                grad_by_name[name] = torch.zeros_like(geometry.params[name])
                continue
            gw = self._tf_layer_grad(geometry, x, y_flat, i, b, t, linears)
            grad_by_name[name] = self._ema_normalize(name, gw)
            if self.config.sequential_lr > 0.0:
                self._tf_views[name] = self._sequential_view(
                    name, linears[i][1].weight, gw
                )
        # Head: local per-position CE on the EMA-normalized axis — the
        # MLP raw-CE contract does NOT transfer to the transformer scale
        # (measured 2026-09-07: raw CE grad RMS ~1e-5 vs hidden ~0.65 —
        # a ~5e4 imbalance the readout can never win; EMA normalization
        # puts both on the same unit-RMS step axis, readout_scale sets
        # the readout's share).
        head_name = linears[-1][0]
        if head_name in grad_by_name or head_name in weight_names:
            grad_by_name[head_name] = self.config.readout_scale * self._ema_normalize(
                head_name,
                self._tf_readout_grad(geometry, x, y_flat, b, t, linears),
            )
        # Label embedding stays FIXED (a random label projection): the
        # MLP contract's label channel is a constant one-hot feature —
        # never learned. A learned injection magnitude is a runaway
        # positive feedback (measured 2026-09-07: norm 8 -> 349 in 200
        # steps, CE diverging in lockstep).
        # Pseudo-gradients in the geometry's declared weight order.
        return [
            grad_by_name.get(n, torch.zeros_like(geometry.params[n]))
            for n in weight_names
        ]


class TemporalTraceCredit(_SurrogateUndefined):
    """Spike-timing correlations (STDP).

    Supports two modes:
    - Rate-coded surrogate: uses settled (pre, post) activity pairs as
      weighted Hebbian correlation. This is the fallback when spike timing
      data is unavailable.
    - Timing-asymmetric STDP: uses per-neuron per-step spike rasters from
      ``SpikeIntegrationDynamics`` to compute eligibility traces (pre/post
      traces) and applies the canonical STDP update:
        Δw ∝ a_plus * post^T @ pre_trace - a_minus * post_trace^T @ pre
      where traces are exponential filters over spike history.
    """

    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE,)
    error_blind: ClassVar[bool] = True
    requires_autograd: ClassVar[bool] = False

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="TemporalTraceCredit",
        estimator_kind="temporal_local",
        bias_reference="none",
        reference_equations=(
            "STDP pair rule; Bi & Poo (1998), Gerstner et al. (2014): "
            "Δw ∝ a₊·postᵀ·pre_trace − a₋·post_traceᵀ·pre"
        ),
        deviations_from_literature=(
            "rate-coded fallback: settled (pre, post) activity correlation "
            "when no spike rasters exist — potentiation/depression weights "
            "MUST differ (a_plus == a_minus gives identically zero)",
            "timing-asymmetric mode consumes per-neuron spike rasters from "
            "SpikeIntegrationDynamics via exponential eligibility traces",
        ),
        objective_function=None,
        pseudo_gradient_def="ΔW = a_plus·postᵀ·pre_trace − a_minus·post_traceᵀ·pre (timing mode); ΔW = a_plus·postᵀ·pre − a_minus·preᵀ·post (rate mode)",
        symmetry_requirements=("none (timing asymmetry is the mechanism)",),
        approximation_parameters=(
            "a_plus",
            "a_minus",
            "tau",
            "tau_pre",
            "tau_post",
            "homeostatic_scaling",
        ),
        validated_limits=(
            "property-locked: W(Δt) = −W(−Δt) antisymmetry, causal > 0, "
            "anti-causal < 0, exponential decay",
            "error_blind=True: reads no label, so on a supervised task it "
            "measures chance by contract — mnist recurrent 0.0956/0.1234 "
            "against a 0.1018/0.1238 null (TODO88 N2c), loss flat at ln 10",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        self.config = config or CreditAssignmentConfig.temporal_trace()

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        free_state = states.get(Phase.FREE)
        if free_state is None or free_state.activations is None:
            return []

        acts = _acts_list(free_state.activations)
        if len(acts) < 2:
            return []

        weight_names = _learnable_weight_names(geometry.params)
        if not weight_names:
            return []

        # Check if spike rasters are available for timing-asymmetric STDP
        spike_rasters = getattr(free_state, "spike_rasters", None)
        use_timing_stdp = (
            spike_rasters is not None
            and len(spike_rasters) > 0
            and isinstance(spike_rasters[0], list)
        )

        batch = acts[0].shape[0]
        if spike_rasters is not None and use_timing_stdp:
            return self._timing_stdp_grads(
                spike_rasters, acts, weight_names, geometry, batch
            )
        return self._rate_stdp_grads(acts, weight_names, geometry)

    def _timing_stdp_grads(
        self,
        spike_rasters: list[list[Tensor]],
        acts: list[Tensor],
        weight_names: list[str],
        geometry: Geometry,
        batch: int,
    ) -> list[Tensor]:
        """Timing-asymmetric STDP using eligibility traces.

        ``spike_rasters[layer][step] = [batch, neurons]`` for that layer's
        output. Weight i connects acts[i] (pre) -> acts[i+1] (post);
        post-synaptic spikes for weight i are ``spike_rasters[i]``, pre are
        ``spike_rasters[i-1]``. For i=0 the input acts[0] is rate-encoded
        as pre-synaptic spikes (same encoding as STDPLearningRule:
        sigmoid + Bernoulli).
        """
        tau_pre = getattr(self.config, "tau_pre", 0.9)
        tau_post = getattr(self.config, "tau_post", 0.9)

        grads: list[Tensor] = []
        for w_idx, name in enumerate(weight_names):
            if w_idx >= len(spike_rasters):
                grads.append(torch.zeros_like(geometry.params[name]))
                continue

            post_rasters = spike_rasters[w_idx]  # [step] -> [batch, post_neurons]
            pre_rasters = spike_rasters[w_idx - 1] if w_idx > 0 else None
            if w_idx == 0:
                probs = torch.sigmoid(acts[0])
                # Rate-encode the input as pre-synaptic spikes for each time
                # step (same pattern each step; sigmoid + Bernoulli as in
                # STDPLearningRule).
                pre_rasters = [
                    (torch.rand_like(probs) < probs).float()
                    for _ in range(len(post_rasters))
                ]
            if (
                not pre_rasters
                or len(pre_rasters) != len(post_rasters)
                or not post_rasters
            ):
                grads.append(torch.zeros_like(geometry.params[name]))
                continue
            grads.append(
                self._timing_stdp_one(
                    name,
                    pre_rasters,
                    post_rasters,
                    tau_pre,
                    tau_post,
                    geometry,
                    batch,
                )
            )
        return grads

    def _timing_stdp_one(
        self,
        name: str,
        pre_rasters: list[Tensor],
        post_rasters: list[Tensor],
        tau_pre: float,
        tau_post: float,
        geometry: Geometry,
        batch: int,
    ) -> Tensor:
        """STDP pseudo-gradient for one weight from its pre/post rasters."""
        a_plus = self.config.a_plus
        a_minus = self.config.a_minus
        # pre_trace accumulates pre-synaptic spikes with exponential decay
        pre_trace = torch.zeros_like(pre_rasters[0])  # [batch, pre_neurons]
        for pre_spikes in pre_rasters:
            pre_trace = tau_pre * pre_trace + pre_spikes

        # post_trace accumulates post-synaptic spikes with exponential decay
        post_trace = torch.zeros_like(post_rasters[0])  # [batch, post_neurons]
        for post_spikes in post_rasters:
            post_trace = tau_post * post_trace + post_spikes

        # Final pre and post activity (last time step or average)
        pre_final = pre_rasters[-1]  # [batch, pre_neurons]
        post_final = post_rasters[-1]  # [batch, post_neurons]

        # Potentiation: post^T @ pre_trace -> [post, pre]
        pot = a_plus * (post_final.T @ pre_trace) / batch
        # Depression: post_trace^T @ pre -> [post, pre]
        dep = a_minus * (post_trace.T @ pre_final) / batch

        stdp_grad = -(pot - dep)
        if self.config.homeostatic_scaling:
            stdp_grad += self._homeostatic_scale(name, geometry)
        return self._clip_grads([stdp_grad])[0]

    def _homeostatic_scale(self, name: str, geometry: Geometry) -> Tensor:
        """Synaptic scaling (gain control): pull each incoming row toward
        the target norm. Descent on this term is zero exactly at
        ``||row|| = target`` — the equilibrium that stops runaway
        potentiation (F2 audit).
        """
        w = geometry.params[name].detach()
        row_norms = w.norm(dim=1, keepdim=True)
        return w * (1 - self.config.homeostatic_target / (row_norms + 1e-8))

    def _clip_grads(self, grads: list[Tensor]) -> list[Tensor]:
        """Per-parameter gradient clipping."""
        clip = getattr(self.config, "grad_clip", 1.0)
        if clip is None or clip <= 0 or not grads:
            return grads
        clipped = []
        for g in grads:
            gn = g.norm()
            if gn > clip:
                g = g * (clip / (gn + 1e-8))
            clipped.append(g)
        return clipped

    def _rate_stdp_grads(
        self,
        acts: list[Tensor],
        weight_names: list[str],
        geometry: Geometry,
    ) -> list[Tensor]:
        """Rate-coded surrogate (fallback): correlate pre/post activity."""
        pool = _pool_context(geometry)
        grads: list[Tensor] = []
        for pair, name in zip(
            _weight_acts(weight_names, acts, geometry), weight_names, strict=True
        ):
            if pair is None:
                grads.append(torch.zeros_like(geometry.params[name]))
                continue
            pre, post = pair
            if pool is not None and pre.shape[0] != post.shape[0]:
                # Pooled readout: the readout act is graph-sized, its input
                # node-sized. Correlate against the pooled input.
                if pre.shape[0] != pool.index.numel():
                    grads.append(torch.zeros_like(geometry.params[name]))
                    continue
                pre = pool.pool(pre)

            # Causal correlation: post^T @ pre -> [out_dim, in_dim] (matches weight shape)
            causal = post.T @ pre / pre.shape[0]
            # Anti-causal: pre^T @ post -> [in_dim, out_dim], transpose for weight shape
            anticausal = pre.T @ post / pre.shape[0]
            anticausal_w = anticausal.T

            # STDP: potentiate causal, depress anti-causal
            # Pseudo-gradient descended: -(a_plus * causal - a_minus * anticausal_w)
            stdp_grad = -(
                self.config.a_plus * causal - self.config.a_minus * anticausal_w
            )
            grads.append(stdp_grad)
        return self._clip_grads(grads)

    def compute_stdp_window(
        self,
        pre_spikes: Tensor,  # [batch] - pre-spike times
        post_spikes: Tensor,  # [batch] - post-spike times
        dt: Tensor,  # [n_dt] - lag grid; sets the returned row width
    ) -> Tensor:
        """Compute the STDP window for each spike pair.

        The window is the antisymmetric function of the pair's lag
        Δt = post − pre: W(Δt) = A+ exp(−Δt/τ) for Δt > 0,
        −A− exp(Δt/τ) for Δt < 0, and 0 at simultaneity. The pair's
        value repeats across ``dt`` so the result keeps the declared
        ``[batch, n_dt]`` shape while its sign and magnitude follow the
        measured spike order.

        Returns: Tensor of shape [batch, n_dt].
        """
        delta = (post_spikes.reshape(-1) - pre_spikes.reshape(-1)).to(dt.dtype)
        window = torch.zeros_like(delta)
        pos_mask = delta > 0
        neg_mask = delta < 0
        window[pos_mask] = self.config.a_plus * torch.exp(
            -delta[pos_mask] / self.config.tau
        )
        window[neg_mask] = -self.config.a_minus * torch.exp(
            delta[neg_mask] / self.config.tau
        )

        return window.unsqueeze(-1).expand(-1, dt.numel())


class TargetInversionCredit:
    """Propagating local targets (Target Prop) with transpose feedback.

    Output target = one-hot(y). Local targets propagated backward through
    transpose of weight matrices: t_l = t_{l+1} @ W_{l+1}.
    Per-layer pseudo-gradient = (acts_l - t_l)^T @ acts_{l-1} / batch.

    ``learned_feedback`` swaps the transpose walk for a learned inverse: a
    per-layer map ``B_l`` is regressed from the settled activations so that
    ``post @ B_l ≈ pre``, and the difference-target correction
    ``t_l = a_l + (t_{l+1} − a_{l+1}) @ B_l`` walks it (Lee et al. 2015).

    The fixed random inverse beats the transpose walk on mnist (0.9015 vs
    0.2699 at L2/20, TODO115 P6) but not backprop at matched boxes
    (L0 0.7206 vs 0.9597, L1 0.8725 vs 0.9779, TODO118 pilot) — a
    coordinate, not a claim.
    """

    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE, Phase.NUDGED)
    error_blind: ClassVar[bool] = False
    requires_autograd: ClassVar[bool] = True
    #: Declares the diffusion-aware target rule (``diffusion_targets``).
    diffusion_aware: ClassVar[bool] = True

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="TargetInversionCredit",
        estimator_kind="gradient_approx",
        bias_reference="exact_tractable",
        reference_equations=(
            "Target Propagation with transpose feedback; Bengio (2014), "
            "Lee et al. (2015): t_l = t_{l+1} @ W_{l+1}ᵀ"
        ),
        deviations_from_literature=(
            "inverse mappings are the weight TRANSPOSE unless "
            "``learned_feedback`` selects the learned-inverse box",
            "``fixed_random_inverse`` walks a frozen random orthogonal map and "
            "``reconstruction_correction`` walks the weight's polar factor "
            "``U Vᵀ`` — the same unit gain, a different direction",
            "output target is one-hot(y) for a class index and y itself for a "
            "continuous target (the propagation map is the same linear walk)",
            "a recurrent self-connection uses the last hidden layer as pre and "
            "post, so its pseudo-gradient is ΔW_rec = (h − t_h)ᵀ h / batch "
            "with t_h the propagated hidden target; tile/ragged surplus "
            "weights still receive zero",
            "tile meshes propagate targets over assembled blocks with "
            "per-edge scattering (R11.1.4)",
        ),
        objective_function="per-layer distance ‖acts_l − t_l‖² implied by the pseudo-gradient (no explicit loss returned)",
        pseudo_gradient_def="ΔW_l = (acts_l − t_l)ᵀ a_{l−1} / batch, t_l = t_{l+1} @ W_{l+1}; ΔW_rec = (h − t_h)ᵀ h / batch",
        symmetry_requirements=(
            "transpose of forward weights as the backward map (weight-transport-adjacent)",
        ),
        approximation_parameters=("beta (phase selection only)",),
        validated_limits=(
            "kernel accuracy parity gate: within 1% of reference on "
            "digits/synthetic (DTP kernel)",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        self.config = config or CreditAssignmentConfig.target_inversion()
        #: The learned or fixed inverse B_l per weight name; transposed walk if empty.
        self._inverse: dict[str, Tensor] = {}
        #: The frozen polar reconstruction B_l per weight name.
        self._reconstruction: dict[str, Tensor] = {}
        self._steps = 0

    @classmethod
    def reads(cls, config: CreditAssignmentConfig) -> frozenset[str] | None:
        """The transpose feedback is scaled by ``feedback_scale``.

        Measured 2026-11-20 (S9e probe): the pseudo-gradient norm moves
        ×10 with the scale (0.0121 / 0.1213 / 1.2128), so the knob is read
        at this box. The accuracy ruler still ties at chance — a plateau on
        an unimplemented row, not an inert knob.

        The learned-inverse box reads the inverse map it fits, so its rate,
        update cadence and adaptation rule are declared only when that box
        is selected. The fixed-random box reads its switch and the scale it
        applies to the resulting delta; the reconstruction box likewise reads
        its switch, the rank it keeps and that scale.
        """
        if config.reconstruction_correction:
            return frozenset({
                "feedback_scale",
                "reconstruction_correction",
                "reconstruction_rank",
            })
        if config.fixed_random_inverse:
            return frozenset({"feedback_scale", "fixed_random_inverse"})
        if not config.learned_feedback:
            return frozenset({"feedback_scale"})
        return frozenset({
            "feedback_scale",
            "learned_feedback",
            "adaptive_feedback",
            "feedback_lr",
            "feedback_update_every",
        })

    def diffusion_targets(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> list[Tensor | None]:
        """Difference-target walk for a Langevin (diffusion) settle.

        The plain transpose walk ``t_l = t_{l+1} @ W_{l+1}ᵀ`` reads each
        noisy settled activation as an exact baseline. The diffusion-aware
        rule subtracts the layer's own baseline before propagating,
        ``t_l = a_l + (t_{l+1} − a_{l+1}) @ W_{l+1}ᵀ``, with ``a`` the
        mean of the FREE and NUDGED activations so neither phase's noise
        accumulates down the stack. The output target stays
        ``output_target(y, a_out)``.
        """
        nudged_acts = _acts_list(nudged_state.activations)
        if not nudged_acts or nudged_state.y is None:
            return []
        free_acts = _acts_list(free_state.activations)
        baseline = [
            (free_acts[i] + nudged_acts[i]) / 2.0
            if i < len(free_acts) and free_acts[i].shape == nudged_acts[i].shape
            else nudged_acts[i]
            for i in range(len(nudged_acts))
        ]
        weight_names = _learnable_weight_names(geometry.params)
        n_trans = min(len(weight_names), len(nudged_acts) - 1)
        targets: list[Tensor | None] = [None] * len(nudged_acts)
        targets[-1] = output_target(nudged_state.y, nudged_acts[-1])
        for layer in range(n_trans - 1, -1, -1):
            nxt = targets[layer + 1]
            if nxt is None:
                break
            weight = geometry.params[weight_names[layer]]
            if nxt.shape[-1] != weight.shape[0]:
                break
            targets[layer] = baseline[layer] + (nxt - baseline[layer + 1]) @ weight
        return targets

    def compute_pseudo_gradient(  # ruff: ignore[too-many-return-statements]
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        nudged_state = states.get(Phase.NUDGED)
        if nudged_state is None or nudged_state.activations is None:
            return []

        acts = _acts_list(nudged_state.activations)
        if len(acts) < 2:
            return []

        weight_names = _learnable_weight_names(geometry.params)
        if not weight_names:
            return []

        # Target at output layer: one-hot of class indices
        y = nudged_state.y
        if y is None:
            return [torch.zeros_like(geometry.params[n]) for n in weight_names]

        n_trans = len(acts) - 1

        # Tile meshes: targets propagate over the assembled blocks, grads
        # scattered to per-edge weights (R11.1.4).
        if (block_geometry := _block_transition_acts(acts, geometry)) is not None:
            return self._block_target_grads(acts, y, block_geometry)

        if (pool := _pool_context(geometry)) is not None:
            return self._graph_target_grads(acts, y, weight_names, geometry, pool)

        if (cells := _cell_readout_shape(geometry)) is not None:
            return self._cell_target_grads(acts, y, weight_names, geometry, cells)

        return self._transpose_grads(acts, y, weight_names, geometry, n_trans)

    def _transpose_grads(
        self,
        acts: list[Tensor],
        y: Tensor,
        weight_names: list[str],
        geometry: Geometry,
        n_trans: int,
    ) -> list[Tensor]:
        """Layer-local deltas and pseudo-gradients of the transpose walk."""
        targets = (
            self._reconstruction_targets(acts, y, weight_names[:n_trans], geometry)
            if self.config.reconstruction_correction
            else self._fixed_targets(acts, y, weight_names[:n_trans], geometry)
            if self.config.fixed_random_inverse
            else self._learned_targets(acts, y, weight_names[:n_trans], geometry)
            if self.config.learned_feedback
            else _propagate_targets(acts, y, weight_names[:n_trans], geometry)
        )
        pairs = _weight_acts(weight_names, acts, geometry)

        grads = []
        for i, name in enumerate(weight_names):
            pair = pairs[i]
            tgt = targets[i + 1] if i + 1 < len(targets) else None
            if i >= n_trans:
                if name != "recurrent_weight" or n_trans < 1:
                    # Other surplus/ragged weights (tile meshes) receive no
                    # propagated target — zeros, not fabricated signal.
                    grads.append(torch.zeros_like(geometry.params[name]))
                    continue
                # The recurrent self-connection's pre and post act is the
                # last hidden layer; its target is that hidden layer's
                # propagated target (the self-term rule).
                tgt = targets[n_trans - 1]
            if pair is None or tgt is None:
                grads.append(torch.zeros_like(geometry.params[name]))
                continue
            pre, post = pair
            delta = post - tgt  # [batch, out]
            # pseudo_grad = delta^T @ pre / batch -> [out, in]
            grad = delta.T @ pre / pre.shape[0]
            # Apply feedback_scale to compensate for vanishing targets in transpose feedback
            grads.append(grad * self.config.feedback_scale)
        return grads

    def _reconstruction_targets(
        self,
        acts: list[Tensor],
        y: Tensor,
        weight_names: list[str],
        geometry: Geometry,
    ) -> list[Tensor | None]:
        """Difference-target propagation through the forward map's own reconstruction.

        ``B_l`` is the polar factor of ``W_l``, drawn once from the weight
        the walk first sees and never trained. The walk keeps the
        difference-target correction, so it differs from the fixed-random box
        only in where B points — not in how much it amplifies.
        """
        targets: list[Tensor | None] = [None] * len(acts)
        targets[-1] = output_target(y, acts[-1])
        for layer in range(min(len(weight_names), len(acts) - 1) - 1, -1, -1):
            nxt = targets[layer + 1]
            weight = geometry.params[weight_names[layer]]
            if nxt is None or nxt.shape[-1] != weight.shape[0]:
                break
            inverse = self._reconstruction_inverse(weight_names[layer], weight)
            targets[layer] = acts[layer] + (nxt - acts[layer + 1]) @ inverse
        return targets

    def _reconstruction_inverse(self, name: str, weight: Tensor) -> Tensor:
        """The frozen polar reconstruction of one weight.

        For ``W = U Σ Vᵀ`` the exact inverse is ``U Σ⁻¹ Vᵀ``; a random
        initialisation makes its smallest singular value tiny, so the raw
        pseudoinverse would blow the walk up. ``U Vᵀ`` is that inverse
        whitened to unit gain: the weight's directions, none of its spectrum.
        ``reconstruction_rank`` keeps the top-r triplets (0 = all of them).
        """
        inverse = self._reconstruction.get(name)
        if (
            inverse is not None
            and inverse.shape == weight.shape
            and inverse.device == weight.device
            and inverse.dtype == weight.dtype
        ):
            return inverse
        with torch.no_grad():
            matrix = weight.detach().reshape(weight.shape[0], -1).float()
            left, _s, right = torch.linalg.svd(matrix, full_matrices=False)
            kept = min(self.config.reconstruction_rank or left.shape[1], left.shape[1])
            inverse = (left[:, :kept] @ right[:kept]).reshape(weight.shape)
            inverse = inverse.to(weight.dtype)
        self._reconstruction[name] = inverse
        return inverse

    def _fixed_targets(
        self,
        acts: list[Tensor],
        y: Tensor,
        weight_names: list[str],
        geometry: Geometry,
    ) -> list[Tensor | None]:
        """Difference-target propagation through a fixed random inverse.
        Each layer's map ``B_l`` is drawn once, orthogonally, from a generator
        seeded by the weight name, and never trained. The walk keeps the
        reconstruction correction, so it is the learned-inverse walk with a
        random B; the draw is deterministic across runs and seeds.
        """
        targets: list[Tensor | None] = [None] * len(acts)
        targets[-1] = output_target(y, acts[-1])
        for layer in range(min(len(weight_names), len(acts) - 1) - 1, -1, -1):
            nxt = targets[layer + 1]
            weight = geometry.params[weight_names[layer]]
            if nxt is None or nxt.shape[-1] != weight.shape[0]:
                break
            inverse = self._fixed_inverse(weight_names[layer], weight)
            targets[layer] = acts[layer] + (nxt - acts[layer + 1]) @ inverse
        return targets

    def _fixed_inverse(self, name: str, weight: Tensor) -> Tensor:
        """The frozen random inverse for one weight, drawn once per credit."""
        inverse = self._inverse.get(name)
        if (
            inverse is None
            or inverse.shape != weight.shape
            or inverse.device != weight.device
            or inverse.dtype != weight.dtype
        ):
            inverse = _fixed_random_matrix(
                f"target_inversion.{name}",
                *weight.shape,
                device=weight.device,
                dtype=weight.dtype,
                orthogonal=True,
            )
            self._inverse[name] = inverse
        return inverse

    def _learned_targets(
        self,
        acts: list[Tensor],
        y: Tensor,
        weight_names: list[str],
        geometry: Geometry,
    ) -> list[Tensor | None]:
        """Difference-target propagation through the learned inverse box.

        Each layer's inverse map ``B_l`` is regressed from the settled
        activations so that ``post @ B_l ≈ pre``. The walk is the transpose
        walk plus the reconstruction correction, so a layer whose inverse has
        not moved yet reproduces the transpose target. The inverse is fitted
        every ``feedback_update_every`` steps and blended at ``feedback_lr``.
        """
        targets: list[Tensor | None] = [None] * len(acts)
        targets[-1] = output_target(y, acts[-1])
        self._steps += 1
        update = self._steps % max(self.config.feedback_update_every, 1) == 0
        for layer in range(min(len(weight_names), len(acts) - 1) - 1, -1, -1):
            nxt = targets[layer + 1]
            if nxt is None:
                break
            weight = geometry.params[weight_names[layer]]
            if nxt.shape[-1] != weight.shape[0]:
                break
            inverse = self._inverse_map(
                weight_names[layer], weight, acts[layer], acts[layer + 1], update=update
            )
            targets[layer] = acts[layer] + (nxt - acts[layer + 1]) @ inverse
        return targets

    def _inverse_map(
        self,
        name: str,
        weight: Tensor,
        pre: Tensor,
        post: Tensor,
        *,
        update: bool,
    ) -> Tensor:
        """The inverse map for one weight, fitted in place from the batch.

        Initialised as the weight itself, so the first step walks the
        transpose map. A ridge solve regresses ``post @ B ≈ pre``; the
        adaptive box moves ``B`` along the reconstruction gradient instead
        of solving. Both stay under ``no_grad``: the inverse is credit state,
        not an autograd path.
        """
        inverse = self._inverse.get(name)
        if (
            inverse is None
            or inverse.shape != weight.shape
            or inverse.device != weight.device
        ):
            inverse = weight.detach().clone()
            self._inverse[name] = inverse
        if not update:
            return inverse
        with torch.no_grad():
            pre = pre.detach().float()
            post = post.detach().float()
            if self.config.adaptive_feedback:
                residual = pre - post @ inverse.float()
                step = self.config.feedback_lr * (post.T @ residual) / post.shape[0]
                inverse.add_(step.to(inverse.dtype))
                return inverse
            gram = post.T @ post
            scale = gram.diagonal().mean().clamp_min(1e-6)
            ridge = (
                1e-3
                * scale
                * torch.eye(gram.shape[0], device=gram.device, dtype=gram.dtype)
            )
            fitted = torch.linalg.solve(gram + ridge, post.T @ pre)
            rate = self.config.feedback_lr
            inverse.mul_(1 - rate).add_(fitted.to(inverse.dtype), alpha=rate)
            return inverse

    def _graph_target_grads(
        self,
        acts: list[Tensor],
        y: Tensor,
        weight_names: list[str],
        geometry: Geometry,
        pool: PoolContext,
    ) -> list[Tensor]:
        """Target propagation across a pooled readout (graph classification).

        Hidden acts are node-sized while the logits are graph-sized, so the
        output target lives in graph space and each node's hidden target is
        its graph's target (a broadcast, not the pool transpose). The head is
        credited against the pooled last hidden act.
        """
        if (
            len(acts) != len(weight_names) + 1
            or acts[-2].shape[0] != pool.index.numel()
        ):
            return [torch.zeros_like(geometry.params[name]) for name in weight_names]
        pooled = pool.pool_acts(acts)
        targets = _propagate_targets(pooled, y, weight_names, geometry)
        readout = len(weight_names) - 1
        grads: list[Tensor] = []
        for i, name in enumerate(weight_names):
            tgt = targets[i + 1]
            if tgt is None:
                grads.append(torch.zeros_like(geometry.params[name]))
                continue
            if i == readout:
                delta = acts[i + 1] - tgt
                grads.append(delta.T @ pooled[i] / delta.shape[0])
            else:
                delta = acts[i + 1] - pool.broadcast(tgt)
                grads.append(delta.T @ acts[i] / acts[i].shape[0])
        return grads

    def _cell_target_grads(
        self,
        acts: list[Tensor],
        y: Tensor,
        weight_names: list[str],
        geometry: Geometry,
        cells: tuple[int, int],
    ) -> list[Tensor]:
        """Target propagation across a cell-mode readout (NCA).

        The readout consumes the sample-mode flattened state, so the output
        target folds back to one row per cell by inverting the flatten. Each
        cell row then carries a target through the shared cell MLP: the delta
        weight's targets are the folded state targets, and the hidden targets
        are those passed through the delta weight's transpose.
        """
        folded = _fold_cell_targets(acts, y, weight_names, geometry, cells)
        if folded is None:
            return [torch.zeros_like(geometry.params[name]) for name in weight_names]
        out_target, state_target, hidden_target = folded
        rows = state_target.shape[0]
        return [
            (acts[1] - hidden_target).T @ acts[0] / rows,
            (acts[2] - state_target).T @ acts[1] / rows,
            (acts[-1] - out_target).T @ acts[-2] / out_target.shape[0],
        ]

    def _block_target_grads(
        self, acts: list[Tensor], y: Tensor, geometry: TileBlockGeometry
    ) -> list[Tensor]:
        """Tile meshes: targets propagate over the assembled blocks, grads
        scattered to per-edge weights (R11.1.4).
        """
        blocks = geometry.assemble_blocks(geometry.params)
        targets: list[Tensor] = [output_target(y, acts[-1])]
        for i in range(len(acts) - 2, -1, -1):
            targets.append(targets[-1] @ blocks[i])
        targets.reverse()
        batch = acts[0].shape[0]
        block_grads = [
            (acts[i + 1] - targets[i + 1]).T @ acts[i] / batch
            for i in range(len(acts) - 1)
        ]
        return geometry.scatter_block_grads(block_grads)

    def surrogate_objective(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> Tensor:
        """Sum of layer-local target matching errors."""
        nudged_acts = _acts_list(nudged_state.activations)
        if not nudged_acts or nudged_state.y is None:
            return torch.tensor(0.0)
        y = nudged_state.y
        weight_names = _learnable_weight_names(geometry.params)
        total = torch.tensor(0.0, device=nudged_acts[-1].device)
        if (cells := _cell_readout_shape(geometry)) is not None:
            folded = _fold_cell_targets(nudged_acts, y, weight_names, geometry, cells)
            if folded is not None:
                out_target, state_target, hidden_target = folded
                for act, tgt in (
                    (nudged_acts[1], hidden_target),
                    (nudged_acts[2], state_target),
                    (nudged_acts[-1], out_target),
                ):
                    total = total + ((act - tgt) ** 2).mean()  # ruff: ignore[non-augmented-assignment]
            return total
        targets = _propagate_targets(nudged_acts, y, weight_names, geometry)
        for i in range(1, len(nudged_acts)):
            tgt = targets[i]
            if tgt is None:
                continue
            delta = nudged_acts[i] - tgt
            total = total + (delta**2).mean()  # ruff: ignore[non-augmented-assignment]
        return total


class HomeostaticCredit(_SurrogateUndefined):
    """Homeostatic credit assignment (autonomous Lipschitz scaling).

    Per-layer scaling to keep activation norms near homeostatic_target.
    Pseudo-gradient: (mean|post| - target) * W / |W|_F (directional).

    AXIS ROLE (TODO18 4.3): dual role, documented on its identity card.
    This is a *constraint controller* expressed through the credit axis —
    the pseudo-gradient is error-blind (never sees y or loss) and purely
    norm-regulating, unlike error-driven credit families. It stays on the
    C-axis because the pipeline contract routes per-weight directional
    signals through ``compute_pseudo_gradient``; it must not be read as a
    learning signal in the Credit × Update mechanistic studies.
    """

    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE, Phase.NUDGED)
    error_blind: ClassVar[bool] = True
    requires_autograd: ClassVar[bool] = False

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="HomeostaticCredit",
        estimator_kind="objective_local",
        bias_reference="none",
        reference_equations="internal; homeostatic gain control (autonomous Lipschitz scaling)",
        deviations_from_literature=(
            "not error-driven: pseudo-gradient is loss-blind by construction",
        ),
        objective_function="minimize |mean|post-activation norm − homeostatic_target|²",
        pseudo_gradient_def="grad_W = (mean‖post‖₂ − target) · W / ‖W‖_F",
        symmetry_requirements=(),
        approximation_parameters=("homeostatic_target",),
        validated_limits=(
            "error_blind=True: a constraint controller, not a learning "
            "signal — measures chance by contract on a supervised task "
            "(mnist recurrent 0.233/0.300/0.333 vs a 0.333 majority; "
            "transformer+mnist flat at 0.1009 for 9 epochs, TODO88 N1/R4)",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        self.config = config or CreditAssignmentConfig.homeostatic()

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        free_state = states.get(Phase.FREE)
        if free_state is None or free_state.activations is None:
            return []

        acts = _acts_list(free_state.activations)
        if len(acts) < 2:
            return []

        weight_names = _learnable_weight_names(geometry.params)
        if not weight_names:
            return []

        target = self.config.homeostatic_target
        grads = []
        for post, name in zip(
            self._post_activations(acts, weight_names, geometry),
            weight_names,
            strict=True,
        ):
            weight = geometry.params[name]  # [out_dim, in_dim]
            if post is None:
                grads.append(torch.zeros_like(weight))
                continue

            # Mean post-activation norm (L2 across features, then mean across batch)
            post_norm = post.norm(dim=1).mean()  # scalar
            # Error from target
            err = post_norm - target
            # Direction: scale W by error, normalized by Frobenius norm
            weight_norm = weight.norm()
            if weight_norm > 0:
                grad = err * weight / weight_norm
            else:
                grad = torch.zeros_like(weight)
            grads.append(grad)

        return grads

    def _post_activations(
        self, acts: list[Tensor], weight_names: list[str], geometry: Geometry
    ) -> list[Tensor | None]:
        """Activation each weight's norm update regulates.

        Layered topologies pair a weight with the next act in the stack when
        the widths line up. The transformer's fused QKV projection widens to
        3d, which no act carries: its successor act is the attention context
        (after the attention narrows back to d), so the transformer path pairs
        every weight positionally with the act after its input.
        """
        if _is_transformer(geometry):
            if len(acts) < len(weight_names) + 1:
                return [None] * len(weight_names)
            return list(acts[1 : len(weight_names) + 1])
        return [
            pair[1] if pair is not None else None
            for pair in _weight_acts(weight_names, acts, geometry)
        ]


class PCALMCredit(_SurrogateUndefined):
    """PC-ALM local credit assignment: ΔW_l = -η * λ_l @ h_{l-1}^T / B.

    Uses the dual variables λ from PCALMDynamics (stored in the free-phase
    state's metrics["dual_vars"]) to compute layer-local Hebbian updates.
    No autograd through the settle loop is required — the primal-dual
    dynamics carry the credit signal in the dual variables.

    Reference: Seely & Gould (2026), arXiv:2605.31022
    Augmented Lagrangian Predictive Coding: ΔW_l ∝ -λ_l h_{l-1}^T
    """

    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE, Phase.NUDGED)
    error_blind: ClassVar[bool] = False
    requires_autograd: ClassVar[bool] = False

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="PCALMCredit",
        estimator_kind="gradient_approx",
        bias_reference="exact_tractable",
        reference_equations=(
            "Augmented Lagrangian Predictive Coding; Seely & Gould (2026), "
            "arXiv:2605.31022: ΔW_l ∝ -λ_l h_{l-1}^T"
        ),
        deviations_from_literature=(
            "dual variables λ carried by dynamics, not recomputed here",
            "optional credit_norm normalization (relative/rms/spectral)",
        ),
        objective_function="Augmented Lagrangian L_ρ at settled state",
        pseudo_gradient_def="ΔW_l = -λ_l @ h_{l-1}^T / (batch * β_dual)",
        symmetry_requirements=("none (local rule)",),
        approximation_parameters=("rho", "beta_dual"),
        validated_limits=(
            "gradient-equivalence vs BP cosine ≥ 0.8 at depth 100 (paper claim)",
            "depth-1000 trainable with proper initialization (Innocenti et al. 2026)",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        self.config = config or CreditAssignmentConfig.pc_alm()

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        # PC-ALM uses the NUDGED phase dual variables for weight updates
        # (free phase duals are zero when starting from feedforward pass)
        nudged_state = states.get(Phase.NUDGED)
        if nudged_state is None:
            return []

        # Get dual variables from state (prefer dedicated field, fallback to metrics)
        # The dedicated field (set by PCALMDynamics for the nudged phase),
        # read from whichever algebra carries it.
        dual_vars = state_dual_vars(nudged_state)
        # Fallback to metrics for backward compatibility
        if (
            dual_vars is None
            and hasattr(nudged_state, "metrics")
            and nudged_state.metrics
        ):
            dual_vars = nudged_state.metrics.get(
                "dual_vars_nudged"
            ) or nudged_state.metrics.get("dual_vars")

        if dual_vars is None or not isinstance(dual_vars, list):
            return []

        acts = (
            nudged_state.activations
            if isinstance(nudged_state.activations, list)
            else [nudged_state.activations]
            if nudged_state.activations is not None
            else []
        )

        if len(acts) < 2:
            return []

        weight_names = _learnable_weight_names(geometry.params)
        if not weight_names:
            return []

        grads = []
        for i, name in enumerate(weight_names):
            if i < len(dual_vars) and i < len(acts) - 1:
                lam = dual_vars[i]  # [B, D_l]
                h_pre = acts[i]  # [B, D_{l-1}]
                batch_size = h_pre.shape[0]
                grad = -(lam.T @ h_pre) / batch_size
                grads.append(grad)
            else:
                grads.append(torch.zeros_like(geometry.params[name]))

        return apply_norm(grads, self.config.credit_norm)


class LemmaCredit(LocalGoodnessCredit):
    """LEMMA per-layer closed-form credit (TODO18 2.4 disambiguation).

    ``LocalGoodnessCredit`` pinned to ``local_objective="lemma"``: the
    output differential e₁ is routed through fixed random inverse
    projections and each layer receives a closed-form modulated update —
    no second input-modulated forward pass. This is the algorithm the
    legacy ``create_pepita_mlp`` factory actually composed; the renamed
    ``create_lemma_mlp`` now states that honestly, and
    ``create_pepita_mlp`` composes the published PEPITA rule
    (:class:`PepitaCredit`). Boundary records (0.306 fixed-B, 0.107
    learned-B × Muon) apply to this family only.
    """

    def __init__(self, config: CreditAssignmentConfig | None = None):
        super().__init__(
            config or CreditAssignmentConfig.local_goodness(local_objective="lemma")
        )

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="LemmaCredit",
        estimator_kind="objective_local",
        bias_reference="none",
        reference_equations="LEMMA (Layer-wise Error-Modulated local credit); internal derivation, TODO15 §11-12",
        deviations_from_literature=(
            "fixed random inverse projections (orthogonal rows, feedback_scale)",
            "per-layer closed form, no autograd through the settle",
        ),
        objective_function=None,
        pseudo_gradient_def="ΔW_l ∝ −(e₁ @ Bᵀ)ᵀ a_pre from the modulated (nudged) pass, per layer",
        symmetry_requirements=("fixed random B, orthogonal rows",),
        approximation_parameters=(
            "feedback_scale",
            "feedback_matrix",
            "orthogonal_init",
        ),
        validated_limits=(
            "0.306 fixed-B × Muon",
            "0.107 learned-B × Muon",
            "harvest-audited plateau (TODO15 §12); mechanism-bound closed",
        ),
    )


class PepitaCredit:
    """Published PEPITA credit (arXiv 2201.11665) — the second-pass family.

    Contract: ``phases=(FREE,)`` and ``requires_autograd=False`` — the
    pipeline settles FREE only under no_grad; this credit builds ONE
    full-stack autograd graph inside ``compute_pseudo_gradient`` (the
    modulated second pass) and releases it on return. That whole-stack
    graph is inherent to the published algorithm: the backward pass is
    replaced by input modulation, not by a local transport — peak memory
    is backprop-class, the price of the rule's exactness.

    Mechanism (per step): δ = y − softmax(logits₁) from a no-grad first
    pass; x̃ = x + γ·δBᵀ with ONE fixed random B (out×in) drawn lazily
    from the global RNG (or ``config.feedback_matrix``); the pseudo-
    gradient is the exact autograd gradient of CE(f(x̃), y) — alignment
    with its own objective by construction, which is why the rule
    reaches BP parity while the per-layer closed-form LEMMA mode
    (``LocalGoodnessCredit`` with ``local_objective="lemma"``) does not
    (TODO15 §12: LEMMA cos ≈ 0 at every layer including the readout).

    The substrate is consumed through ``geometry.forward(x, substrate)``
    (precision/noise operators on both passes) — wired via the
    duck-typed ``set_substrate`` hook in ``compose_system``; a
    DigitalSubstrate is assumed when unset. Only ``feedback_scale`` (γ)
    and ``feedback_matrix`` (B) of the config are read.
    """

    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE,)
    error_blind: ClassVar[bool] = False
    requires_autograd: ClassVar[bool] = False

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="PepitaCredit",
        estimator_kind="objective_local",
        bias_reference="none",
        reference_equations="Dellaferrera & Kreiman 2022, arXiv 2201.11665",
        deviations_from_literature=(
            "feedback matrix B fixed (drawn lazily or supplied) — matches published one-B variant",
            "substrate operators applied on both passes via set_substrate wiring",
        ),
        objective_function=(
            "CE(f(x + γ·δBᵀ), y) on the modulated second pass for a class "
            "index; MSE for a continuous target"
        ),
        pseudo_gradient_def=(
            "exact autograd gradient of the second-pass loss; "
            "δ = target − prediction (one_hot(y) − softmax for a class index, "
            "y − logits for a continuous target)"
        ),
        symmetry_requirements=("none beyond the fixed random B (out×in)",),
        approximation_parameters=(
            "feedback_scale γ (sensitive; parity at 0.05)",
            "feedback_matrix B",
        ),
        validated_limits=("BP parity at γ=0.05 (0.884 vs 0.890, 3 seeds, MNIST)",),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        self.config = config or CreditAssignmentConfig.pepita()
        self._substrate: Substrate | None = None
        self._feedback_matrix: Tensor | None = None

    def _clip_grads(self, grads: list[Tensor]) -> list[Tensor]:
        """Per-parameter gradient clipping."""
        clip = getattr(self.config, "grad_clip", 1.0)
        if clip is None or clip <= 0 or not grads:
            return grads
        clipped = []
        for g in grads:
            gn = g.norm()
            if gn > clip:
                g = g * (clip / (gn + 1e-8))
            clipped.append(g)
        return clipped

    def set_substrate(self, substrate: Substrate) -> None:
        """Register the system's substrate (wired by ``compose_system``)."""
        self._substrate = substrate

    def _resolved_substrate(self) -> Substrate:
        """The wired substrate, or the documented digital default when unset.

        ``FeedforwardGeometry`` resolves a ``None`` substrate to a fresh
        ``DigitalSubstrate`` itself; doing it here keeps the ``Geometry``
        contract — whose ``forward`` takes a non-optional ``Substrate`` —
        honest for the backends that do not.
        """
        if self._substrate is None:
            from computronium.ontology.substrate import DigitalSubstrate

            self._substrate = DigitalSubstrate()
        return self._substrate

    def _modulated_input(self, x: Tensor, delta: Tensor) -> Tensor:
        b = self.config.feedback_matrix
        if b is None:
            # One fixed B per credit instance, drawn lazily from the global
            # RNG on first use (the documented contract above): redrawn only
            # when the cached draw cannot serve this call's shape/device.
            cached = self._feedback_matrix
            if (
                cached is None
                or cached.shape != (delta.shape[1], x.shape[1])
                or cached.device != x.device
                or cached.dtype != x.dtype
            ):
                cached = torch.randn(
                    delta.shape[1], x.shape[1], device=x.device, dtype=x.dtype
                )
                self._feedback_matrix = cached
            b = cached
        elif b.shape != (delta.shape[1], x.shape[1]):
            msg = (
                f"PepitaCredit: feedback_matrix shape {tuple(b.shape)} does not "
                f"match (out={delta.shape[1]}, in={x.shape[1]})"
            )
            raise ValueError(msg)
        return x + self.config.feedback_scale * (delta @ b)

    def _output_error(self, y: Tensor, logits: Tensor) -> Tensor:
        """δ = target − prediction, in the output's own units.

        A class index answers ``one_hot(y) − softmax(logits)``. A continuous
        target answers ``y − logits``: the same prediction error without the
        softmax, because a regression output is a value, not a categorical
        distribution (TODO91 §8 regression lane).
        """
        target = output_target(y, logits)
        if target.shape == logits.shape and y.is_floating_point():
            return target - logits
        return target - torch.softmax(logits, dim=-1)

    def _second_pass_loss(self, y: Tensor, logits: Tensor) -> Tensor:
        """The committed loss for this target kind: CE for a class index, MSE
        for a continuous value. Both rows come from the declared inventory."""
        target = output_target(y, logits)
        if target.shape == logits.shape and y.is_floating_point():
            return mean_squared_error(logits, target)
        return cross_entropy(logits, y)

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        free = states.get(Phase.FREE)
        if free is None or free.x is None or free.y is None:
            return []
        # The modulation is a flat-row product; a spatial task hands the raw
        # image and the geometry's own forward flattens it. Flatten here too so
        # the modulated stream is the geometry's own input width.
        x = free.x.flatten(1) if free.x.dim() > 2 else free.x
        y = free.y
        substrate = self._resolved_substrate()
        with torch.no_grad():
            logits1 = geometry.forward(x, substrate)
            delta = self._output_error(y, logits1)
        x_tilde = self._modulated_input(x, delta)
        weight_names = _learnable_weight_names(geometry.params)
        params = [geometry.params[n] for n in weight_names]
        with torch.enable_grad():
            loss2 = self._second_pass_loss(y, geometry.forward(x_tilde, substrate))
        grads = torch.autograd.grad(loss2, params)
        return self._clip_grads(list(grads))

    def compute_bias_pseudo_gradients(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> dict[str, Tensor]:
        """Bias gradients from the same modulated second pass."""
        free = states.get(Phase.FREE)
        if free is None or free.x is None or free.y is None:
            return {}
        x, y = free.x, free.y
        bias_names = [n for n in geometry.params if "bias" in n]
        if not bias_names:
            return {}
        substrate = self._resolved_substrate()
        with torch.no_grad():
            logits1 = geometry.forward(x, substrate)
            delta = self._output_error(y, logits1)
        x_tilde = self._modulated_input(x, delta)
        with torch.enable_grad():
            loss2 = self._second_pass_loss(y, geometry.forward(x_tilde, substrate))
        grads = torch.autograd.grad(loss2, [geometry.params[n] for n in bias_names])
        return dict(zip(bias_names, grads, strict=True))

    def surrogate_objective(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> Tensor:
        """The modulated second-pass CE — PEPITA's only real objective."""
        raise NotImplementedError(
            "PepitaCredit's objective lives in the modulated second pass; "
            "no phase-pair surrogate is defined"
        )


class GradientCredit:
    """Standard backprop credit (for comparison)."""

    @classmethod
    def reads(cls, config: CreditAssignmentConfig) -> frozenset[str] | None:
        """Exact backprop reads no credit field: the knobs live on the update.

        Measured 2026-11-25: sweeping ``credit.feedback_scale`` 0.015x..22.65x
        returned val_acc 0.9172 at every rung, so the ladder measured one cell
        four times. The declared empty set makes the screen measure the default
        once instead.
        """
        del config  # the gradient is the loss gradient; no credit knob binds
        return frozenset()

    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE, Phase.NUDGED)
    error_blind: ClassVar[bool] = False
    requires_autograd: ClassVar[bool] = True

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="GradientCredit",
        estimator_kind="exact",
        bias_reference="exact_tractable",
        reference_equations="Standard backpropagation; Rumelhart, Hinton & Williams (1986)",
        deviations_from_literature=(
            "weights-only by default (bias deltas 0.0, H2 contract); "
            "train_biases=True extends to biases. Measured 2026-12-07, "
            "digits/feedforward/L1, lr 0.05, kernel detached: 0.9222 at "
            "20 epochs frozen vs 0.9639 trained, and both 0.95+ at 40 — the "
            "contract costs early-epoch accuracy, not convergence",
            "missing-graph fail-loud: autograd grads that do not reach "
            "every learnable weight raise instead of zero-filling",
        ),
        objective_function="task loss on the nudged/output phase settle",
        pseudo_gradient_def="exact autograd ∂L/∂W via torch.autograd.grad (create_graph=False)",
        symmetry_requirements=("none",),
        approximation_parameters=("train_biases",),
        validated_limits=(
            "reference baseline: gradient-equivalence gates cos ≥ 0.9 "
            "(CE) / ≥ 0.6 (MSE); Mnist parity benchmark of record",
            "a frozen-bias cell is reachable by declaration and costs "
            "4 pp at 20 epochs on a deep ReLU stack (digits, above)",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        self.config = config or CreditAssignmentConfig.gradient()

    def gradient_of(
        self,
        loss: Tensor,
        targets: list[Tensor],
        *,
        retain_graph: bool = False,
    ) -> list[Tensor]:
        """Exact ``∂loss/∂targets``; raise when the graph misses a target.

        One choke point for every exact-gradient consumer: the credit itself
        and the hybrid head (which appends the boundary activation to the
        target list). A missing gradient is a fail-loud, not a zero-fill — a
        dynamics that detaches activations would silently degrade learning to
        the reached layers only.
        """
        grads = torch.autograd.grad(
            loss,
            targets,
            retain_graph=retain_graph,
            create_graph=False,
            allow_unused=True,
        )
        missing = [i for i, g in enumerate(grads) if g is None]
        if missing:
            raise RuntimeError(
                f"GradientCredit: no gradient reached target indices {missing}. "
                "The loss graph does not touch every requested tensor — a "
                "dynamics that detaches activations would silently degrade "
                "learning to the reached layers only. Zero-filling hides that."
            )
        return list(grads)

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        """Compute true gradients via autograd on nudged state loss."""
        if loss is None:
            return []
        weight_names = _learnable_weight_names(geometry.params)
        params = [geometry.params[n] for n in weight_names]
        # Retain graph if bias gradients will also be computed
        return self.gradient_of(loss, params, retain_graph=self.config.train_biases)

    def compute_bias_pseudo_gradients(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> dict[str, Tensor]:
        """Name-keyed gradients for 1-D params (opt-in via ``train_biases``).

        Default is the weights-only backprop contract (H2: bias deltas
        0.000, locked as intentional); ``train_biases`` extends the
        gradient to biases for contract-honest baselines.
        """
        if loss is None or not self.config.train_biases:
            return {}
        bias_names = [n for n, p in geometry.params.items() if p.ndim < 2]
        if not bias_names:
            return {}
        params = [geometry.params[n] for n in bias_names]
        grads = torch.autograd.grad(
            loss, params, retain_graph=False, create_graph=False, allow_unused=True
        )
        return {
            n: g.zero_like() if g is None else g
            for n, g in zip(bias_names, grads, strict=True)
            if g is not None
        }

    def surrogate_objective(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> Tensor:
        """The nudged loss is the surrogate objective for true gradients."""
        loss = nudged_state.loss
        if isinstance(loss, Tensor):
            return loss
        return torch.tensor(0.0)


# Alias for backwards compatibility
BackpropCredit = GradientCredit

from computronium.ontology.credit._estimators import (  # ruff: ignore[module-import-not-at-top-of-file]
    DiffusionEstimatorCredit as DiffusionEstimatorCredit,
)
from computronium.ontology.credit._estimators import (  # ruff: ignore[module-import-not-at-top-of-file]
    ForwardTangentCredit as ForwardTangentCredit,
)
from computronium.ontology.credit._estimators import (  # ruff: ignore[module-import-not-at-top-of-file]
    ScoreFunctionCredit as ScoreFunctionCredit,
)
from computronium.ontology.credit._estimators import (  # ruff: ignore[module-import-not-at-top-of-file]
    SettleAwareEstimatorCredit as SettleAwareEstimatorCredit,
)
from computronium.ontology.credit._estimators import (  # ruff: ignore[module-import-not-at-top-of-file]
    ZerothOrderCredit as ZerothOrderCredit,
)
from computronium.ontology.credit._surrogate import (  # ruff: ignore[module-import-not-at-top-of-file]
    SurrogateCredit as SurrogateCredit,
)
