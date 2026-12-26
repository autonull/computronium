"""Layer 3: StateDynamics — Forward Evolution & Settling."""

from __future__ import annotations

import math
from abc import abstractmethod
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Literal, Protocol, cast, runtime_checkable

import torch
from torch import Tensor, nn

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from computronium.ontology.geometry import Geometry
    from computronium.ontology.substrate import Substrate
    from computronium.state.composite import ActivityValue

from computronium.ontology._settle_kernel import (
    LayeredParams,
    SubstrateSettleKernel,
    _one_hot,
    compile_settle,
    extract_layered_params,
    nudged_output,
)
from computronium.ontology._utils import PoolContext, pool_context_of
from computronium.ontology.dynamics._registry import dynamics_backend
from computronium.ontology.dynamics._relaxation import prediction_relaxation
from computronium.ontology.dynamics._settle_driver import (
    FiniteGuard,
    SettleIterate,
    checkpointed,
    checkpointed_every,
    run_settle_loop,
)
from computronium.ontology.dynamics._state import (
    SettableState,
    set_state_field,
)
from computronium.ontology.dynamics._state import (
    is_composite_state as _is_composite_state,
)
from computronium.ontology.geometry import is_tile_block_geometry, layer_stack

GainControlMode = Literal["none", "unit_rms", "spectral"]

# Any state record the settle path accepts: SystemState, CompositeState, or
# any other object exposing the surface. The SystemState-only fields are
# genuinely absent on the z_t view, so those reads stay getattr-based.
type StateLike = SettableState

# Forward operator type: takes (input, weight) -> output
type ForwardOp = Callable[[Tensor, Tensor], Tensor]


def _apply_gain_control(acts: list[Tensor], mode: GainControlMode) -> list[Tensor]:
    """Settle-path gain homeostasis (TODO12 A5, RESEARCH4 Lever 3).

    Renormalizes hidden-layer activations at settle emit — the structural
    pipeline primitive replacing scattered per-rule renorms. "unit_rms" is
    the μPC recipe (a·√d/‖a‖ per sample); "spectral" rescales each hidden
    layer's batch matrix to unit spectral norm. Input and output layers
    pass through untouched (the output carries the readout logits); zero
    and non-finite layers pass through untouched — never fabricated signal.
    """
    if mode == "none" or len(acts) < 3:
        return acts
    out = list(acts)
    for i in range(1, len(acts) - 1):
        a = acts[i]
        if not torch.isfinite(a).all():
            continue
        if mode == "unit_rms":
            norm = a.float().norm(dim=-1, keepdim=True)
            scale = torch.where(
                norm > 0,
                a.shape[-1] ** 0.5 / (norm + 1e-8),
                torch.ones_like(norm),
            ).to(a.dtype)
            out[i] = a * scale
        else:  # "spectral"
            sigma = torch.linalg.matrix_norm(a.float(), ord=2)
            if sigma > 0:
                out[i] = (a.float() / (sigma + 1e-8)).to(a.dtype)
    return out


def _clamp_layer_norm(tensor: Tensor, max_norm: float) -> Tensor:
    """Scale each sample's row to at most ``max_norm`` (no-op below it)."""
    if max_norm <= 0:
        return tensor
    norms = tensor.norm(dim=-1, keepdim=True)
    scale = (max_norm / (norms + 1e-8)).clamp(max=1.0)
    return tensor * scale


def _clamp_activation_norms(acts: list[Tensor], max_energy: float) -> list[Tensor]:
    """Clamp per-layer activation norms to the energy budget."""
    if max_energy <= 0:
        return acts
    max_layer_norm = (2.0 * max_energy / max(1, len(acts) - 1)) ** 0.5
    return [_clamp_layer_norm(a, max_layer_norm) for a in acts]


def _bounded_layer_norm(tensor: Tensor, max_norm: float) -> Tensor:
    """Finite-input guard before the activation norm clamp."""
    if max_norm <= 0:
        return tensor
    finite = torch.nan_to_num(tensor, nan=0.0, posinf=max_norm, neginf=-max_norm)
    return _clamp_layer_norm(finite, max_norm)


# ============================================================
# State type detection helpers
# ============================================================


def _get_state_activity(state: StateLike) -> Mapping[str, ActivityValue] | None:
    """Get the activity dict from a CompositeState-shaped state, else None."""
    if _is_composite_state(state):
        return state.activity
    return None


def _energy_tensor(value: ActivityValue) -> Tensor:
    """Coerce an activity value to the tensor form used for energy sums."""
    match value:
        case Tensor():
            return value
        case int() | float():
            return torch.tensor(float(value))
        case list():
            if value and isinstance(value[0], Tensor):
                return value[-1]
            return torch.zeros(1)
        case dict():
            return torch.zeros(1)
        case _:
            return torch.zeros(1)


def _state_energy_vector(state: StateLike) -> Tensor:
    """The activity field an output-energy reads: the last activation, else
    the ``output`` activity."""
    acts = state.activations
    if acts is not None:
        acts = acts if isinstance(acts, list) else [acts]
        return acts[-1] if acts else torch.zeros(1)
    activity = _get_state_activity(state)
    if not activity:
        return torch.zeros(1)
    return _energy_tensor(activity.get("output", torch.zeros(1)))


def _create_output_state(
    state: StateLike,
    *,
    x: Tensor | None = None,
    output: Tensor | None = None,
    free_state: list[Tensor] | Tensor | None = None,
    nudged_state: list[Tensor] | Tensor | None = None,
    activations: list[Tensor] | Tensor | None = None,
    spike_counts: list[Tensor] | None = None,
    spike_rasters: list[list[Tensor]] | None = None,
    dual_vars: list[Tensor] | None = None,
) -> SettableState:
    """Create a new state of the same algebra with updated fields.

    The 5-D pipeline passes SystemState, the joint/plasticity path passes
    CompositeState; the returned record is always the algebra that came in
    (see ``_state.py`` for the decision that neither is canonical).
    """
    if _is_composite_state(state):
        from computronium.state import CompositeState

        activity = dict(state.activity)
        if x is not None:
            activity["x"] = x
        if output is not None:
            activity["output"] = output
        if free_state is not None:
            activity["free_state"] = free_state
        if nudged_state is not None:
            activity["nudged_state"] = nudged_state
        if activations is not None:
            activity["activations"] = activations
        if spike_counts is not None:
            activity["spike_counts"] = spike_counts
        if spike_rasters is not None:
            # spike_rasters is list[list[Tensor]] which is not in ActivityValue
            # Store as a special key that won't be used for energy computation
            activity["_spike_rasters"] = spike_rasters  # type: ignore[assignment]
        if dual_vars is not None:
            activity["dual_vars"] = dual_vars
        result: dict[str, ActivityValue] = activity
        return CompositeState(
            activity=result,
            plastic=state.plastic,
            substrate=state.substrate,
        )
    else:
        # SystemState - create new instance with updated fields
        from computronium.ontology.system import SystemState

        return SystemState(
            x=x if x is not None else getattr(state, "x", None),
            y=getattr(state, "y", None),
            activations=activations
            if activations is not None
            else getattr(state, "activations", None),
            free_state=free_state
            if free_state is not None
            else getattr(state, "free_state", None),
            nudged_state=nudged_state
            if nudged_state is not None
            else getattr(state, "nudged_state", None),
            pseudo_gradients=getattr(state, "pseudo_gradients", None),
            energy=getattr(state, "energy", None),
            loss=getattr(state, "loss", None),
            metrics=dict(getattr(state, "metrics", {}) or {}),
            spike_counts=spike_counts
            if spike_counts is not None
            else getattr(state, "spike_counts", None),
            spike_rasters=spike_rasters
            if spike_rasters is not None
            else getattr(state, "spike_rasters", None),
            dual_vars=dual_vars
            if dual_vars is not None
            else getattr(state, "dual_vars", None),
        )


# ============================================================
# StateDynamics Configuration
# ============================================================

#: The settle step's declared default: one value for the factory and for the
#: experiment space's ``dynamics_step_size_default`` prior (TODO119). The two
#: disagreed (factory 0.1, composed box 0.0316), and 0.1 is the collapsed
#: cell at the vision base box: measured 2026-12-04, mnist/L0, one epoch,
#: 0.8065 at 0.1 against 0.9171 at 0.0316. The ladder
#: 0.003/0.01/0.03/0.05/0.07/0.08/0.09 gave
#: 0.9008/0.9034/0.9119/0.9242/0.9246/0.9240/0.9151, so the plateau is
#: 0.05-0.08 and 0.0316 sits 0.0071 below it at seed 0.
SETTLE_STEP_DEFAULT: Final[float] = 0.0316227766

#: The settle step where the experiment space has calibrated a per-dynamics
#: prior (TODO119): the factory default and the prior row are the same value,
#: so direct construction trains the box every composed cell runs.
SETTLE_STEP_CALIBRATED: Final[Mapping[str, float]] = MappingProxyType({
    "diffusion": 0.001,
    "predictive_settling": 0.01,
})


def settle_step_default(dynamics: str) -> float:
    """The settle step's declared default for a dynamics: one declaration."""
    return SETTLE_STEP_CALIBRATED.get(dynamics, SETTLE_STEP_DEFAULT)


@dataclass(frozen=True, slots=True)
class StateDynamicsConfig:
    """Configuration for state dynamics/settling.

    Attributes:
        dynamics_type: "energy_minimization", "predictive_settling",
            "error_predictive_coding", "spike_integration", "instantaneous",
            "diffusion", "lazy", "pc_alm"
        max_steps: Maximum settling iterations
        convergence_threshold: Early stopping threshold
        convergence_start: Step to start checking convergence
        step_size: Learning rate for state updates
        beta: Nudge strength for energy-based methods
        momentum: Momentum coefficient for heavy-ball dynamics (energy_minimization)
        threshold: Spike threshold for spike_integration dynamics
        track_free_energy_per_iter: Record free energy at each iteration
            for Control-Lyapunov analysis
        gradient_checkpointing: Use gradient checkpointing to trade compute
            for memory during settling (energy_minimization only)
        compiled: Run the layered settle loop under ``torch.compile``
            (predictive_settling, digital substrate, no recurrent weights,
            no per-iteration energy tracking; other combinations fall back
            to the eager path). First call pays a one-time compile; measured
            ~2x end-to-end train_step speedup at depth 8 / 60 steps.
        gain_control: Settle-path gain homeostasis (TODO12 A5, RESEARCH4
            Lever 3): renormalize hidden-layer activations at settle emit.
            "unit_rms" rescales each hidden layer per-sample to unit RMS
            (μPC-style: a·√d/‖a‖); "spectral" rescales each hidden layer's
            batch matrix to unit spectral norm. Input and output layers
            pass through untouched (the output carries the readout
            logits); non-finite layers pass through untouched. Realized on
            instantaneous and error_predictive_coding settles; other
            dynamics ignore it until their own audited pull.
        rho: Augmented Lagrangian penalty parameter for PC-ALM dynamics.
            Controls the weight of the quadratic penalty term in the
            augmented Lagrangian. Higher values enforce constraints more
            strictly but may slow convergence.
        prospective_leak: Leaky integration coefficient for the dual
            variables in PC-ALM. 0.0 = pure PC-ALM (integral-only PI
            controller). Values > 0 interpolate toward prospective
            configuration (proportional component), recovering gradient
            alignment properties. Range: [0.0, 1.0].
        warm_start_duals: Whether to warm-start dual variables from the
            previous train step's nudged phase. Default True. When False,
            dual variables are reset to zero at the start of each settle.
        rho_schedule: Schedule for the augmented Lagrangian penalty
            parameter rho during training. "constant" keeps rho fixed;
            "linear" increases linearly from rho to rho_final over training;
            "cosine" uses a cosine annealing schedule.
        rho_final: Final value of rho for scheduled increase (used when
            rho_schedule != "constant").
        gradient_checkpointing: Use gradient checkpointing to trade compute
            for memory during the primal-dual relaxation loop (PC-ALM only).
            Checkpoints every k steps where k = max_steps // 4.
        max_energy: Maximum energy value before clamping (energy_minimization
            and lazy). Prevents numerical explosions in energy-based dynamics.
        dual_clip: Maximum L2 norm for dual variable updates (PC-ALM only).
            Clips the dual variable increment to prevent divergence.
            Default 1.0.
        primal_clip: Maximum L2 norm for primal gradient updates (PC-ALM only).
            Clips the total primal gradient before applying the step.
            Default 1.0.
        temperature: Langevin noise temperature for diffusion dynamics.
            ``1.0`` is the standard fluctuation-dissipation noise
            ``sqrt(2·step_size·temperature)``; ``0.0`` is the mean-field
            drift, the stationary mean the noisy settle samples around.
    """

    dynamics_type: str
    max_steps: int
    convergence_threshold: float
    convergence_start: int
    step_size: float
    beta: float
    momentum: float
    track_free_energy_per_iter: bool
    threshold: float = 1.0
    gradient_checkpointing: bool = False
    compiled: bool = False
    compiled_chunk_size: int = 5
    gain_control: GainControlMode = "none"
    rho: float = 1.0
    prospective_leak: float = 0.0
    warm_start_duals: bool = True
    rho_schedule: Literal["constant", "linear", "cosine"] = "constant"
    rho_final: float = 1.0
    max_energy: float = 1e6
    dual_clip: float = 1.0
    primal_clip: float = 1.0
    temperature: float = 1.0

    @classmethod
    def energy_minimization(  # ruff: ignore[too-many-arguments] (config mirrors the knobs)
        cls,
        *,
        # 10 steps is the measured optimum: on digits/L1, 5/10/20/30 steps gave
        # 0.717/0.803/0.781/0.767 accuracy at 5.0/8.7/15.8/22.7 s per cell.
        # Extra settling past 10 costs time and does not improve accuracy.
        max_steps: int = 10,
        convergence_threshold: float = 1e-3,
        convergence_start: int = 5,
        step_size: float = SETTLE_STEP_DEFAULT,
        beta: float = 0.5,
        momentum: float = 0.0,
        track_free_energy_per_iter: bool = False,
        gradient_checkpointing: bool = False,
        compiled: bool = True,
        compiled_chunk_size: int = 5,
        gain_control: GainControlMode = "none",
        max_energy: float = 1e6,
    ) -> StateDynamicsConfig:
        return cls(
            dynamics_type="energy_minimization",
            max_steps=max_steps,
            convergence_threshold=convergence_threshold,
            convergence_start=convergence_start,
            step_size=step_size,
            beta=beta,
            momentum=momentum,
            track_free_energy_per_iter=track_free_energy_per_iter,
            gradient_checkpointing=gradient_checkpointing,
            compiled=compiled,
            compiled_chunk_size=compiled_chunk_size,
            gain_control=gain_control,
            max_energy=max_energy,
        )

    @classmethod
    def predictive_settling(
        cls,
        *,
        max_steps: int = 30,
        convergence_threshold: float = 1e-4,
        convergence_start: int = 5,
        step_size: float = settle_step_default("predictive_settling"),
        beta: float = 0.5,
        momentum: float = 0.0,
        track_free_energy_per_iter: bool = False,
        compiled: bool = True,
    ) -> StateDynamicsConfig:
        return cls(
            dynamics_type="predictive_settling",
            max_steps=max_steps,
            convergence_threshold=convergence_threshold,
            convergence_start=convergence_start,
            step_size=step_size,
            beta=beta,
            momentum=momentum,
            track_free_energy_per_iter=track_free_energy_per_iter,
            compiled=compiled,
        )

    @classmethod
    def spike_integration(
        cls,
        *,
        max_steps: int = 30,
        convergence_threshold: float = 1e-4,
        convergence_start: int = 5,
        step_size: float = settle_step_default("spike_integration"),
        beta: float = 0.5,
        momentum: float = 0.0,
        threshold: float = 1.0,
        track_free_energy_per_iter: bool = False,
        compiled: bool = False,
    ) -> StateDynamicsConfig:
        return cls(
            dynamics_type="spike_integration",
            max_steps=max_steps,
            convergence_threshold=convergence_threshold,
            convergence_start=convergence_start,
            step_size=step_size,
            beta=beta,
            momentum=momentum,
            threshold=threshold,
            track_free_energy_per_iter=track_free_energy_per_iter,
            compiled=compiled,
        )

    @classmethod
    def instantaneous(
        cls,
        *,
        max_steps: int = 1,
        convergence_threshold: float = 1e-4,
        convergence_start: int = 1,
        step_size: float = settle_step_default("instantaneous"),
        beta: float = 0.1,
        momentum: float = 0.0,
        track_free_energy_per_iter: bool = False,
        gain_control: GainControlMode = "none",
    ) -> StateDynamicsConfig:
        return cls(
            dynamics_type="instantaneous",
            max_steps=max_steps,
            convergence_threshold=convergence_threshold,
            convergence_start=convergence_start,
            step_size=step_size,
            beta=beta,
            momentum=momentum,
            track_free_energy_per_iter=track_free_energy_per_iter,
            gain_control=gain_control,
        )

    @classmethod
    def diffusion(
        cls,
        *,
        max_steps: int = 30,
        convergence_threshold: float = 1e-4,
        convergence_start: int = 5,
        step_size: float = settle_step_default("diffusion"),
        beta: float = 0.5,
        momentum: float = 0.0,
        track_free_energy_per_iter: bool = False,
        temperature: float = 1.0,
    ) -> StateDynamicsConfig:
        """Diffusion-based dynamics for continuous-time settling.

        Implements the dynamics: dh/dt = -∇E(h) + noise
        where E is the energy function and noise models diffusion.
        ``temperature=0`` removes the noise and runs the mean-field drift.
        """
        return cls(
            dynamics_type="diffusion",
            max_steps=max_steps,
            convergence_threshold=convergence_threshold,
            convergence_start=convergence_start,
            step_size=step_size,
            beta=beta,
            momentum=momentum,
            track_free_energy_per_iter=track_free_energy_per_iter,
            temperature=temperature,
        )

    @classmethod
    def lazy(
        cls,
        *,
        max_steps: int = 30,
        convergence_threshold: float = 1e-4,
        convergence_start: int = 5,
        step_size: float = settle_step_default("lazy"),
        beta: float = 0.5,
        track_free_energy_per_iter: bool = False,
        compiled: bool = True,
        compiled_chunk_size: int = 5,
        max_energy: float = 1e6,
    ) -> StateDynamicsConfig:
        """Sequential (Gauss–Seidel) EqProp settle — lazy per-layer activation.

        Same symmetric-energy fixed point as energy_minimization, reached in
        systematically fewer sweeps: layers update one at a time per sweep,
        each reading its freshest neighbors. Layer-structured geometry
        required (fail-loud otherwise); no momentum.

        ``compiled`` runs the sweep chunk under ``torch.compile`` on a digital
        feedforward stack (gated by the lazy compiled-settle lock); other
        substrates, pool contexts, graph geometries and per-step telemetry
        fall back to the eager loop.
        """
        return cls(
            dynamics_type="lazy",
            max_steps=max_steps,
            convergence_threshold=convergence_threshold,
            convergence_start=convergence_start,
            step_size=step_size,
            beta=beta,
            momentum=0.0,
            track_free_energy_per_iter=track_free_energy_per_iter,
            compiled=compiled,
            compiled_chunk_size=compiled_chunk_size,
            max_energy=max_energy,
        )

    @classmethod
    def error_predictive_coding(
        cls,
        *,
        max_steps: int = 10,
        convergence_threshold: float = 1e-4,
        convergence_start: int = 1,
        step_size: float = settle_step_default("error_predictive_coding"),
        beta: float = 0.5,
        momentum: float = 0.0,
        track_free_energy_per_iter: bool = False,
        gain_control: GainControlMode = "none",
    ) -> StateDynamicsConfig:
        """Error-parameterized PC (ePC, Goemaere et al., arXiv:2505.20137, ICML 2026).

        Reparameterizes PC dynamics in terms of prediction errors εᵢ instead of
        states sᵢ. The state is sᵢ = ŝᵢ + εᵢ where ŝᵢ = f_θᵢ(sᵢ₋₁). Reverse-mode AD
        carries the output-loss gradient to all errors simultaneously — no signal
        decay — reaching the same PC equilibrium as sPC in a handful of steps.
        """
        return cls(
            dynamics_type="error_predictive_coding",
            max_steps=max_steps,
            convergence_threshold=convergence_threshold,
            convergence_start=convergence_start,
            step_size=step_size,
            beta=beta,
            momentum=momentum,
            track_free_energy_per_iter=track_free_energy_per_iter,
            gain_control=gain_control,
        )

    @classmethod
    def pc_alm(
        cls,
        *,
        max_steps: int = 30,
        convergence_threshold: float = 1e-4,
        convergence_start: int = 5,
        step_size: float = settle_step_default("pc_alm"),
        # The default is the measured completing value: 0.5 diverges at the
        # mnist/feedforward box and 0.05 completes (TODO115 P9). A declared
        # ceiling still refuses an explicit beta at or above it (TODO118).
        beta: float = 0.05,
        rho: float = 1.0,
        prospective_leak: float = 0.0,
        momentum: float = 0.0,
        track_free_energy_per_iter: bool = False,
        compiled: bool = True,
        warm_start_duals: bool = True,
        rho_schedule: Literal["constant", "linear", "cosine"] = "constant",
        rho_final: float = 1.0,
        dual_clip: float = 1.0,
        primal_clip: float = 1.0,
    ) -> StateDynamicsConfig:
        """Augmented Lagrangian Predictive Coding (PC-ALM; Seely & Gould 2026, arXiv:2605.31022).

        Layer-local primal–dual dynamics replacing global backprop. Each layer
        maintains primal states (activations) and dual states (Lagrange
        multipliers / PI controller state). The augmented Lagrangian:

            L_ρ = Σₗ ½‖hₗ − f_θₗ(hₗ₋₁)‖² + Σₗ ⟨λₗ, hₗ − f_θₗ(hₗ₋₁)⟩
                  + (ρ/2) Σₗ ‖hₗ − f_θₗ(hₗ₋₁)‖²

        Dynamics (discretized):
            cₗ = hₗ − f_θₗ(hₗ₋₁)         # constraint violation
            λₗ ← λₗ + step_size · cₗ       # dual update (PI controller)
            hₗ ← hₗ − step_size · (cₗ + λₗ + ρ·cₗ − Jₗ₊₁ᵀ·(cₗ₊₁ + λₗ₊₁ + ρ·cₗ₊₁))

        Weight update (local Hebbian):
            ΔWₗ ∝ −λₗ hₗ₋₁ᵀ

        Args:
            max_steps: Maximum primal–dual iterations (inference budget T)
            convergence_threshold: Early stopping on max constraint violation
            convergence_start: Step to begin convergence checking
            step_size: Primal/dual learning rate (ηₕ = η_λ)
            beta: Nudge strength for nudged phase (output layer)
            rho: Augmented Lagrangian penalty parameter (ρ ≥ 0)
            prospective_leak: Leaky dual integration coefficient α ∈ [0,1].
                0.0 = pure PC-ALM (integral-only). >0 recovers prospective
                configuration properties (proportional component).
            momentum: Heavy-ball momentum for primal updates
            track_free_energy_per_iter: Record L_ρ per iteration
            compiled: Use torch.compile for the settle loop
            warm_start_duals: Warm-start dual variables from previous step.
            rho_schedule: Schedule for rho: "constant", "linear", "cosine".
            rho_final: Final rho value for scheduled increase.
        """
        return cls(
            dynamics_type="pc_alm",
            max_steps=max_steps,
            convergence_threshold=convergence_threshold,
            convergence_start=convergence_start,
            step_size=step_size,
            beta=beta,
            momentum=momentum,
            track_free_energy_per_iter=track_free_energy_per_iter,
            compiled=compiled,
            rho=rho,
            prospective_leak=prospective_leak,
            warm_start_duals=warm_start_duals,
            rho_schedule=rho_schedule,
            rho_final=rho_final,
            dual_clip=dual_clip,
            primal_clip=primal_clip,
        )

    @classmethod
    def hyperparameters(cls, _primitive_name: str = "") -> dict[str, object]:
        """Hyperparameter ranges owned by the state_dynamics axis.

        These are the knobs the dynamics config reads. The sweep unions the
        hyperparameters() of all primitives named by a coordinate.

        Args:
            _primitive_name: The specific primitive name (e.g., "energy_minimization")
                to provide availability predicates for primitive-specific params.
        """
        from computronium.experiment.legality.dsl import expr_from_string

        # Base hyperparameters available for all dynamics primitives
        # Narrow domains to respect measured stability ceilings (TODO118 P2,
        # TODO128 R3):
        # - pc_alm has beta ceiling at 0.2; other dynamics default to 0.5.
        #   Set hi=0.5 so search stays within safe range for pc_alm while
        #   still reaching other dynamics' defaults.
        # - lazy has step_size ceiling at 10.0; set hi=9.9.
        base: dict[str, object] = {
            "max_steps": {
                "domain": (1, 200, "int"),
                "availability": None,
                "prior": None,
                "override_scope": "coordinate",
            },
            "convergence_threshold": {
                "domain": (1e-6, 1e-2, "log"),
                # The axis's ladder: measured 2026-12-07, ``lazy`` reads 0.083
                # at its declared default and 0.336 at the loose end, so the
                # settle tolerance is the knob the dynamics axis moves.
                "primary": True,
                "availability": None,
                "prior": None,
                "override_scope": "coordinate",
            },
            "convergence_start": {
                "domain": (1, 20, "int"),
                "availability": None,
                "prior": None,
                "override_scope": "coordinate",
            },
            "step_size": {
                "domain": (1e-5, 9.9, "log"),
                # Single-pass dynamics declare no settle step: measured
                # 2026-12-04, the composed cell's loss is bit-identical at
                # 1e-5/0.1/1.0 while only the contraction probe moves,
                # so the ladder was a phantom knob (TODO119 P3).
                "availability": expr_from_string('dynamics != "instantaneous"'),
                "prior": "dynamics_step_size_default",
                "override_scope": "coordinate",
            },
            "beta": {
                "domain": (1e-3, 0.5, "log"),
                "availability": expr_from_string(
                    'dynamics in ["energy_minimization", "predictive_settling", "error_predictive_coding", "spike_integration", "pc_alm"]'
                ),
                "prior": None,
                "override_scope": "coordinate",
            },
            "momentum": {
                "domain": (0.0, 0.99, "linear"),
                "availability": expr_from_string('dynamics == "energy_minimization"'),
                "prior": None,
                "override_scope": "coordinate",
            },
            "temperature": {
                "domain": (0.0, 1.0, "linear"),
                "availability": expr_from_string('dynamics == "diffusion"'),
                "prior": None,
                "override_scope": "coordinate",
            },
            "threshold": {
                "domain": (0.1, 5.0, "linear"),
                "availability": expr_from_string('dynamics == "spike_integration"'),
                "prior": None,
                "override_scope": "coordinate",
            },
            "rho": {
                "domain": (0.1, 10.0, "log"),
                "availability": expr_from_string('dynamics == "pc_alm"'),
                "prior": None,
                "override_scope": "coordinate",
            },
            "prospective_leak": {
                "domain": (0.0, 1.0, "linear"),
                "availability": expr_from_string('dynamics == "pc_alm"'),
                "prior": None,
                "override_scope": "coordinate",
            },
            "rho_final": {
                "domain": (0.1, 10.0, "log"),
                "availability": expr_from_string('dynamics == "pc_alm"'),
                "prior": None,
                "override_scope": "coordinate",
            },
        }

        return base


# ============================================================
# Compiled layered-settle loop (predictive_settling fast path)
# ============================================================


def _layered_settle_loop(
    acts: list[Tensor],
    weights: tuple[Tensor, ...],
    step_size: float,
    n_steps: int,
) -> list[Tensor]:
    """Top-down prediction / bottom-up error correction over all layers.

    Digital-substrate arithmetic inlined (``op(x, w) == x @ w.T`` — bitwise
    equal to the eager path, verified by the compiled-settle lock). The
    whole settle is one compiled graph: one launch per settle instead of
    per layer-step.
    """
    for _ in range(n_steps):
        new_acts: list[Tensor] = [acts[0]]
        for i, w in enumerate(weights):
            h_upper = acts[i + 1]
            error = acts[i] - h_upper @ w
            new_acts.append(h_upper + step_size * (error @ w.T))
        acts = new_acts
    return acts


_compiled_layered_settle = compile_settle(_layered_settle_loop)


# ============================================================
# Compiled LIF layer loop (spike_integration fast path)
# ============================================================


def _lif_layer_loop(
    I_syn: Tensor,
    step_size: float,
    threshold: float,
    n_steps: int,
) -> tuple[Tensor, Tensor]:
    """LIF membrane integration for one layer, whole loop as one graph.

    Bitwise-equal to the eager per-step collection (verified by the
    compiled-settle lock): membrane trajectory, per-step spike rasters
    stacked as ``[n_steps, batch, neurons]``.
    """
    v = torch.zeros_like(I_syn)
    rasters: list[Tensor] = []
    for _ in range(n_steps):
        v = v + step_size * (-v + I_syn)
        spikes = v > threshold
        rasters.append(spikes.float())
        v = torch.where(spikes, torch.zeros_like(v), v)
    return v, torch.stack(rasters)


_compiled_lif_layer = compile_settle(_lif_layer_loop)


# ============================================================
# StateDynamics Protocol
# ============================================================


@runtime_checkable
class StateDynamics(Protocol):
    """How the network's activations evolve over time (the forward pass).

    Encapsulates the differential equation or iterative map governing state
    evolution: energy minimization (EqProp), predictive settling (PC), spike
    integration (LIF), or instantaneous pass (backprop/FF). The StateDynamics
    uses Geometry.route() and Substrate operators to evolve the state. It
    produces free and nudged states for CreditAssignment.

    Canonical contract (read this before writing ``settle``/``compute_energy``;
    consolidated from the ePC landing retro, TODO.md R2.1):

    Activation layout:
        Layered states are ``[input, hidden1, ..., hiddenN, output]`` — the
        input tensor is element 0 and the network output is element -1.
        Consumers: ``_state_energy_vector`` (output-energy reads element -1),
        ``SubstrateSettleKernel.step`` (alignment 1:1 with
        ``extract_layered_params`` transitions), and CreditAssignment's
        per-layer correlation walks.

    Phase loop and energy timing:
        ``settle`` runs the free phase when ``target is None`` and the nudged
        phase otherwise. ``compute_energy`` is called by the pipeline *after*
        settle returns, reading the settled state — never mid-settle.

    Settle horizon and early stop (normative — the 0.2 defect):
        Four rules, all four of which a settle loop can violate silently:

        1. ``settle`` iterates until the convergence criterion is met or
           ``config.max_steps`` is reached. Not fewer.
        2. ``_settle_steps_used`` counts steps **actually executed**. It is
           truth telemetry, consumed by ``analysis/instruments.py`` to report
           a real horizon.
        3. The early-stop signal is a **separate** flag, ``_converged``, reset
           by ``_note_settle_start()`` at the start of *every* ``settle`` —
           including each phase of a free/nudged pair. Never test
           ``_settle_steps_used`` to decide whether to break: it is non-zero
           by the time the loop body runs, so such a loop breaks on step 0
           and every settle silently becomes a single forward pass. That is
           exactly the defect repaired in ``ff6528fb``, where it existed in
           four copies at once and left the free phase short of its fixed
           point, so the energy gap thermodynamic credit reads was noise.
        4. ``on_step(step, energy)`` fires **once per executed step**,
           independent of ``config.track_free_energy_per_iter``. Telemetry
           that is gated on an opt-in debug flag is not telemetry — and a
           settle that is handed a callback must not take a path that cannot
           honour it: every compiled/chunked fast path is selected only when
           ``on_step is None``.

        A whole-graph or compiled fast path that cannot early-stop
        (``_settle_compiled``, PC-ALM's full-horizon sweep) legitimately seeds
        ``_settle_steps_used = max_steps`` because that is the truth for that
        path. Do not read that as the rule being broken.

        Both helpers live on ``_SettleTelemetry``, which every settle-capable
        dynamics class inherits. ``tests/property/
        test_state_dynamics_protocol.py`` (``TestSettleHorizonTelemetry``)
        enforces rules 1-4, and reintroducing the break-on-horizon pattern
        makes it fail.

    Autograd context:
        Settle runs under the caller's ``no_grad`` by default. Implementations
        needing internal differentiation (ePC error gradients, diffusion
        Langevin steps) open ``with torch.enable_grad():`` around the reverse
        sweep and detach before returning. Out-of-place tensor adds are the
        graph-safety idiom — do not use ``+=`` on state tensors.

    Input flattening:
        Implementations flatten non-2-D inputs themselves
        (``x.flatten(1) if x.dim() > 2``); geometry may hand over raw
        image-shaped inputs.

    Free/nudged target semantics:
        ``target is None`` → write the settled acts to ``free_state``;
        ``target`` provided → nudge toward it (``beta * (one_hot - out)`` at
        the output layer) and write to ``nudged_state``. Both phases also
        populate ``activations``. Metrics schema: imp-46.

    The mutation contract below is enforced by the caller census AST lock
    (``tests/property/test_settle_caller_census.py``).

    State algebra:
        ``settle`` accepts and returns a ``SettableState`` — the structural
        surface both ``SystemState`` (5-layer pipeline) and
        ``CompositeState`` (z_t = activity/plastic/substrate) expose. It is
        annotated with the surface, not with one algebra, because the
        pipeline passes ``SystemState`` and every ``primitives/**`` kernel
        passes ``CompositeState``; naming either one is what forced the
        ``cast``s this contract removed. Fields outside that surface
        (``energy``, ``dual_vars``, ``spike_counts``, ``spike_rasters``) are
        ``SystemState``-only and are reached through the ``getattr``/
        ``setattr`` accessors above. Writes to the surface go through
        ``set_state_field`` because ``SettableState``'s members are
        read-only properties. The decision and its rejected alternative
        are recorded in ``_state.py``.
    """

    config: StateDynamicsConfig

    @abstractmethod
    def settle(
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
        on_step: Callable[[int, float], None] | None = None,
        *args,
        **kwargs,
    ) -> SettableState:
        """Settle the network to a fixed point (or run single pass).

        Args:
            state: Current system state (contains input x)
            geometry: Network topology for routing
            substrate: Physical substrate for operators/noise
            target: Optional target for nudged phase
            on_step: Optional callback invoked at each settle step with
                (step_index, current_energy). Used for live telemetry.

        Returns:
            Updated state with settled activations in state.activations

        Note:
            Canonical mutation contract (imp-27/imp-47): ``settle`` always
            returns the state to use — implementations may rebuild rather
            than mutate. Callers must bind and use the returned state;
            reading the input state after the call reads pre-settle
            activations.
        """
        ...

    @abstractmethod
    def compute_energy(self, state: SettableState, geometry: Geometry) -> Tensor:
        """Compute the energy of the current state.

        For energy-based dynamics (EqProp, Hopfield, PC), this is the
        Lyapunov function. For non-energy dynamics, returns a proxy.
        """
        ...


# ============================================================
# EnergyMinimizationDynamics: Full EqProp Implementation
# ============================================================


def _compute_hopfield_energy(
    all_acts: list[Tensor],
    geometry: Geometry,
    effective_weights: tuple[Tensor, ...] | None = None,
) -> Tensor:
    """Compute Hopfield energy for the current state.

    E = 0.5 * sum(h_i^2) - sum_{i,j} W_{ij} h_i h_j - sum_i b_i h_i
    For ReLU networks with symmetric weights approximation.

    Tile meshes answer through their block-view energy when the acts carry
    the settled block layout.

    Args:
        all_acts: List of activations [input, hidden1, ..., output]
        geometry: Network geometry
        effective_weights: Optional substrate-quantized weights (same order as
            geometry's feedforward weights). If provided, used for interaction
            energy instead of raw geometry.params.
    """
    # Fast path for tile geometries
    if _is_tile_geometry(geometry, all_acts):
        return _compute_tile_hopfield_energy(geometry, all_acts)

    # Standard path for layered geometries
    if not all_acts or len(all_acts) < 2:
        return torch.tensor(0.0, device=all_acts[0].device if all_acts else "cpu")

    acts = all_acts[1:]  # Skip input layer
    device = acts[0].device

    weight_names = _get_sorted_weight_names(geometry)
    if not weight_names:
        return torch.tensor(0.0, device=device)

    bias_names = _get_sorted_bias_names(geometry)
    num_hidden = len(acts) - 1
    num_ff_weights = len(weight_names)
    num_ff_biases = len(bias_names)

    total_energy = torch.tensor(0.0, device=device)

    # Self-energy: 0.5 * sum ||h||^2
    total_energy = total_energy + sum(0.5 * (h**2).sum() for h in acts)

    # Interaction energy: -sum h^T * W * h_prev
    # Use effective_weights if provided, otherwise fall back to geometry.params
    params_for_interaction = geometry.params
    if effective_weights is not None:
        # Create a params dict with effective weights
        params_for_interaction = dict(geometry.params)
        for i, w_name in enumerate(weight_names):
            if i < len(effective_weights):
                params_for_interaction[w_name] = effective_weights[i]

    total_energy = total_energy - _compute_interaction_energy(
        acts,
        weight_names,
        params_for_interaction,
        num_hidden,
        num_ff_weights,
        all_acts,
        pool_context_of(geometry),
    )

    # Bias energy: -sum h^T * b (biases not quantized by substrate)
    total_energy = total_energy - _compute_bias_energy(
        acts, bias_names, geometry.params, num_hidden, num_ff_biases
    )

    # Return mean per sample
    batch_size = acts[0].size(0)
    return total_energy / batch_size


def _init_settle_acts(
    geometry: Geometry,
    x: Tensor,
    substrate: Substrate,
    layered: LayeredParams,
    owner: str,
) -> list[Tensor]:
    """Initial activations ``[a_0..a_L]`` for a layered settle, one per transition.

    Block-view geometries (tile mesh) carry their transitions as per-edge block
    matrices and expose the matching ``[x, z_0..z_{L-1}, output]`` layout
    through ``settle_blocks``; every other geometry answers with
    ``forward_with_intermediates``. Both must line up with the extracted
    transitions or the settle would index mismatched activations.
    """
    builder = getattr(geometry, "settle_blocks", None)
    raw: list[Tensor] | None = (
        list(cast("list[Tensor]", builder(x, substrate)))
        if is_tile_block_geometry(geometry) and callable(builder)
        else geometry.forward_with_intermediates(x, substrate)
    )
    if raw is None or len(raw) != len(layered.weights) + 1:
        raise TypeError(
            f"{owner} requires feedforward intermediates matching "
            f"{len(layered.weights) + 1} transitions, got "
            f"{0 if raw is None else len(raw)}"
        )
    return raw


def _is_tile_geometry(geometry: Geometry, all_acts: list[Tensor]) -> bool:
    """Check if geometry is a tile mesh with block-view energy."""
    tile_energy = getattr(geometry, "hopfield_energy", None)
    block_count = getattr(geometry, "block_act_count", None)
    return (
        callable(tile_energy)
        and block_count is not None
        and len(all_acts) == block_count
    )


def _compute_tile_hopfield_energy(geometry: Geometry, all_acts: list[Tensor]) -> Tensor:
    """Compute energy using tile geometry's block-view method."""
    tile_energy = getattr(geometry, "hopfield_energy", None)
    if not callable(tile_energy):
        raise TypeError(
            f"Tile energy must be callable, got {type(tile_energy).__name__}"
        )
    return cast("Tensor", tile_energy(all_acts))


def _get_sorted_weight_names(geometry: Geometry) -> list[str]:
    """Extract and sort feedforward weight parameter names."""
    params = geometry.params
    weight_names = [
        n
        for n in params
        if "weight" in n and params[n].ndim == 2 and not n.startswith("recurrent")
    ]
    weight_names.sort(
        key=lambda x: (
            int(x.split("_")[1]) if "_" in x and x.split("_")[1].isdigit() else 0
        )
    )
    return weight_names


def _get_sorted_bias_names(geometry: Geometry) -> list[str]:
    """Extract and sort feedforward bias parameter names."""
    params = geometry.params
    bias_names = [
        n
        for n in params
        if "bias" in n and params[n].ndim == 1 and not n.startswith("recurrent")
    ]
    bias_names.sort(
        key=lambda x: (
            int(x.split("_")[1]) if "_" in x and x.split("_")[1].isdigit() else 0
        )
    )
    return bias_names


def _compute_interaction_energy(
    acts: list[Tensor],
    weight_names: list[str],
    params: dict[str, Tensor],
    num_hidden: int,
    num_ff_weights: int,
    all_acts: list[Tensor],
    pool: PoolContext | None = None,
) -> Tensor:
    """Compute interaction energy terms: -sum h^T * W * h_prev."""
    device = acts[0].device
    interaction_energy = torch.tensor(0.0, device=device)

    for i in range(len(acts)):
        h = acts[i]
        if i < num_hidden:
            weight_idx = i
            h_prev = acts[i - 1] if i > 0 else all_acts[0]
        else:
            weight_idx = num_ff_weights - 1
            h_prev = all_acts[0] if num_hidden == 0 else acts[i - 1]
        if (
            pool is not None
            and h_prev.shape[0] == pool.index.numel()
            and h.shape[0] == pool.counts.numel()
        ):
            # Pooled readout: the head term contracts the pooled node stack
            # the forward actually fed the head (TODO136 F11).
            h_prev = pool.pool(h_prev)

        if weight_idx < num_ff_weights:
            W = params[weight_names[weight_idx]]
            if W.shape[0] == h.shape[-1] and W.shape[1] == h_prev.shape[-1]:
                # Sum over every leading index (batch, or time × batch): the
                # 2-D trace and the 3-D time-major form are one contraction.
                interaction_energy = interaction_energy + ((h @ W) * h_prev).sum()

    return interaction_energy


def _compute_bias_energy(
    acts: list[Tensor],
    bias_names: list[str],
    params: dict[str, Tensor],
    num_hidden: int,
    num_ff_biases: int,
) -> Tensor:
    """Compute bias energy terms: -sum h^T * b."""
    device = acts[0].device
    bias_energy = torch.tensor(0.0, device=device)

    for i in range(len(acts)):
        h = acts[i]
        if i < num_hidden:
            bias_idx = i
        else:
            bias_idx = num_ff_biases - 1

        if bias_idx < num_ff_biases:
            b = params[bias_names[bias_idx]]
            if b.shape[0] == h.shape[-1]:
                bias_energy = bias_energy + (h @ b).sum()

    return bias_energy


def _add_stationary_row(
    hessian: Tensor,
    rhs: Tensor,
    *,
    offsets: list[int],
    sizes: list[int],
    layer: int,
    x_flat: Tensor,
    energy_acts: list[Tensor],
    layered: LayeredParams,
    target: Tensor | None,
    beta: float,
) -> None:
    """Add one layer's block row to the stationary linear system."""
    start = offsets[layer]
    end = offsets[layer + 1]
    eye = torch.eye(sizes[layer], dtype=hessian.dtype, device=hessian.device)
    hessian[start:end, start:end] += eye
    n_layers = len(energy_acts)
    weight_idx = layer if layer < n_layers - 1 else len(layered.weights) - 1
    weight = layered.weights[weight_idx]
    prev = x_flat if layer == 0 else energy_acts[layer - 1]
    if weight.shape == (sizes[layer], int(prev.shape[-1])):
        if layer == 0:
            rhs[:, start:end] = rhs[:, start:end] + prev @ weight.T
        else:
            prev_start = offsets[layer - 1]
            prev_end = offsets[layer]
            hessian[start:end, prev_start:prev_end] -= weight
            hessian[prev_start:prev_end, start:end] -= weight.T
    if layered.biases:
        bias_idx = layer if layer < n_layers - 1 else len(layered.biases) - 1
        bias = layered.biases[bias_idx]
        if bias is not None and bias.shape[0] == sizes[layer]:
            rhs[:, start:end] = rhs[:, start:end] + bias
    if layer == n_layers - 1 and target is not None and beta > 0:
        # The Hopfield term is the batch mean; the β nudge is the batch
        # sum. Multiply the stationarity condition by the batch size so the
        # nudge keeps the weight the energy gives it.
        scaled = beta * x_flat.shape[0]
        hessian[start:end, start:end] += 2.0 * scaled * eye
        rhs[:, start:end] = rhs[:, start:end] + 2.0 * scaled * _one_hot(
            target, energy_acts[layer]
        )


def _stationary_system(
    energy_acts: list[Tensor],
    x_flat: Tensor,
    layered: LayeredParams,
    target: Tensor | None,
    beta: float,
) -> tuple[Tensor, Tensor, list[int]]:
    """Assemble ``H h = b`` from the quadratic Hopfield energy."""
    sizes = [int(a.shape[-1]) for a in energy_acts]
    offsets = [0]
    for size in sizes:
        offsets.append(offsets[-1] + size)
    total = offsets[-1]
    dtype = energy_acts[0].dtype
    device = energy_acts[0].device
    hessian = torch.zeros((total, total), dtype=dtype, device=device)
    rhs = torch.zeros((x_flat.shape[0], total), dtype=dtype, device=device)
    for layer in range(len(energy_acts)):
        _add_stationary_row(
            hessian,
            rhs,
            offsets=offsets,
            sizes=sizes,
            layer=layer,
            x_flat=x_flat,
            energy_acts=energy_acts,
            layered=layered,
            target=target,
            beta=beta,
        )
    return hessian, rhs, offsets


class _SettleTelemetry:
    """Records the horizon (steps actually used) and the early stop of the
    most recent settle.

    ``_settle_steps_used`` is truth telemetry: it counts the steps that
    actually ran. ``_converged`` is the loop's stop signal and must stay
    separate -- a loop that tests ``_settle_steps_used`` for early exit
    breaks on the first iteration, because the horizon is non-zero by the
    time the body runs.

    ``_settle_steps_used`` is a **total**, not a horizon: a settle that runs
    once per layer executes ``_settle_horizon`` steps in each of
    ``_settle_layers`` layers, so the total can legitimately exceed the
    configured horizon. Reporting only the total is a lie to a log reader
    even when the code is right, so the two factors are reported alongside
    it and ``_settle_steps_used <= _settle_horizon * _settle_layers`` is
    locked (TODO35 §3.2). Consumers that divide by it -- energy per settle
    step -- want the total; consumers that display it want the ratio.
    """

    config: StateDynamicsConfig  # provided by every concrete dynamics class
    _settle_steps_used: int = 0
    _settle_layers: int = 1
    _converged: bool = False
    _energy_clamp_count: int = 0

    def _note_settle_start(self) -> None:
        self._converged = False
        self._settle_steps_used = 0
        self._settle_layers = 1
        # Note: _energy_clamp_count accumulates across free/nudged phases per cell
        # Reset only at cell initialization (in __init__)

    @property
    def _settle_horizon(self) -> int:
        """The configured per-layer horizon.

        Read from the config rather than latched at settle start, so a
        dynamics that runs a single pass without calling
        :meth:`_note_settle_start` (``InstantaneousDynamics``) still reports a
        horizon of 1 rather than a stale 0.
        """
        return self.config.max_steps

    def _mark_converged(self, step: int) -> None:
        self._settle_steps_used = step + 1
        self._converged = True


@dynamics_backend("energy_minimization")
class EnergyMinimizationDynamics(_SettleTelemetry):
    """Energy-based settling (Equilibrium Propagation, Hopfield, CHL).

    Supports heavy-ball momentum for accelerated convergence.
    Implements the contrastive nudged phase: output layer receives
    beta * (target - output) during the nudged phase.

    Gradient checkpointing trades compute for memory by recomputing
    intermediate activations during backward pass.

    Free energy tracking enables Control-Lyapunov analysis of the
    thermodynamic contrast between free and nudged phases.
    """

    def __init__(self, config: StateDynamicsConfig | None = None):
        self.config = config or StateDynamicsConfig.energy_minimization()
        self._velocity: list[Tensor] | None = None
        self._free_energy_history: list[float] | None = None
        self._settle_steps_used: int = 0
        self._last_kernel: SubstrateSettleKernel | None = None

    def settle(  # ruff: ignore[too-many-statements-in-try-clause]
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
        on_step: Callable[[int, float], None] | None = None,
        *args,
        **kwargs,
    ) -> SettableState:
        """Run settling iterations for full multi-layer EqProp dynamics."""
        if state.x is None:
            return state

        # Common setup
        all_acts, kernel, beta, use_checkpointing, use_compiled, compiled_path_type = (
            self._setup_settle(state, geometry, substrate, target, on_step, **kwargs)
        )
        if all_acts is None:
            return state

        if kernel is None:
            raise RuntimeError("settle kernel was not initialised")

        # Store kernel for use in compute_energy (effective weights)
        self._last_kernel = kernel

        # Execute the appropriate settling path
        if use_compiled:
            assert compiled_path_type is not None, (
                "compiled_path_type must be set when use_compiled=True"
            )
            all_acts = self._settle_compiled(
                all_acts, kernel, beta, target, compiled_path_type
            )
        elif use_checkpointing:
            all_acts = self._settle_checkpointed(
                all_acts, kernel, beta, target, geometry, on_step
            )
        else:
            all_acts = self._settle_eager(
                all_acts, kernel, beta, target, geometry, on_step
            )

        # Finalize state
        return self._finalize_settle(state, all_acts, target)

    def _setup_settle(  # ruff: ignore[too-many-branches, complex-structure]
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None,
        on_step: Callable[[int, float], None] | None,
        **kwargs,
    ) -> tuple[
        list[Tensor] | None,
        SubstrateSettleKernel | None,
        float,
        bool,
        bool,
        str | None,  # compiled_path_type: "digital", "analog", "simple_noise", or None
    ]:
        """Common setup for all settling paths."""
        # Get initial activations from geometry
        block_builder = getattr(geometry, "settle_blocks", None)
        x = state.x
        if x is None:
            return None, None, 0.0, False, False, None
        if callable(block_builder):
            all_acts: list[Tensor] = list(
                cast("list[Tensor]", block_builder(x, substrate, **kwargs))
            )
        else:
            all_acts = list(
                cast(
                    "list[Tensor]",
                    geometry.forward_with_intermediates(x, substrate, **kwargs),
                )
            )
        if not all_acts:
            return None, None, 0.0, False, False, None

        # Extract layered params and construct settle kernel
        params = extract_layered_params(geometry)
        if params is None:
            raise TypeError("Energy-based settling requires a layered geometry")
        kernel = SubstrateSettleKernel(
            substrate=substrate,
            params=params,
            step_size=self.config.step_size,
            momentum=self.config.momentum,
            residual=params.residual,
            pool=pool_context_of(geometry),
        )

        # Initialize velocity for momentum
        num_hidden = len(all_acts) - 2
        if self.config.momentum > 0:
            self._velocity = [
                torch.zeros_like(all_acts[i + 1]) for i in range(num_hidden)
            ]
        else:
            self._velocity = None

        # Initialize free energy history
        if self.config.track_free_energy_per_iter:
            self._free_energy_history = [
                _compute_hopfield_energy(all_acts, geometry).item()
            ]
        else:
            self._free_energy_history = None

        beta = self.config.beta if target is not None else 0.0

        # Determine checkpointing strategy
        use_checkpointing = self._determine_checkpointing(all_acts, geometry)

        # Determine if compiled path can be used and which type
        # Base requirements: compiled enabled, no momentum, no recurrent weights,
        # no checkpointing, no free energy tracking, and no per-step telemetry
        # request (the chunked path cannot report a per-step callback, and a
        # telemetry request that silently resolves to a different path is the
        # defect this condition closes).
        base_compiled = (
            self.config.compiled
            and self.config.momentum == 0.0
            and kernel.params.recurrent_weight is None
            and not use_checkpointing
            and not self.config.track_free_energy_per_iter
            and on_step is None
            # Graph geometry settles eager: batched node counts are
            # symbolic per batch and the compiled layered loop cannot
            # assume them (measured 2026-12-12, TODO136 F11: Dynamo
            # fake-tensor failure on graph_classification).
            and not getattr(geometry, "accepts_graph_kwargs", False)
        )

        compiled_path_type = None
        if base_compiled:
            substrate_name = type(substrate).__name__
            if substrate_name == "DigitalSubstrate":
                compiled_path_type = "digital"
            elif substrate_name == "AnalogSubstrate":
                compiled_path_type = "analog"
            elif substrate_name in {
                "NeuromorphicSubstrate",
                "OpticalSubstrate",
                "SparseSubstrate",
            }:
                compiled_path_type = "simple_noise"

        # A substrate with no compiled kernel (ternary, memristive, complex,
        # quantum) has no compiled path type; the eager loop is the contract.
        # Passing ``base_compiled=True`` there tripped the assert (measured
        # 2026-11-13, TODO91 S6: ternary + energy_minimization + fast_weights).
        return (
            all_acts,
            kernel,
            beta,
            use_checkpointing,
            base_compiled and compiled_path_type is not None,
            compiled_path_type,
        )

    def _determine_checkpointing(
        self, all_acts: list[Tensor], geometry: Geometry
    ) -> bool:
        """Auto-detect gradient checkpointing strategy."""
        device = all_acts[0].device
        use_checkpointing = self.config.gradient_checkpointing
        if use_checkpointing and device.type == "cpu":
            return False  # Never checkpoint on CPU
        if use_checkpointing is False and device.type == "cuda":
            try:  # ruff: ignore[too-many-statements-in-try-clause]
                free_vram, _ = torch.cuda.mem_get_info(device)
                total_params = sum(
                    p.numel() for p in geometry.params.values() if p.requires_grad
                )
                hidden_size = all_acts[1].numel() // all_acts[1].shape[0]
                batch_size = all_acts[0].shape[0]
                est_activation_mem = (
                    self.config.max_steps
                    * (len(layer_stack(geometry) or ()))
                    * batch_size
                    * hidden_size
                    * 4
                )
                est_total = total_params * 4 * 3 + est_activation_mem
                if est_total > free_vram * 0.8:
                    return True
            except Exception:  # ruff: ignore[try-except-pass]
                # VRAM query failed; fall back to configured value
                pass
        return use_checkpointing

    def _settle_compiled(
        self,
        all_acts: list[Tensor],
        kernel: SubstrateSettleKernel,
        beta: float,
        target: Tensor | None,
        compiled_path_type: str,
    ) -> list[Tensor]:
        """Compiled fast path: chunked settle with early stopping.

        Each driver iteration advances ``compiled_chunk_size`` steps in one
        compiled graph; the host convergence check runs at the chunk boundary.
        The delta it compares is the chunk's **last step**, not the whole
        chunk — a boundary-to-boundary delta would make
        ``convergence_threshold`` mean ``chunk_size`` times as much, so the
        compiled path would settle to a different state than the eager one
        for one config (measured 2026-11-14: eager converged in 6 steps,
        chunked ran the whole 400-step horizon).
        """
        from computronium.ontology._settle_kernel import (
            _compiled_eqprop_settle_chunk,
            _compiled_eqprop_settle_chunk_analog,
            _compiled_eqprop_settle_chunk_simple_noise,
        )

        self._note_settle_start()
        chunk_size = min(self.config.compiled_chunk_size, self.config.max_steps)
        chunks = math.ceil(self.config.max_steps / chunk_size)
        iterate = SettleIterate(all_acts)
        state = {"steps": 0, "previous_output": all_acts[-1].detach()}

        def _advance(_chunk: int) -> None:
            steps_executed = state["steps"]
            current_chunk = min(chunk_size, self.config.max_steps - steps_executed)
            acts = iterate.value

            if compiled_path_type == "analog":
                substrate = kernel.substrate
                acts, previous_output = _compiled_eqprop_settle_chunk_analog(
                    acts,
                    kernel.params.weights,
                    kernel.params.biases,
                    kernel.params.activations,
                    self.config.step_size,
                    beta,
                    target,
                    current_chunk,
                    substrate.config.noise_level,
                    substrate.config.weight_bounds,
                    kernel.params.residual,
                )
            elif compiled_path_type == "simple_noise":
                substrate = kernel.substrate
                acts, previous_output = _compiled_eqprop_settle_chunk_simple_noise(
                    acts,
                    kernel.params.weights,
                    kernel.params.biases,
                    kernel.params.activations,
                    self.config.step_size,
                    beta,
                    target,
                    current_chunk,
                    substrate.config.noise_level,
                    kernel.params.residual,
                )
            else:  # "digital"
                acts, previous_output = _compiled_eqprop_settle_chunk(
                    acts,
                    kernel.params.weights,
                    kernel.params.biases,
                    kernel.params.activations,
                    self.config.step_size,
                    beta,
                    target,
                    current_chunk,
                    kernel.params.residual,
                )
            iterate.value = list(acts)
            state["previous_output"] = previous_output.detach()
            state["steps"] = steps_executed + current_chunk

        def _observe(_chunk: int) -> bool:
            steps_executed = state["steps"]
            if steps_executed < self.config.convergence_start:
                return False
            delta = torch.dist(
                iterate.value[-1], state["previous_output"], p=float("inf")
            ).item()
            if delta < self.config.convergence_threshold:
                self._mark_converged(steps_executed - 1)
                return True
            return False

        run_settle_loop(_advance, max_steps=chunks, after_step=_observe)
        self._settle_steps_used = state["steps"]
        return iterate.value

    def _settle_checkpointed(
        self,
        all_acts: list[Tensor],
        kernel: SubstrateSettleKernel,
        beta: float,
        target: Tensor | None,
        geometry: Geometry,
        on_step: Callable[[int, float], None] | None,
    ) -> list[Tensor]:
        """Checkpointed settling path for memory efficiency."""

        def _kernel_step(
            step: int,
        ) -> tuple[list[Tensor], list[Tensor] | None]:
            acts, velocity = iterate.value
            return kernel.step(acts, beta, target, velocity)

        self._note_settle_start()
        iterate = SettleIterate((all_acts, self._velocity))
        previous = SettleIterate(all_acts[-1].detach())
        advance = checkpointed(_kernel_step)
        guard = FiniteGuard()

        def _step(step: int) -> None:
            acts, _ = iterate.value
            previous.value = acts[-1].detach()
            iterate.value = advance(step)
            # Clamp activation norms to prevent energy explosion (TODO39 P0.3)
            acts_clamped = _clamp_activation_norms(
                iterate.value[0], self.config.max_energy
            )
            iterate.value = (acts_clamped, iterate.value[1])
            self._velocity = iterate.value[1]

        def _observe(step: int) -> bool:
            guard.observe(
                "activations (energy_minimization settle)", iterate.value[0], step
            )
            self._track_free_energy_and_check_convergence(
                iterate.value[0], geometry, step, previous.value, on_step
            )
            return self._converged

        self._settle_steps_used = run_settle_loop(
            _step,
            max_steps=self.config.max_steps,
            after_step=_observe,
            guard=guard,
        )
        return iterate.value[0]

    def _settle_eager(
        self,
        all_acts: list[Tensor],
        kernel: SubstrateSettleKernel,
        beta: float,
        target: Tensor | None,
        geometry: Geometry,
        on_step: Callable[[int, float], None] | None,
    ) -> list[Tensor]:
        """Eager (non-checkpointed) settling path."""
        self._note_settle_start()
        iterate = SettleIterate(all_acts)
        previous = SettleIterate(iterate.value[-1])
        guard = FiniteGuard()

        def _step(step: int) -> None:
            previous.value = iterate.value[-1]
            new_acts, new_velocity = kernel.step(
                iterate.value, beta, target, self._velocity
            )
            # Clamp activation norms to prevent energy explosion (TODO39 P0.3)
            new_acts = _clamp_activation_norms(new_acts, self.config.max_energy)
            if new_velocity is not None:
                self._velocity = new_velocity
            iterate.value = new_acts

        def _observe(step: int) -> bool:
            guard.observe(
                "activations (energy_minimization eager settle)", iterate.value, step
            )
            self._track_free_energy_and_check_convergence(
                iterate.value, geometry, step, previous.value, on_step
            )
            return self._converged

        self._settle_steps_used = run_settle_loop(
            _step,
            max_steps=self.config.max_steps,
            after_step=_observe,
            guard=guard,
        )
        return iterate.value

    def _track_free_energy_and_check_convergence(
        self,
        acts: list[Tensor],
        geometry: Geometry,
        step: int,
        prev_output: Tensor,
        on_step: Callable[[int, float], None] | None,
    ) -> None:
        """Track free energy and check convergence criteria."""
        if self._free_energy_history is not None or on_step is not None:
            # Use effective weights from kernel if available (for substrate quantization)
            effective_weights = None
            if self._last_kernel is not None:
                effective_weights = self._last_kernel.effective_weights()
            energy_val = _compute_hopfield_energy(
                acts, geometry, effective_weights
            ).item()
            # Clamp energy to prevent numerical explosions (TODO39 P0.3) - symmetric clamp
            max_e = self.config.max_energy
            clamped_val = max(-max_e, min(energy_val, max_e))
            if clamped_val != energy_val:
                import logging

                logging.getLogger(__name__).debug(
                    "Energy clamped: %s -> %s (max_energy=%s). Consider reducing step_size or increasing max_energy.",
                    energy_val,
                    clamped_val,
                    max_e,
                )
                self._energy_clamp_count += 1
            energy_val = clamped_val
            if self._free_energy_history is not None:
                self._free_energy_history.append(energy_val)
            if on_step is not None:
                on_step(step, energy_val)

        if step >= self.config.convergence_start:
            delta = torch.dist(acts[-1], prev_output, p=float("inf")).item()
            if delta < self.config.convergence_threshold:
                self._mark_converged(step)

    def _finalize_settle(
        self,
        state: SettableState,
        all_acts: list[Tensor],
        target: Tensor | None,
    ) -> SettableState:
        """Finalize the state after settling."""
        if target is None:
            set_state_field(state, "free_state", all_acts)
        else:
            set_state_field(state, "nudged_state", all_acts)
        set_state_field(state, "activations", all_acts)
        return state

    def compute_energy(self, state: SettableState, geometry: Geometry) -> Tensor:
        """Compute free energy (Hopfield energy) for the current state."""
        acts = state.free_state
        if acts is None:
            acts = state.nudged_state
        if acts is None:
            acts = state.activations
        if acts is None:
            return torch.tensor(0.0)
        if isinstance(acts, list):
            # Use hidden + output layers
            # Use effective weights from kernel if available (for substrate quantization)
            effective_weights = None
            if self._last_kernel is not None:
                effective_weights = self._last_kernel.effective_weights()
            energy_val = _compute_hopfield_energy(acts, geometry, effective_weights)
            max_e = self.config.max_energy
            clamped = energy_val.clamp(-max_e, max_e)
            if not torch.allclose(clamped, energy_val):
                import logging

                logging.getLogger(__name__).debug(
                    "Energy clamped in compute_energy: %s -> %s (max_energy=%s)",
                    energy_val.item(),
                    clamped.item(),
                    max_e,
                )
                self._energy_clamp_count += 1
            return clamped
        return (acts**2).mean()

    def get_free_energy_history(self) -> list[float] | None:
        """Return the free energy history tracked during settling.

        Returns None if tracking was not enabled (track_free_energy_per_iter=False).
        """
        return self._free_energy_history


# ============================================================
# Other Default/Reference StateDynamics Implementations
# ============================================================


@dynamics_backend("predictive_settling")
class PredictiveSettlingDynamics(_SettleTelemetry):
    """Predictive coding settling (Rao & Ballard, Whittington & Bogacz).

    Minimizes prediction error via iterative inference.
    """

    def __init__(self, config: StateDynamicsConfig | None = None):
        self.config = config or StateDynamicsConfig.predictive_settling()

    def settle(
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
        on_step: Callable[[int, float], None] | None = None,
        *args,
        **kwargs,
    ) -> SettableState:
        """Predictive coding settling: minimize prediction error."""
        x = state.x
        if x is None:
            raise ValueError("State must contain input 'x'")

        # Clamp step_size for numerical stability (prevents NaN/Inf at step 0)
        max_step_size = 0.5
        effective_step_size = min(self.config.step_size, max_step_size)

        self._init_free_energy_history()

        # Dispatch to appropriate settling strategy based on geometry
        self._note_settle_start()
        if hasattr(geometry, "_graph"):
            return self._settle_tile(
                state, x, geometry, substrate, target, on_step, effective_step_size
            )

        layered = extract_layered_params(geometry)
        if layered is not None and len(layered.weights) > 0:
            return self._settle_layered(
                state,
                x,
                geometry,
                layered,
                substrate,
                target,
                on_step,
                effective_step_size,
            )

        # Fallback: standard predictive coding for recurrent geometries
        return self._settle_recurrent(
            state, x, geometry, substrate, target, on_step, effective_step_size
        )

    def _init_free_energy_history(self) -> None:
        """Initialize free energy history tracking."""
        if self.config.track_free_energy_per_iter:
            self._free_energy_history = []
        else:
            self._free_energy_history = None

    def _settle_recurrent(
        self,
        state: SettableState,
        x: Tensor,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None,
        on_step: Callable[[int, float], None] | None,
        step_size: float,
    ) -> SettableState:
        """Standard predictive coding settling for recurrent geometries."""
        h = substrate.initial_state(x)
        op = substrate.get_forward_operator()
        iterate = SettleIterate(h)
        guard = FiniteGuard()

        def _step(step: int) -> None:
            prediction = geometry.route(iterate.value)
            prediction = self._match_prediction_shape(prediction, iterate.value)
            error = x - prediction
            iterate.value = iterate.value + step_size * op(
                error,
                geometry.params.get(
                    "weight", torch.eye(iterate.value.shape[-1], device=h.device)
                ),
            )
            guard.observe(
                "activations (predictive_settling recurrent settle)",
                iterate.value,
                step,
            )
            self._track_free_energy_recurrent(error, step, on_step)

        self._settle_steps_used = run_settle_loop(
            _step, max_steps=self.config.max_steps, guard=guard
        )

        return _create_output_state(
            state,
            x=x,
            output=iterate.value,
            free_state=[iterate.value] if target is None else None,
            nudged_state=[iterate.value] if target is not None else None,
            activations=[iterate.value],
        )

    def _match_prediction_shape(self, prediction: Tensor, h: Tensor) -> Tensor:
        """Ensure prediction matches input dimension for shape-safe error computation."""
        if prediction.shape[-1] != h.shape[-1]:
            if prediction.shape[-1] >= h.shape[-1]:
                prediction = prediction[..., : h.shape[-1]]
            else:
                pad_size = h.shape[-1] - prediction.shape[-1]
                prediction = torch.nn.functional.pad(prediction, (0, pad_size)).to(
                    prediction.device
                )
        return prediction

    def _track_free_energy_recurrent(
        self,
        error: Tensor,
        step: int,
        on_step: Callable[[int, float], None] | None,
    ) -> None:
        """Track free energy for recurrent settling."""
        if self._free_energy_history is not None or on_step is not None:
            fe = error.pow(2).sum().item()
            if self._free_energy_history is not None:
                self._free_energy_history.append(fe)
            if on_step is not None:
                on_step(step, fe)

    def _settle_layered(
        self,
        state: SettableState,
        x: Tensor,
        geometry: Geometry,
        layered: LayeredParams,
        substrate: Substrate,
        target: Tensor | None,
        on_step: Callable[[int, float], None] | None = None,
        step_size: float | None = None,
    ) -> SettableState:
        """Layer-wise predictive coding settle over the geometry's Linear transitions.

        Each layer minimizes its prediction error against the layer below.
        The input layer is clamped to x; each subsequent layer predicts the
        previous layer's activity. Returns activations for all layers.
        """
        op = substrate.get_forward_operator()
        effective_step_size = (
            step_size if step_size is not None else self.config.step_size
        )

        # Initialize layer states from a feedforward pass
        # This gives us the correct shapes for each layer
        init_acts = (
            geometry.forward_with_intermediates(x, substrate)
            if hasattr(geometry, "forward_with_intermediates")
            else None
        )
        if init_acts is not None and len(init_acts) == len(layered.weights) + 1:
            # Use feedforward activations as initial states
            acts: list[Tensor] = list(
                init_acts
            )  # [input, hidden1, hidden2, ..., output]
        else:
            # Fallback: initialize with zeros of correct shape
            h = substrate.initial_state(x)
            h = h.flatten(1) if h.dim() > 2 else h
            acts = [h]
            for weight, _bias in zip(layered.weights, layered.biases, strict=True):
                out_shape = (h.shape[0], weight.shape[0])
                h = torch.zeros(out_shape, device=h.device, dtype=h.dtype)
                acts.append(h)

        # NaN/Inf guard on initial activations (prevents step 0 failures)
        for a in acts:
            if not torch.isfinite(a).all():
                raise RuntimeError(
                    "NaN/Inf detected in initial activations "
                    "(predictive_settling layered settle)"
                )

        # Track free energy per iteration across all layers
        layer_free_energy: list[float] | None = (
            [] if self.config.track_free_energy_per_iter else None
        )

        # Determine substrate-specific compiled path
        substrate_type = type(substrate).__name__
        use_compiled = (
            self.config.compiled
            and layered.recurrent_weight is None
            and not self.config.track_free_energy_per_iter
            and on_step is None
        )

        if use_compiled:
            from computronium.ontology._settle_kernel import (
                _compiled_layered_settle_analog,
                _compiled_layered_settle_digital,
                _compiled_layered_settle_memristive,
                _compiled_layered_settle_quantum,
                _compiled_layered_settle_simple_noise,
                _compiled_layered_settle_ternary,
            )

            if substrate_type == "DigitalSubstrate":
                acts = _compiled_layered_settle_digital(
                    acts, layered.weights, effective_step_size, self.config.max_steps
                )
            elif substrate_type == "AnalogSubstrate":
                noise_level = substrate.config.noise_level
                weight_bounds = substrate.config.weight_bounds
                acts = _compiled_layered_settle_analog(
                    acts,
                    layered.weights,
                    effective_step_size,
                    self.config.max_steps,
                    noise_level,
                    weight_bounds,
                )
            elif substrate_type in {
                "NeuromorphicSubstrate",
                "OpticalSubstrate",
                "SparseSubstrate",
            }:
                noise_level = substrate.config.noise_level
                acts = _compiled_layered_settle_simple_noise(
                    acts,
                    layered.weights,
                    effective_step_size,
                    self.config.max_steps,
                    noise_level,
                )
            elif substrate_type == "MemristiveSubstrate":
                noise_level = substrate.config.noise_level
                weight_bounds = substrate.config.weight_bounds
                acts = _compiled_layered_settle_memristive(
                    acts,
                    layered.weights,
                    effective_step_size,
                    self.config.max_steps,
                    noise_level,
                    weight_bounds,
                )
            elif substrate_type == "TernarySubstrate":
                acts = _compiled_layered_settle_ternary(
                    acts,
                    layered.weights,
                    effective_step_size,
                    self.config.max_steps,
                )
            elif substrate_type == "ComplexSubstrate":
                # ComplexSubstrate uses emulated complex format [real, imag] which
                # requires custom complex_linear operation; fall back to eager
                # (Note: ComplexSubstrate has pre-existing incompatibility with
                # standard real-valued geometries; eager path will also fail)
                acts = self._eager_layered_steps(
                    acts, layered, op, layer_free_energy, on_step, effective_step_size
                )
            elif substrate_type == "QuantumSubstrate":
                noise_level = getattr(substrate.config, "noise_level", 0.0)
                acts = _compiled_layered_settle_quantum(
                    acts,
                    layered.weights,
                    effective_step_size,
                    self.config.max_steps,
                    noise_level,
                )
            else:
                # Fallback to eager for unknown substrates
                acts = self._eager_layered_steps(
                    acts, layered, op, layer_free_energy, on_step, effective_step_size
                )
            acts = list(acts)
            # Compiled path runs all steps (no early stopping yet)
            self._settle_steps_used = self.config.max_steps
        else:
            acts = self._eager_layered_steps(
                acts, layered, op, layer_free_energy, on_step, effective_step_size
            )

        if target is not None:
            # Nudge the output layer toward the target
            acts[-1] = acts[-1] + self.config.beta * (
                _one_hot(target, acts[-1]) - acts[-1]
            )

        if self.config.track_free_energy_per_iter and layer_free_energy is not None:
            self._free_energy_history = layer_free_energy

        return _create_output_state(
            state,
            x=x,
            output=acts[-1],
            free_state=acts if target is None else None,
            nudged_state=acts if target is not None else None,
            activations=acts,
        )

    def _eager_layered_steps(
        self,
        acts: list[Tensor],
        layered: LayeredParams,
        op: object,
        layer_free_energy: list[float] | None,
        on_step: Callable[[int, float], None] | None = None,
        step_size: float | None = None,
    ) -> list[Tensor]:
        """Eager settle loop: top-down prediction, bottom-up error correction.

        All layers settle simultaneously for ``max_steps`` iterations; the
        substrate operator and recurrent weights keep this path general
        (any substrate, per-iteration energy tracking).
        """
        iterate = SettleIterate(acts)
        effective_step_size = (
            step_size if step_size is not None else self.config.step_size
        )
        guard = FiniteGuard()

        def _step(step: int) -> None:
            acts_ = iterate.value
            new_acts, errors = prediction_relaxation(
                acts_,
                layered.weights,
                layered.recurrent_weight,
                op,  # type: ignore[arg-type]
                effective_step_size,
            )
            step_energy = 0.0
            if self.config.track_free_energy_per_iter and layer_free_energy is not None:
                for error in errors:
                    step_energy += error.pow(2).sum().item()
                layer_free_energy.append(step_energy)

            if on_step is not None:
                on_step(step, step_energy)
            guard.observe(
                "activations (predictive_settling layered settle)", new_acts, step
            )
            iterate.value = new_acts

        self._settle_steps_used = run_settle_loop(
            _step, max_steps=self.config.max_steps, guard=guard
        )
        return iterate.value

    def _settle_tile(
        self,
        state: SettableState,
        x: Tensor,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None,
        on_step: Callable[[int, float], None] | None = None,
        step_size: float | None = None,
    ) -> SettableState:
        """Block-view relaxation over the tile mesh via the settle kernel."""
        effective_step_size = (
            step_size if step_size is not None else self.config.step_size
        )
        kernel = SubstrateSettleKernel(
            substrate=substrate,
            params=self._tile_layered_params(geometry),
            step_size=effective_step_size,
            momentum=self.config.momentum,
        )
        beta = self.config.beta if target is not None else 0.0
        all_acts = self._tile_block_acts(geometry, x, substrate)
        iterate = SettleIterate(all_acts)
        previous = SettleIterate(all_acts)
        guard = FiniteGuard()

        def _step(step: int) -> None:
            previous.value = iterate.value
            iterate.value, _ = kernel.step(iterate.value, beta, target, None)

        def _observe(step: int) -> bool:
            new_acts = iterate.value
            guard.observe(
                "activations (predictive_settling tile settle)", new_acts, step
            )
            if self._free_energy_history is not None or on_step is not None:
                # Free energy in predictive coding = squared prediction errors
                fe = 0.0
                for i, (w, b) in enumerate(
                    zip(kernel.params.weights, kernel.params.biases, strict=True)
                ):
                    pred = new_acts[i] @ w.T
                    if b is not None:
                        pred = pred + b
                    fe += (new_acts[i + 1] - pred).pow(2).sum().item()
                if self._free_energy_history is not None:
                    self._free_energy_history.append(fe)
                if on_step is not None:
                    on_step(step, fe)
            if step >= self.config.convergence_start:
                delta = torch.dist(
                    new_acts[-1], previous.value[-1], p=float("inf")
                ).item()
                if delta < self.config.convergence_threshold:
                    self._mark_converged(step)
                    return True
            return False

        self._settle_steps_used = run_settle_loop(
            _step, max_steps=self.config.max_steps, after_step=_observe
        )
        all_acts = iterate.value

        return _create_output_state(
            state,
            x=x,
            output=all_acts[-1],
            free_state=all_acts if target is None else None,
            nudged_state=all_acts if target is not None else None,
            activations=all_acts,
        )

    def _tile_layered_params(self, geometry: Geometry):
        layered = extract_layered_params(geometry)
        if layered is None:
            raise TypeError("Tile settling requires the mesh's block view")
        return layered

    def _tile_block_acts(
        self, geometry: Geometry, x: Tensor, substrate: Substrate
    ) -> list[Tensor]:
        builder = getattr(geometry, "settle_blocks", None)
        if not callable(builder):
            raise TypeError("Tile settling requires settle_blocks")
        return list(cast("list[Tensor]", builder(x, substrate)))

    def get_free_energy_history(self) -> list[float] | None:
        """Return the free energy history tracked during settling.

        Returns None if tracking was not enabled (track_free_energy_per_iter=False).
        """
        return self._free_energy_history

    def compute_energy(self, state: SettableState, geometry: Geometry) -> Tensor:
        return _energy_tensor(_state_energy_vector(state)).pow(2).sum()


@dynamics_backend("error_predictive_coding")
class ErrorPredictiveCodingDynamics(_SettleTelemetry):
    """Error-parameterized predictive coding (ePC) — Goemaere et al., "ePC: Fast
    and Deep Predictive Coding in Digital Simulation", arXiv:2505.20137 (ICML 2026).

    sPC's state dynamics attenuate the output-loss signal exponentially with depth
    (each layer traversal compounds a λ<1 attenuation), stalling deep networks.
    ePC reparameterizes the dynamics in terms of prediction errors εᵢ: the state
    at layer i is sᵢ = ŝᵢ + εᵢ with ŝᵢ = f_θᵢ(sᵢ₋₁), so the predicted output is a
    function of every error directly. Reverse-mode AD carries the output-loss
    gradient to all errors simultaneously — unattenuated — reaching the same PC
    equilibrium as sPC in a handful of steps instead of hundreds. Weight updates
    remain the same PC rule (Eq. 3): Δθᵢ ∝ (∂ŝᵢ/∂θᵢ)ᵀ εᵢ.

    Not biologically local (a digital-simulation device): trading locality for
    propagation reach is exactly the ePC trade-off — see the paper's §4.2.
    """

    def __init__(self, config: StateDynamicsConfig | None = None):
        self.config = config or StateDynamicsConfig.error_predictive_coding()
        self._last_errors: list[Tensor] | None = None

    def _build_forward_with_errors(
        self,
        x: Tensor,
        transitions: tuple[
            tuple[Tensor, Tensor | None, tuple[torch.nn.Module, ...]], ...
        ],
        substrate: Substrate,
        eps: list[Tensor],
        residual: bool = False,
    ) -> tuple[list[Tensor], Tensor]:
        """Feedforward pass with error perturbations: sᵢ = ŝᵢ + εᵢ.

        With ``residual`` (``GeometryConfig.residual``), a transition whose
        output width matches its input width adds its input activity back —
        ``a_ℓ = a_{ℓ−1} + φ(W_ℓ a_{ℓ−1} + b_ℓ)``, mirroring
        ``FeedforwardGeometry._apply_stack``; the skip is part of the
        prediction ŝᵢ, so εᵢ rides on top of it.

        Returns (states, ŷ) where states = [x, s₀, ..., s_{L-2}, ŷ]; hidden
        states carry their error, the output carries none (Algorithm 2).
        """
        op = substrate.get_forward_operator()
        h = x.flatten(1) if x.dim() > 2 else x
        states = [h]
        last = len(transitions) - 1
        for i, (weight, bias, activations) in enumerate(transitions):
            h_in = h
            h = op(h, weight)
            if bias is not None:
                h = h + bias
            for activation in activations:
                h = activation(h)
            if residual and h.shape == h_in.shape:
                h = h + h_in
            if i < last:
                if i < len(eps):
                    h = h + eps[i]
                states.append(h)
        states.append(h)
        return states, h

    def settle(  # ruff: ignore[complex-structure]
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
        on_step: Callable[[int, float], None] | None = None,
        *args,
        **kwargs,
    ) -> SettableState:
        x = state.x
        if x is None:
            raise ValueError("State must contain input 'x'")

        layered = extract_layered_params(geometry)
        if layered is None or not layered.transitions:
            raise TypeError("ePC settling requires a layer-structured geometry")
        transitions = layered.transitions

        xf = x.flatten(1) if x.dim() > 2 else x
        if not torch.isfinite(xf).all():
            raise RuntimeError(
                "NaN/Inf detected in initial activations "
                "(error_predictive_coding settle)"
            )
        with torch.no_grad():
            probe_states, _ = self._build_forward_with_errors(
                xf, transitions, substrate, [], residual=layered.residual
            )
        eps = [
            torch.zeros(s.shape, device=s.device, dtype=s.dtype).requires_grad_(True)
            for s in probe_states[1:-1]
        ]

        self._note_settle_start()
        eps_box = SettleIterate(eps)
        delta_box = SettleIterate(0.0)

        def _step(step: int) -> None:
            eps_ = eps_box.value
            with torch.enable_grad():
                _states, y_hat = self._build_forward_with_errors(
                    xf, transitions, substrate, eps_, residual=layered.residual
                )
                # PC energy (Algorithm 2): ½ Σ ‖εᵢ‖² + β·ℒ(ŷ, y)
                energy = torch.zeros((), device=xf.device, dtype=xf.dtype)
                for e in eps_:
                    energy = energy + 0.5 * e.pow(2).sum()
                if target is not None:
                    energy = (
                        energy
                        + self.config.beta
                        * torch.nn.functional.cross_entropy(y_hat, target)
                    )
                # ∇εⱼE = εⱼ + (∂ŷ/∂εⱼ)ᵀ ∇ŷℒ — one reverse-mode sweep, unattenuated
                grads = torch.autograd.grad(energy, eps_, allow_unused=True)

            new_eps = [
                e
                - self.config.step_size * (g if g is not None else torch.zeros_like(e))
                for e, g in zip(eps_, grads, strict=True)
            ]
            with torch.no_grad():
                delta_box.value = max(
                    (new - old).abs().max().item()
                    for new, old in zip(new_eps, eps_, strict=True)
                )
            eps_box.value = [e.detach().requires_grad_(True) for e in new_eps]

        def _observe(step: int) -> bool:
            if on_step is not None:
                on_step(step, delta_box.value)
            # NaN/Inf guard
            eps_ = eps_box.value
            for e in eps_:
                if not torch.isfinite(e).all():
                    raise RuntimeError(
                        f"NaN/Inf detected in error variables at step {step} "
                        f"(error_predictive_coding settle)"
                    )
            if (
                step >= self.config.convergence_start
                and delta_box.value < self.config.convergence_threshold
            ):
                self._mark_converged(step)
                return True
            return False

        self._settle_steps_used = run_settle_loop(
            _step, max_steps=self.config.max_steps, after_step=_observe
        )
        eps = eps_box.value
        states, _ = self._build_forward_with_errors(
            xf, transitions, substrate, eps, residual=layered.residual
        )
        states = _apply_gain_control(states, self.config.gain_control)
        self._last_errors = eps

        if target is None:
            set_state_field(state, "free_state", states)
        else:
            set_state_field(state, "nudged_state", states)
        set_state_field(state, "activations", states)
        return state

    def compute_energy(self, state: SettableState, geometry: Geometry) -> Tensor:
        """PC energy of the last settle: ½ Σ ‖εᵢ‖²."""
        if self._last_errors is None:
            return torch.tensor(0.0)
        energy = torch.zeros((), device=self._last_errors[0].device)
        for e in self._last_errors:
            energy = energy + 0.5 * e.pow(2).sum()
        return energy


@dynamics_backend("pc_alm")
class PCALMDynamics(_SettleTelemetry):
    """Augmented Lagrangian Predictive Coding (PC-ALM; Seely & Gould 2026,
    arXiv:2605.31022).

    Layer-local primal–dual dynamics replacing global backprop. Each layer
    maintains:
    - Primal states `h_l` (activations)
    - Dual states `λ_l` (Lagrange multipliers / PI controller state)

    The augmented Lagrangian for layer `l`:
        L_ρ = Σₗ [ ½‖hₗ − f_θₗ(hₗ₋₁)‖² ]
              + Σₗ ⟨λₗ, hₗ − f_θₗ(hₗ₋₁)⟩
              + (ρ/2) Σₗ ‖hₗ − f_θₗ(hₗ₋₁)‖²

    Dynamics (discretized continuous time):
        cₗ = hₗ − f_θₗ(hₗ₋₁)                  # constraint violation
        λₗ ← λₗ + step_size · cₗ                # dual update (PI controller)
        hₗ ← hₗ − step_size · [cₗ + λₗ + ρ·cₗ
              − Jₗ₊₁ᵀ·(cₗ₊₁ + λₗ₊₁ + ρ·cₗ₊₁)]  # primal update

    Weight update (local Hebbian, computed by PCALMCredit):
        ΔWₗ ∝ −λₗ hₗ₋₁ᵀ

    The `prospective_leak` parameter interpolates between pure PC-ALM
    (α=0, integral-only PI controller) and prospective configuration
    (α→1, proportional component). With α>0:
        λₗ ← λₗ + step_size · (cₗ + α·λₗ)
    """

    def __init__(self, config: StateDynamicsConfig | None = None):
        self.config = config or StateDynamicsConfig.pc_alm()
        self._dual_vars: list[Tensor] | None = None
        self._free_energy_history: list[float] | None = None
        self._rho_override: float | None = None
        self._train_step: int = 0

    def set_rho_override(self, rho: float | None) -> None:
        """Override rho for the next settle (e.g., for scheduling)."""
        self._rho_override = rho

    def increment_train_step(self) -> None:
        """Increment the training step counter (for rho scheduling)."""
        self._train_step += 1

    def _get_current_rho(self) -> float:
        """Get the current rho value, considering override and schedule."""
        if self._rho_override is not None:
            rho = self._rho_override
            self._rho_override = None  # Clear after use
            return rho

        # Apply schedule if configured
        if self.config.rho_schedule == "constant":
            return self.config.rho
        elif self.config.rho_schedule == "linear":
            # Linear increase from rho to rho_final over training
            # Assume max_train_steps ~ 10000; scale appropriately
            max_steps = getattr(self, "_max_train_steps", 10000)
            progress = min(self._train_step / max_steps, 1.0)
            return self.config.rho + progress * (
                self.config.rho_final - self.config.rho
            )
        elif self.config.rho_schedule == "cosine":
            # Cosine annealing from rho to rho_final
            max_steps = getattr(self, "_max_train_steps", 10000)
            progress = min(self._train_step / max_steps, 1.0)
            return self.config.rho_final + (
                self.config.rho - self.config.rho_final
            ) * 0.5 * (1 + math.cos(math.pi * progress))
        return self.config.rho

    def set_max_train_steps(self, max_steps: int) -> None:
        """Set the maximum training steps for scheduling."""
        self._max_train_steps = max_steps

    def settle(
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
        on_step: Callable[[int, float], None] | None = None,
        *args,
        **kwargs,
    ) -> SettableState:
        """PC-ALM primal-dual settling."""
        x = state.x
        if x is None:
            raise ValueError("State must contain input 'x'")

        # Common setup
        setup = self._setup_pcalm_settle(state, geometry, substrate, target, on_step)
        if setup is None:
            return state
        acts, dual_vars, layered, op, current_rho, use_compiled = setup

        # Execute settling path
        if use_compiled:
            acts, dual_vars = self._settle_pcalm_compiled(
                acts, dual_vars, layered, target, current_rho
            )
        else:
            acts = self._eager_relaxation(
                acts, dual_vars, layered, op, target, current_rho, on_step
            )

        # Finalize
        return self._finalize_pcalm_settle(state, acts, dual_vars, target)

    def _setup_pcalm_settle(
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None,
        on_step: Callable[[int, float], None] | None,
    ) -> (
        tuple[
            list[Tensor],
            list[Tensor],
            LayeredParams,
            ForwardOp,
            float,
            bool,
        ]
        | None
    ):
        """Common setup for PC-ALM settling paths."""
        x = state.x
        if x is None:
            return None

        # Initialize free energy history
        if self.config.track_free_energy_per_iter:
            self._free_energy_history = []
        else:
            self._free_energy_history = None

        # Extract layered parameters
        layered = extract_layered_params(geometry)
        if layered is None or not layered.weights:
            raise TypeError("PC-ALM dynamics requires a layer-structured geometry")

        op = substrate.get_forward_operator()

        # Initialize layer states from a feedforward pass
        acts = _init_settle_acts(geometry, x, substrate, layered, "PC-ALM")

        # Initialize dual variables
        num_layers = len(acts) - 1
        batch_size = acts[0].shape[0]
        if (
            self.config.warm_start_duals
            and self._dual_vars is not None
            and len(self._dual_vars) == num_layers
            and self._dual_vars[0].shape[0] == batch_size
        ):
            dual_vars = self._dual_vars
        else:
            dual_vars = [torch.zeros_like(acts[i + 1]) for i in range(num_layers)]

        # Get current rho
        current_rho = self._get_current_rho()

        # Track initial augmented Lagrangian
        if self._free_energy_history is not None:
            self._free_energy_history.append(
                self._compute_augmented_lagrangian(
                    acts, dual_vars, layered, op, current_rho
                ).item()
            )

        # Determine if compiled path can be used
        use_compiled = (
            self.config.compiled
            and layered.recurrent_weight is None
            and not layered.residual
            and not self.config.track_free_energy_per_iter
            and not self.config.gradient_checkpointing
            and on_step is None
            and type(substrate).__name__ == "DigitalSubstrate"
            and len(acts) == len(layered.weights) + 1
        )

        return acts, dual_vars, layered, op, current_rho, use_compiled

    def _settle_pcalm_compiled(
        self,
        acts: list[Tensor],
        dual_vars: list[Tensor],
        layered: LayeredParams,
        target: Tensor | None,
        current_rho: float,
    ) -> tuple[list[Tensor], list[Tensor]]:
        """Compiled PC-ALM settling path."""
        from computronium.acceleration.pcalm_kernels import _compiled_pcalm_settle
        from computronium.ontology.dynamics._settle_driver import FiniteGuard

        beta = self.config.beta if target is not None else 0.0
        acts, dual_vars = _compiled_pcalm_settle(
            list(acts),
            list(dual_vars),
            layered.weights,
            layered.biases,
            layered.activations,
            self.config.step_size,
            current_rho,
            self.config.prospective_leak,
            beta,
            target,
            self.config.max_steps,
        )
        # Check for NaN/Inf in compiled path (guard is lazy, so check here)
        guard = FiniteGuard()
        guard.observe("activations (pc_alm compiled)", acts, self.config.max_steps - 1)
        guard.observe(
            "dual variables (pc_alm compiled)", dual_vars, self.config.max_steps - 1
        )
        guard.raise_if_diverged()
        self._settle_steps_used = self.config.max_steps
        return acts, dual_vars

    def _finalize_pcalm_settle(
        self,
        state: SettableState,
        acts: list[Tensor],
        dual_vars: list[Tensor],
        target: Tensor | None,
    ) -> SettableState:
        """Finalize PC-ALM settling and write dual variables to state."""
        self._dual_vars = dual_vars
        dual_vars_for_state = [lam.detach() for lam in dual_vars]

        if target is None:
            set_state_field(state, "free_state", acts)
            if _is_composite_state(state):
                state.set_activity("dual_vars_free", dual_vars_for_state)
        else:
            set_state_field(state, "nudged_state", acts)
            if hasattr(state, "dual_vars"):
                setattr(state, "dual_vars", dual_vars_for_state)
            if _is_composite_state(state):
                state.set_activity("dual_vars", dual_vars_for_state)
                state.set_activity("dual_vars_nudged", dual_vars_for_state)
        set_state_field(state, "activations", acts)
        return state

    def _eager_relaxation(
        self,
        acts: list[Tensor],
        dual_vars: list[Tensor],
        layered: LayeredParams,
        op: ForwardOp,
        target: Tensor | None,
        rho: float | None = None,
        on_step: Callable[[int, float], None] | None = None,
    ) -> list[Tensor]:
        """Eager primal-dual loop: per-iteration energy tracking + early exit."""
        # Each phase (free, then nudged) is its own settle: reset the horizon
        # and the convergence latch, or the nudged phase inherits the free
        # phase's stop flag and exits after a single step.
        self._note_settle_start()
        num_layers = len(layered.weights)
        current_rho = rho if rho is not None else self.config.rho
        alpha = self.config.prospective_leak
        step_size = self.config.step_size

        # Determine checkpointing strategy
        use_checkpointing = self.config.gradient_checkpointing
        checkpoint_every = (
            max(1, self.config.max_steps // 4) if use_checkpointing else 0
        )

        def _relaxation_step(
            acts_step: list[Tensor], dual_vars_step: list[Tensor], step_idx: int
        ) -> tuple[list[Tensor], list[Tensor], list[Tensor]]:
            """Single relaxation step: compute constraints, update duals, update primals."""
            constraints = self._compute_constraints(acts_step, layered, op, num_layers)
            if (
                self.config.dual_clip == 0
                and self.config.primal_clip == 0
                and not use_checkpointing
            ):
                return self._fused_relaxation_step(
                    acts_step,
                    dual_vars_step,
                    constraints,
                    layered,
                    op,
                    current_rho,
                    step_size,
                    alpha,
                    num_layers,
                    target,
                )
            dual_vars_step = self._dual_update(
                dual_vars_step, constraints, step_size, alpha, num_layers
            )
            new_acts = self._primal_update(
                acts_step,
                constraints,
                dual_vars_step,
                layered,
                op,
                current_rho,
                step_size,
                num_layers,
            )
            new_acts = self._apply_nudge(new_acts, target)
            return new_acts, dual_vars_step, constraints

        # Run relaxation loop (checkpointed or eager)
        acts = self._run_relaxation_loop(
            acts,
            dual_vars,
            _relaxation_step,
            use_checkpointing,
            checkpoint_every,
            layered,
            op,
            current_rho,
            on_step,
        )
        return acts

    def _compute_constraints(
        self,
        acts: list[Tensor],
        layered: LayeredParams,
        op: ForwardOp,
        num_layers: int,
    ) -> list[Tensor]:
        """Compute constraint violations c_l = h_l - f_θ_l(h_{l-1})."""
        constraints = []
        for i in range(num_layers):
            pre = acts[i]
            weight = layered.weights[i]
            bias = layered.biases[i]
            activation = (
                layered.activations[i]
                if i < len(layered.activations)
                else nn.Identity()
            )

            predicted = op(pre, weight)
            if bias is not None:
                predicted = predicted + bias
            predicted = activation(predicted)

            if layered.residual and i > 0 and acts[i].shape == predicted.shape:
                predicted = predicted + acts[i]

            constraints.append(acts[i + 1] - predicted)
        return constraints

    def _dual_update(
        self,
        dual_vars: list[Tensor],
        constraints: list[Tensor],
        step_size: float,
        alpha: float,
        num_layers: int,
    ) -> list[Tensor]:
        """Dual update: λ_l ← λ_l + step_size * (c_l + alpha * λ_l)."""
        if len(dual_vars) != num_layers:
            raise RuntimeError(
                f"PCALM dual shape mismatch: dual_vars has {len(dual_vars)} "
                f"layers but num_layers={num_layers}. "
                f"constraints has {len(constraints)} layers."
            )
        if len(constraints) != num_layers:
            raise RuntimeError(
                f"PCALM constraint shape mismatch: constraints has {len(constraints)} "
                f"layers but num_layers={num_layers}. "
                f"dual_vars has {len(dual_vars)} layers."
            )
        dual_clip = self.config.dual_clip
        for i in range(num_layers):
            if dual_vars[i].shape != constraints[i].shape:
                raise RuntimeError(
                    f"PCALM layer {i} shape mismatch: "
                    f"dual_vars[{i}].shape={dual_vars[i].shape} "
                    f"vs constraints[{i}].shape={constraints[i].shape}"
                )
            dual_increment = step_size * (constraints[i] + alpha * dual_vars[i])
            if dual_clip > 0:
                dual_norm = dual_increment.norm()
                if dual_norm > dual_clip:
                    dual_increment = dual_increment * (dual_clip / dual_norm)
            dual_vars[i] = dual_vars[i] + dual_increment
        return dual_vars

    def _primal_update(
        self,
        acts: list[Tensor],
        constraints: list[Tensor],
        dual_vars: list[Tensor],
        layered: LayeredParams,
        op: ForwardOp,
        current_rho: float,
        step_size: float,
        num_layers: int,
    ) -> list[Tensor]:
        """Primal update with top-down coupling."""
        if len(constraints) != num_layers or len(dual_vars) != num_layers:
            raise RuntimeError(
                f"PCALM primal shape mismatch: constraints={len(constraints)}, "
                f"dual_vars={len(dual_vars)}, num_layers={num_layers}"
            )
        new_acts = [acts[0]]  # input layer clamped
        primal_clip = self.config.primal_clip
        for i in range(num_layers):
            if dual_vars[i].shape != constraints[i].shape:
                raise RuntimeError(
                    f"PCALM primal layer {i} shape mismatch: "
                    f"dual_vars[{i}].shape={dual_vars[i].shape} "
                    f"vs constraints[{i}].shape={constraints[i].shape}"
                )
            primal_grad = constraints[i] + dual_vars[i] + current_rho * constraints[i]

            top_down = self._top_down(
                i, acts, constraints, dual_vars, layered, op, current_rho, num_layers
            )

            total_grad = primal_grad - top_down
            if primal_clip > 0:
                grad_norm = total_grad.norm()
                if grad_norm > primal_clip:
                    total_grad = total_grad * (primal_clip / grad_norm)
            new_acts.append(acts[i + 1] - step_size * total_grad)
        return new_acts

    def _top_down(
        self,
        i: int,
        acts: list[Tensor],
        constraints: list[Tensor],
        dual_vars: list[Tensor],
        layered: LayeredParams,
        op: ForwardOp,
        current_rho: float,
        num_layers: int,
    ) -> Tensor:
        """Top-down coupling into layer ``i`` from layer ``i + 1``."""
        if i >= num_layers - 1:
            return torch.zeros_like(acts[i + 1])
        if constraints[i + 1].shape != dual_vars[i + 1].shape:
            raise RuntimeError(
                f"PCALM top-down layer {i + 1} shape mismatch: "
                f"constraints[{i + 1}].shape={constraints[i + 1].shape} "
                f"vs dual_vars[{i + 1}].shape={dual_vars[i + 1].shape}"
            )
        v = constraints[i + 1] + dual_vars[i + 1] + current_rho * constraints[i + 1]
        pre = acts[i + 1]
        weight = layered.weights[i + 1]
        bias = layered.biases[i + 1]
        z = op(pre, weight)
        if bias is not None:
            z = z + bias
        act_derivative = (z > 0).to(v.dtype)  # ReLU derivative
        return op(v * act_derivative, weight.T)

    def _fused_relaxation_step(  # ruff: ignore[too-many-positional-arguments]  (mirrors _primal_update's context)
        self,
        acts: list[Tensor],
        dual_vars: list[Tensor],
        constraints: list[Tensor],
        layered: LayeredParams,
        op: ForwardOp,
        current_rho: float,
        step_size: float,
        alpha: float,
        num_layers: int,
        target: Tensor | None,
    ) -> tuple[list[Tensor], list[Tensor], list[Tensor]]:
        """One relaxation step via the fused dual+primal triton kernel.

        Only entered when both update clips are disabled and checkpointing
        is off (the kernel has no clip or autograd path). The updated duals
        the top-down term reads are formed with the same elementwise
        formula; the kernel then recomputes them as the authoritative
        dual state.
        """
        from computronium.acceleration.pcalm_kernels import fused_dual_primal_update

        lam_new = [
            dual_vars[i] + step_size * (constraints[i] + alpha * dual_vars[i])
            for i in range(num_layers)
        ]
        new_acts: list[Tensor] = [acts[0]]
        for i in range(num_layers):
            if dual_vars[i].shape != constraints[i].shape:
                raise RuntimeError(
                    f"PCALM layer {i} shape mismatch: "
                    f"dual_vars[{i}].shape={dual_vars[i].shape} "
                    f"vs constraints[{i}].shape={constraints[i].shape}"
                )
            top_down = self._top_down(
                i, acts, constraints, lam_new, layered, op, current_rho, num_layers
            )
            lam_i, h_i = fused_dual_primal_update(
                acts[i + 1],
                constraints[i],
                dual_vars[i],
                top_down,
                step_size,
                current_rho,
                alpha,
            )
            # In-place like _dual_update: settle() finalizes (persists for
            # warm-start) the list it handed in, not the returned one.
            dual_vars[i] = lam_i
            new_acts.append(h_i)
        new_acts = self._apply_nudge(new_acts, target)
        return new_acts, dual_vars, constraints

    def _apply_nudge(self, acts: list[Tensor], target: Tensor | None) -> list[Tensor]:
        """Apply target nudge to output layer in nudged phase."""
        if target is not None:
            beta = self.config.beta
            target_one_hot = _one_hot(target, acts[-1])
            acts[-1] = acts[-1] + beta * (target_one_hot - acts[-1])
        return acts

    def _run_relaxation_loop(
        self,
        acts: list[Tensor],
        dual_vars: list[Tensor],
        step_fn: Callable[
            [list[Tensor], list[Tensor], int],
            tuple[list[Tensor], list[Tensor], list[Tensor]],
        ],
        use_checkpointing: bool,
        checkpoint_every: int,
        layered: LayeredParams,
        op: ForwardOp,
        current_rho: float,
        on_step: Callable[[int, float], None] | None = None,
    ) -> list[Tensor]:
        """Run the relaxation loop with optional checkpointing."""
        iterate = SettleIterate((acts, dual_vars, []))

        def _step_fn(step: int) -> tuple[list[Tensor], list[Tensor], list[Tensor]]:
            return step_fn(iterate.value[0], iterate.value[1], step)

        advance: Callable[[int], tuple[list[Tensor], list[Tensor], list[Tensor]]] = (
            checkpointed_every(_step_fn, checkpoint_every)
            if use_checkpointing
            else _step_fn
        )

        guard = FiniteGuard()

        def _step(step: int) -> None:
            iterate.value = advance(step)

        def _observe(step: int) -> bool:
            acts_, dual_vars_, constraints = iterate.value
            guard.observe("activations (pc_alm settle)", acts_, step)
            guard.observe("dual variables (pc_alm settle)", dual_vars_, step)
            self._track_augmented_lagrangian_and_check_convergence(
                acts_, dual_vars_, constraints, layered, op, current_rho, step, on_step
            )
            return self._converged

        self._settle_steps_used = run_settle_loop(
            _step,
            max_steps=self.config.max_steps,
            after_step=_observe,
            guard=guard,
        )
        return iterate.value[0]

    def _track_augmented_lagrangian_and_check_convergence(
        self,
        acts: list[Tensor],
        dual_vars: list[Tensor],
        constraints: list[Tensor],
        layered: LayeredParams,
        op: ForwardOp,
        current_rho: float,
        step: int,
        on_step: Callable[[int, float], None] | None,
    ) -> None:
        """Track augmented Lagrangian and check convergence."""
        if self._free_energy_history is not None or on_step is not None:
            lagrangian = self._compute_augmented_lagrangian(
                acts, dual_vars, layered, op, current_rho
            ).item()
            if self._free_energy_history is not None:
                self._free_energy_history.append(lagrangian)
            if on_step is not None:
                on_step(step, lagrangian)

        if step >= self.config.convergence_start:
            constraint_norm = max(c.abs().max().item() for c in constraints)
            if constraint_norm < self.config.convergence_threshold:
                self._mark_converged(step)

    def _compute_augmented_lagrangian(
        self,
        acts: list[Tensor],
        dual_vars: list[Tensor],
        layered: LayeredParams,
        op: ForwardOp,
        rho: float | None = None,
    ) -> Tensor:
        """Compute the augmented Lagrangian L_ρ at the current state."""
        num_layers = len(acts) - 1
        current_rho = rho if rho is not None else self.config.rho

        total = torch.zeros((), device=acts[0].device, dtype=acts[0].dtype)

        for i in range(num_layers):
            pre = acts[i]
            weight = layered.weights[i]
            bias = layered.biases[i]
            activation = (
                layered.activations[i]
                if i < len(layered.activations)
                else nn.Identity()
            )

            predicted = op(pre, weight)
            if bias is not None:
                predicted = predicted + bias
            predicted = activation(predicted)

            if layered.residual and i > 0 and acts[i].shape == predicted.shape:
                predicted = predicted + acts[i]

            c = acts[i + 1] - predicted

            # ½‖c‖² + ⟨λ, c⟩ + (ρ/2)‖c‖² = ½(1+ρ)‖c‖² + ⟨λ, c⟩
            constraint_norm_sq = (c**2).sum()
            dual_term = (dual_vars[i] * c).sum()

            total = total + 0.5 * (1 + current_rho) * constraint_norm_sq + dual_term

        return total / acts[0].shape[0]

    def compute_energy(self, state: SettableState, geometry: Geometry) -> Tensor:
        """Compute the augmented Lagrangian energy at the settled state."""
        acts = state.free_state if state.free_state is not None else state.activations
        if acts is None:
            return torch.tensor(0.0)
        if isinstance(acts, Tensor):
            acts = [acts]

        layered = extract_layered_params(geometry)
        if layered is None:
            return torch.tensor(0.0)

        # Get forward operator from substrate
        substrate = getattr(geometry, "substrate", None)
        if substrate is not None:
            op = substrate.get_forward_operator()
        else:
            from computronium.ontology.substrate import DigitalSubstrate

            op = DigitalSubstrate().get_forward_operator()

        # Need dual_vars from state activity or internal buffer
        dual_vars: list[Tensor] | None = None
        if _is_composite_state(state):
            activity = state.activity
            dual_vars_raw = activity.get("dual_vars") or activity.get(
                "dual_vars_nudged"
            )
            if isinstance(dual_vars_raw, list) and all(
                isinstance(t, Tensor) for t in dual_vars_raw
            ):
                dual_vars = dual_vars_raw

        if dual_vars is None and self._dual_vars is not None:
            dual_vars = self._dual_vars

        if dual_vars is None:
            # Fallback: zero duals
            dual_vars = [torch.zeros_like(acts[i + 1]) for i in range(len(acts) - 1)]

        # Get current rho (with scheduling)
        current_rho = self._get_current_rho()
        return self._compute_augmented_lagrangian(
            acts, dual_vars, layered, op, current_rho
        )

    def get_free_energy_history(self) -> list[float] | None:
        """Return the augmented Lagrangian history tracked during settling."""
        return self._free_energy_history


@dynamics_backend("spike_integration")
class SpikeIntegrationDynamics(_SettleTelemetry):
    """Spiking neuron integration (LIF, AdEx).

    Layer-structured geometries settle layer-wise: each Linear transition
    integrates a constant input current (through the substrate's forward
    operator) into LIF membranes for ``max_steps`` steps — spike at
    threshold, reset — and the settled membrane carries activity to the
    next layer. Dim-preserving geometries (recurrent attractors) keep the
    single-membrane loop routed through ``Geometry.route``.
    """

    def __init__(self, config: StateDynamicsConfig | None = None):
        self.config = config or StateDynamicsConfig.spike_integration()

    @property
    def _spike_threshold(self) -> float:
        return getattr(self.config, "threshold", 1.0)

    def settle(
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
        on_step: Callable[[int, float], None] | None = None,
        *args,
        **kwargs,
    ) -> SettableState:
        x = state.x
        if x is None:
            raise ValueError("State must contain input 'x'")

        self._note_settle_start()
        layered = extract_layered_params(geometry)
        if layered is not None and layered.recurrent_weight is None:
            # Tile meshes consume the target in the nudged phase via the
            # output clamp (R11.1.4); layered LIF stays target-free (imp-29).
            nudge_beta = (
                self.config.beta
                if target is not None and hasattr(geometry, "settle_blocks")
                else None
            )
            return self._settle_layered(
                state,
                x,
                layered,
                substrate,
                target,
                nudge_beta=nudge_beta,
                on_step=on_step,
            )

        h = substrate.initial_state(x)

        spike_counts: list[Tensor] = []
        spike_rasters: list[Tensor] = []
        threshold = self._spike_threshold

        iterate = SettleIterate(h)

        def _step(step: int) -> None:
            # LIF dynamics: tau * dh/dt = -h + I_syn
            I_syn = geometry.route(iterate.value)
            h_ = iterate.value + self.config.step_size * (-iterate.value + I_syn)
            # Count spikes: neurons where membrane potential crosses threshold
            spikes = (h_ > threshold).float()
            spike_counts.append(spikes.sum(dim=1))  # [batch]
            spike_rasters.append(spikes)  # [batch, neurons] per step
            # Reset spiking neurons
            iterate.value = torch.where(h_ > threshold, torch.zeros_like(h_), h_)

        self._settle_steps_used = run_settle_loop(
            _step, max_steps=self.config.max_steps
        )
        h = iterate.value

        new_state = _create_output_state(
            state,
            x=x,
            output=h,
            free_state=[h] if target is None else None,
            nudged_state=[h] if target is not None else None,
            activations=[h],
            spike_counts=spike_counts,
            spike_rasters=[spike_rasters],  # Single layer: wrap in list
        )

        return new_state

    def _settle_layered(
        self,
        state: SettableState,
        x: Tensor,
        layered: LayeredParams,
        substrate: Substrate,
        target: Tensor | None,
        *,
        nudge_beta: float | None = None,
        on_step: Callable[[int, float], None] | None = None,
    ) -> SettableState:
        """Layer-wise LIF settle over the geometry's Linear transitions.

        Drive is fixed within a layer (the previous layer's settled
        membrane), so the substrate operator runs once per layer;
        membranes integrate ``max_steps`` LIF steps against it and the
        post-reset membrane carries activity to the next layer. Bounded
        membranes and per-(layer, step) spike counts are the settle's own
        observables.
        """
        op = substrate.get_forward_operator()
        h = substrate.initial_state(x)
        h = h.flatten(1) if h.dim() > 2 else h

        layer_params = list(zip(layered.weights, layered.biases, strict=True))
        self._settle_layers = len(layer_params)
        # Compiled fast path (R11.2.25 recipe): whole LIF loop per layer as
        # one graph; fixed step budget, digital arithmetic inlined. Guard
        # keeps it on the eager path's common case (biases present, no
        # tile-mesh nudged-phase clamp).
        use_compiled = (
            self.config.compiled
            and nudge_beta is None
            and on_step is None
            and type(substrate).__name__ == "DigitalSubstrate"
            and all(b is not None for _, b in layer_params)
        )

        acts = [h]
        spike_counts: list[Tensor] = []
        spike_rasters: list[list[Tensor]] = []  # [layer][step] = [batch, neurons]
        threshold = self._spike_threshold

        step_index = 0
        for weight, bias in layer_params:
            if use_compiled:
                assert bias is not None  # guarded: compiled requires biases  # ruff: ignore[assert]
                I_syn = h @ weight.T + bias
                h, rasters = _compiled_lif_layer(
                    I_syn, self.config.step_size, threshold, self.config.max_steps
                )
                spike_counts.extend(r.sum(dim=1) for r in rasters.unbind(0))
                spike_rasters.append(list(rasters.unbind(0)))
            else:
                I_syn = op(h, weight)
                if bias is not None:
                    I_syn = I_syn + bias
                layer_rasters: list[Tensor] = []
                v_box = SettleIterate(torch.zeros_like(I_syn))

                def _lif_step(_step: int) -> None:
                    nonlocal step_index
                    v_ = v_box.value + self.config.step_size * (-v_box.value + I_syn)
                    spikes = v_ > threshold
                    spike_counts.append(spikes.float().sum(dim=1))
                    layer_rasters.append(spikes.float())  # [batch, neurons]
                    v_box.value = torch.where(spikes, torch.zeros_like(v_), v_)
                    if on_step is not None:
                        # Membrane potential stands in for energy: a LIF
                        # settle has no scalar free energy.
                        on_step(step_index, v_box.value.pow(2).sum().item())
                    step_index += 1

                run_settle_loop(
                    advance=_lif_step,
                    max_steps=self.config.max_steps,
                )
                self._settle_steps_used = step_index
                spike_rasters.append(layer_rasters)
                h = v_box.value
            acts.append(h)

        if nudge_beta is not None and target is not None:
            h += nudge_beta * (_one_hot(target, h) - h)
            acts[-1] = h

        return _create_output_state(
            state,
            x=x,
            output=h,
            free_state=acts if target is None else None,
            nudged_state=acts if target is not None else None,
            activations=acts,
            spike_counts=spike_counts,
            spike_rasters=spike_rasters,
        )

    def compute_energy(self, state: SettableState, geometry: Geometry) -> Tensor:
        return _energy_tensor(_state_energy_vector(state)).pow(2).sum()


@dynamics_backend("instantaneous")
class InstantaneousDynamics(_SettleTelemetry):
    """Single-pass feedforward (Backprop, Forward-Forward)."""

    def __init__(self, config: StateDynamicsConfig | None = None):
        self.config = config or StateDynamicsConfig.instantaneous()

    def settle(
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
        on_step: Callable[[int, float], None] | None = None,
        *args,
        **kwargs,
    ) -> SettableState:
        # Single forward pass - no settling. Tile meshes route through the
        # block layout and consume the target in the nudged phase via the
        # output clamp (R11.1.4). For standard geometries, nudge the output
        # layer toward the target when provided.
        self._settle_steps_used = 1
        acts: list[Tensor] = []
        if state.x is not None:
            block_builder = getattr(geometry, "settle_blocks", None)
            if callable(block_builder):
                acts = list(
                    cast(
                        "list[Tensor]",
                        block_builder(state.x, substrate, *args, **kwargs),
                    )
                )
                if target is not None:
                    acts = [
                        *acts[:-1],
                        nudged_output(acts[-1], target, self.config.beta),
                    ]
            else:
                acts = list(
                    cast(
                        "list[Tensor]",
                        geometry.forward_with_intermediates(
                            state.x, substrate, *args, **kwargs
                        ),
                    )
                )
                if target is not None and acts:
                    # Nudge the output activation toward the target
                    acts = [
                        *acts[:-1],
                        nudged_output(acts[-1], target, self.config.beta),
                    ]
        else:
            existing = state.activations
            if isinstance(existing, list):
                acts = existing
            elif isinstance(existing, Tensor):
                acts = [existing]
        if acts:
            acts = _apply_gain_control(acts, self.config.gain_control)
        if target is None:
            set_state_field(state, "free_state", acts)
        else:
            set_state_field(state, "nudged_state", acts)
        set_state_field(state, "activations", acts)
        return state

    def compute_energy(self, state: SettableState, geometry: Geometry) -> Tensor:
        # Proxy: negative log-likelihood for instantaneous pass
        if state.loss is not None:
            return torch.as_tensor(state.loss)
        return torch.tensor(0.0)


@dynamics_backend("diffusion")
class DiffusionDynamics(_SettleTelemetry):
    """Langevin dynamics over the geometry's Hopfield energy.

    The settle is a noisy relaxer: each step descends the same symmetric
    energy the em family settles (``_compute_hopfield_energy`` through the
    geometry's weights) with Langevin noise
    ``dh = -∇E dt + sqrt(2·D)·dW``. This makes diffusion a stochastic
    sampler over the *geometry's* fixed points — not a prior-only random
    walk (the pre-TODO28-audit defect: the energy never read the
    weights, so every topology produced the same trajectory statistics).

    Layer-structured geometries only (the validate() constraint map
    already forbids the rest): the energy is defined over the full
    activation stack. ``temperature=0`` removes the noise and runs the
    mean-field drift to its energy minimum, the stationary mean the noisy
    settle samples around. Falls back to a documented prior-only walk on the
    raw state when no layer structure exists (never reached through the
    campaign grid).
    """

    def __init__(self, config: StateDynamicsConfig | None = None):
        self.config = config or StateDynamicsConfig.diffusion()

    def _langevin_energy(
        self,
        leaves: list[Tensor],
        geometry: Geometry,
        target: Tensor | None,
        beta: float,
    ) -> Tensor:
        """Hopfield energy through the geometry + β output nudge."""
        energy = _compute_hopfield_energy(leaves, geometry)
        if target is not None and beta > 0:
            out = leaves[-1]
            energy = energy + beta * (out - _one_hot(target, out)).pow(2).sum()
        return energy

    def settle(
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
        on_step: Callable[[int, float], None] | None = None,
        *args,
        **kwargs,
    ) -> SettableState:
        x = state.x
        if x is None:
            raise ValueError("State must contain input 'x'")

        self._note_settle_start()
        layered = extract_layered_params(geometry)
        if layered is not None and layered.weights:
            block_builder = getattr(geometry, "settle_blocks", None)
            acts: list[Tensor] = (
                list(cast("list[Tensor]", block_builder(x, substrate)))
                if callable(block_builder)
                else list(geometry.forward_with_intermediates(x, substrate))
            )
            if len(acts) < 2:
                raise TypeError(
                    "Diffusion settling requires a layered activation stack"
                )
            input_act = acts[0]
            acts_box = SettleIterate(acts)
            energy_box = SettleIterate(torch.zeros(()))

            def _diffusion_step(step: int) -> None:
                leaves = [a.detach().requires_grad_(True) for a in acts_box.value]
                with torch.enable_grad():
                    energy = self._langevin_energy(
                        leaves, geometry, target, self.config.beta
                    )
                    grads = torch.autograd.grad(energy, leaves)
                with torch.no_grad():
                    noise_scale = math.sqrt(
                        2 * self.config.step_size * self.config.temperature
                    )
                    acts_box.value = [
                        a
                        - self.config.step_size * g
                        + (
                            noise_scale * torch.randn_like(a)
                            if noise_scale > 0
                            else torch.zeros_like(a)
                        )
                        for a, g in zip(leaves, grads, strict=True)
                    ]
                acts_box.value[0] = input_act  # clamp the input
                energy_box.value = energy

            def _energy_observer(step: int) -> bool:
                if on_step is not None:
                    on_step(step, energy_box.value.item())
                return False

            self._settle_steps_used = run_settle_loop(
                _diffusion_step,
                max_steps=self.config.max_steps,
                after_step=_energy_observer,
            )
            acts = [a.detach() for a in acts_box.value]
        else:
            # Fallback: prior-only walk on the raw state (no geometry
            # weights to descend) — unreachable through the campaign grid.
            h = substrate.initial_state(x).detach().requires_grad_(True)
            h_box = SettleIterate(h)
            energy_box = SettleIterate(torch.zeros(()))

            def _prior_step(step: int) -> None:
                with torch.enable_grad():
                    energy = self._prior_energy(h_box.value, target)
                    energy_grad = torch.autograd.grad(energy, h_box.value)[0]
                noise = torch.randn_like(h_box.value) * math.sqrt(
                    2 * self.config.step_size * self.config.temperature
                )
                with torch.no_grad():
                    h_box.value = (
                        h_box.value - self.config.step_size * energy_grad + noise
                    )
                h_box.value = h_box.value.detach().requires_grad_(True)
                energy_box.value = energy

            def _prior_observer(step: int) -> bool:
                if on_step is not None:
                    on_step(step, energy_box.value.item())
                return False

            self._settle_steps_used = run_settle_loop(
                _prior_step,
                max_steps=self.config.max_steps,
                after_step=_prior_observer,
            )
            acts = [h_box.value.detach()]

        new_state = _create_output_state(
            state,
            x=x,
            output=acts[-1],
            free_state=acts if target is None else None,
            nudged_state=acts if target is not None else None,
            activations=acts,
        )
        return new_state

    def solve_stationary_mean(
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
    ) -> SettableState:
        """Solve the stationary mean of the diffusion drift implicitly.

        The Langevin settle samples around the energy's minimum; its
        stationary mean is ``∇E(h) = 0`` with the input clamped. The
        Hopfield energy is quadratic in the activation stack, so the
        stationarity condition is the linear system ``H h = b``: ``I`` on each
        layer, ``−W_l`` / ``−W_lᵀ`` between neighbours and the β target
        nudge on the output. No step horizon is chosen (TODO155's domain
        ceiling does not cap this solve). A layout without a layer stack
        falls back to its closed-form prior mean.
        """
        x = state.x
        if x is None:
            raise ValueError("State must contain input 'x'")
        x_flat = x.flatten(1) if x.dim() > 2 else x
        self._note_settle_start()
        layered = extract_layered_params(geometry)
        if (
            layered is None
            or not layered.weights
            or is_tile_block_geometry(geometry)
            or pool_context_of(geometry) is not None
        ):
            return self._prior_stationary_mean(state, x, x_flat, substrate, target)

        acts = [
            a.detach() for a in geometry.forward_with_intermediates(x_flat, substrate)
        ]
        energy_acts = acts[1:]
        if len(energy_acts) > len(layered.weights):
            return self._prior_stationary_mean(state, x, x_flat, substrate, target)
        beta = float(self.config.beta) if target is not None else 0.0
        hessian, rhs, offsets = _stationary_system(
            energy_acts, x_flat, layered, target, beta
        )
        try:
            solved = torch.linalg.solve(hessian, rhs.T).T
        except RuntimeError:
            solved = torch.linalg.lstsq(hessian, rhs.T).solution.T
        mean_acts = [
            x_flat,
            *[
                solved[:, offsets[j] : offsets[j + 1]].to(energy_acts[0].dtype)
                for j in range(len(energy_acts))
            ],
        ]
        self._converged = True
        self._settle_steps_used = 1
        self._settle_layers = 1
        return _create_output_state(
            state,
            x=x,
            output=mean_acts[-1],
            free_state=mean_acts if target is None else None,
            nudged_state=mean_acts if target is not None else None,
            activations=mean_acts,
        )

    def _prior_stationary_mean(
        self,
        state: SettableState,
        x: Tensor,
        x_flat: Tensor,
        substrate: Substrate,
        target: Tensor | None,
    ) -> SettableState:
        """Closed-form stationary mean of the prior-only energy."""
        h = substrate.initial_state(x)
        h = h.flatten(1) if h.dim() > 2 else h
        beta = float(self.config.beta) if target is not None else 0.0
        if target is not None and beta > 0:
            mean = (beta / (1.0 + beta)) * _one_hot(target, h)
        else:
            mean = torch.zeros_like(h)
        self._converged = True
        self._settle_steps_used = 1
        self._settle_layers = 1
        return _create_output_state(
            state,
            x=x,
            output=mean,
            free_state=[mean] if target is None else None,
            nudged_state=[mean] if target is not None else None,
            activations=[x_flat, mean],
        )

    def _prior_energy(self, h: Tensor, target: Tensor | None) -> Tensor:
        """Fallback energy: weight shrinkage + β one-hot pull (prior-only)."""
        energy = h.pow(2).sum()
        if target is not None and self.config.beta > 0:
            energy = energy + self.config.beta * (h - _one_hot(target, h)).pow(2).sum()
        return energy

    def compute_energy_from_state(
        self,
        h: Tensor,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
        beta: float = 0.0,
    ) -> Tensor:
        """Prior-only energy of the raw state (shrinkage + β one-hot pull).

        The geometry-dependent energy lives in ``settle``/
        ``_langevin_energy`` over the full activation stack; this scalar
        form only serves the single-vector fallback and external probes.
        """
        energy = h.pow(2).sum()
        if target is not None and beta > 0:
            target_onehot = _one_hot(target, h)
            energy += beta * (h - target_onehot).pow(2).sum()
        return energy

    def compute_energy(self, state: SettableState, geometry: Geometry) -> Tensor:
        """Hopfield energy of the last settle's activation stack."""
        acts = state.free_state
        if acts is None:
            acts = state.nudged_state
        if acts is None:
            acts = state.activations
        if isinstance(acts, list) and len(acts) >= 2:
            return _compute_hopfield_energy(acts, geometry)
        h = _state_energy_vector(state)
        return self._prior_energy(_energy_tensor(h), None)


@dynamics_backend("lazy")
class LazyStateDynamics(_SettleTelemetry):
    """Sequential (Gauss–Seidel) EqProp settle — lazy per-layer activation.

    The Jacobi settle (EnergyMinimization family) updates every hidden
    layer simultaneously from the previous step's activations; this
    dynamics updates layers one at a time within a sweep, each reading
    the freshest neighbor values — the same symmetric-energy fixed point
    reached in systematically fewer sweeps (Gauss–Seidel vs Jacobi).
    On-demand activation: a layer is recomputed only when its turn comes,
    so the sweep-count contrast against an equivalent Jacobi settle is
    directly measurable on large-dim builds.

    Settles through the Substrate operator API (bottom-up passes via
    ``get_forward_operator()``; top-down reads are mathematical
    transposes). Requires a layer-structured geometry without recurrent
    weights — fail-loud otherwise. No momentum (the sequential sweep
    already carries fresh information per layer).

    Canonical contract (StateDynamics Protocol): settle runs the free
    phase when ``target is None`` and the nudged phase otherwise (output
    nudge applied each sweep, mirroring ``SubstrateSettleKernel.step``);
    compute_energy is the shared Hopfield energy of the settled acts.
    """

    def __init__(self, config: StateDynamicsConfig | None = None):
        self.config = config or StateDynamicsConfig.lazy()
        self._activation_cache: dict[int, list[Tensor]] = {}

    def _layered(self, geometry: Geometry) -> LayeredParams:
        params = extract_layered_params(geometry)
        if params is None or not params.weights:
            raise TypeError(
                f"LazyStateDynamics requires a layer-structured geometry, "
                f"got {type(geometry).__name__}"
            )
        if params.recurrent_weight is not None:
            raise TypeError(
                "LazyStateDynamics does not support recurrent geometry "
                "(SystemConfig.validate() already rejects the pairing)"
            )
        return params

    def settle(
        self,
        state: SettableState,
        geometry: Geometry,
        substrate: Substrate,
        target: Tensor | None = None,
        on_step: Callable[[int, float], None] | None = None,
        *args,
        **kwargs,
    ) -> SettableState:
        """Sequential per-layer settle (Gauss–Seidel sweeps)."""
        params = self._layered(geometry)
        op = substrate.get_forward_operator()
        weights, biases, activations = params.weights, params.biases, params.activations
        x = state.x
        if x is None:
            return state
        # Forward the pipeline's graph kwargs (edge_index, batch) exactly as
        # the kernel settle does; a batched graph input has no node-mode
        # reading (TODO136 F11).
        acts = list(geometry.forward_with_intermediates(x, substrate, **kwargs))
        pool = pool_context_of(geometry)
        beta = self.config.beta if target is not None else 0.0

        self._note_settle_start()
        if self._compiled_eligible(geometry, substrate, on_step, pool, kwargs, x):
            acts = self._settle_compiled(acts, params, beta, target)
        else:
            delta_box = SettleIterate(0.0)

            def _sweep(sweep: int) -> None:
                delta_box.value = self._run_sweep(
                    acts, weights, biases, activations, params, op, beta, target, pool
                )

            def _observe(sweep: int) -> bool:
                if on_step is not None:
                    on_step(sweep, delta_box.value)
                if sweep >= self.config.convergence_start:
                    self._activation_cache[sweep] = [a.clone() for a in acts]
                    if delta_box.value < self.config.convergence_threshold:
                        self._mark_converged(sweep)
                        return True
                return False

            self._settle_steps_used = run_settle_loop(
                _sweep, max_steps=self.config.max_steps, after_step=_observe
            )
        return _create_output_state(
            state,
            output=acts[-1],
            free_state=acts if target is None else None,
            nudged_state=acts if target is not None else None,
            activations=acts,
        )

    def _compiled_eligible(
        self,
        geometry: Geometry,
        substrate: Substrate,
        on_step: Callable[[int, float], None] | None,
        pool: PoolContext | None,
        kwargs: dict[str, object],
        x: Tensor,
    ) -> bool:
        """Whether the chunked compiled Gauss-Seidel path reproduces the eager path.

        The compiled chunk inlines the digital feedforward operator, ignores
        pooling, and pays a compile cost that only GPU runs amortise (measured
        on CPU: torch.compile is ~2.4x slower than the eager loop at demo
        scale). Everything else falls back to the eager loop.
        """
        return (
            self.config.compiled
            and x.device.type == "cuda"
            and on_step is None
            and not kwargs
            and pool is None
            and type(substrate).__name__ == "DigitalSubstrate"
            and not getattr(geometry, "accepts_graph_kwargs", False)
            and not self.config.track_free_energy_per_iter
        )

    def _settle_compiled(
        self,
        acts: list[Tensor],
        params: LayeredParams,
        beta: float,
        target: Tensor | None,
    ) -> list[Tensor]:
        """Chunked compiled settle with a per-chunk convergence check."""
        from computronium.ontology._settle_kernel import _compiled_lazy_settle_chunk

        max_steps = self.config.max_steps
        chunk = max(1, min(self.config.compiled_chunk_size, max_steps))
        chunks = math.ceil(max_steps / chunk)
        steps = 0
        previous: list[Tensor] = []

        def _advance(_chunk_idx: int) -> None:
            nonlocal acts, previous, steps
            run = min(chunk, max_steps - steps)
            acts, previous = _compiled_lazy_settle_chunk(
                acts,
                params.weights,
                params.biases,
                params.activations,
                self.config.step_size,
                beta,
                target,
                run,
                params.residual,
                self.config.max_energy,
            )
            steps += run

        def _observe(_chunk_idx: int) -> bool:
            sweep = steps - 1
            if sweep < self.config.convergence_start:
                return False
            self._activation_cache[sweep] = [a.clone() for a in acts]
            deltas = torch.stack([
                torch.dist(acts[k], previous[k], p=float("inf"))
                for k in range(1, len(acts))
            ])
            if deltas.max().item() < self.config.convergence_threshold:
                self._mark_converged(sweep)
                return True
            return False

        run_settle_loop(_advance, max_steps=chunks, after_step=_observe)
        self._settle_steps_used = steps
        return acts

    def _run_sweep(
        self,
        acts: list[Tensor],
        weights: tuple[Tensor, ...],
        biases: tuple[Tensor | None, ...],
        activations: tuple[nn.Module, ...],
        params: LayeredParams,
        op: ForwardOp,
        beta: float,
        target: Tensor | None,
        pool: PoolContext | None = None,
    ) -> float:
        """Run one Gauss-Seidel sweep and return max delta."""
        max_delta: Tensor | None = None
        if self.config.max_energy > 0:
            acts[:] = _clamp_activation_norms(acts, self.config.max_energy)
        max_layer_norm = (
            (2.0 * self.config.max_energy / max(1, len(acts) - 1)) ** 0.5
            if self.config.max_energy > 0
            else 0.0
        )

        # Update hidden layers
        for i in range(len(acts) - 2):
            h_new = _bounded_layer_norm(
                self._update_hidden_layer(
                    i, acts, weights, biases, activations, params, op, pool
                ),
                max_layer_norm,
            )
            delta = torch.dist(h_new, acts[i + 1], p=float("inf"))
            max_delta = delta if max_delta is None else torch.maximum(max_delta, delta)
            acts[i + 1] = h_new

        # Update output layer
        out = _bounded_layer_norm(
            self._update_output_layer(acts, weights, biases, beta, target, op, pool),
            max_layer_norm,
        )
        delta = torch.dist(out, acts[-1], p=float("inf"))
        max_delta = delta if max_delta is None else torch.maximum(max_delta, delta)
        acts[-1] = out

        return float(max_delta.item()) if max_delta is not None else 0.0

    def _update_hidden_layer(
        self,
        i: int,
        acts: list[Tensor],
        weights: tuple[Tensor, ...],
        biases: tuple[Tensor | None, ...],
        activations: tuple[nn.Module, ...],
        params: LayeredParams,
        op: ForwardOp,
        pool: PoolContext | None = None,
    ) -> Tensor:
        """Update a single hidden layer (Gauss-Seidel)."""
        pre = op(acts[i], weights[i])
        b = biases[i]
        if b is not None:
            pre = pre + b
        top_down = acts[i + 2] @ weights[i + 1]
        if (
            pool is not None
            and acts[i + 2].shape[0] != acts[i + 1].shape[0]
            and acts[i + 2].shape[0] == pool.counts.numel()
        ):
            top_down = pool.share(top_down)
        total = pre + top_down
        if params.residual and i > 0 and acts[i].shape == acts[i + 1].shape:
            total = total + acts[i]
        target_h = activations[i](total) if i < len(activations) else total
        return acts[i + 1] + self.config.step_size * (target_h - acts[i + 1])

    def _update_output_layer(
        self,
        acts: list[Tensor],
        weights: tuple[Tensor, ...],
        biases: tuple[Tensor | None, ...],
        beta: float,
        target: Tensor | None,
        op: ForwardOp,
        pool: PoolContext | None = None,
    ) -> Tensor:
        """Update the output layer with optional nudge."""
        pre_head = acts[-2]
        if pool is not None and pre_head.shape[0] == pool.index.numel():
            pre_head = pool.pool(pre_head)
        out = op(pre_head, weights[-1])
        b = biases[-1]
        if b is not None:
            out = out + b
        if beta > 0 and target is not None:
            out = out + beta * (_one_hot(target, out) - out)
        return out

    def compute_energy(self, state: SettableState, geometry: Geometry) -> Tensor:
        """Hopfield energy of the settled state (shared with the EqProp family)."""
        acts = state.free_state
        if acts is None:
            acts = state.activations
        if acts is None or isinstance(acts, Tensor):
            return torch.tensor(0.0)
        return _compute_hopfield_energy(list(acts), geometry)

    def get_cached_activations(self) -> dict[int, list[Tensor]]:
        """Return the per-sweep activation snapshots recorded during settling."""
        return self._activation_cache

    def clear_cache(self) -> None:
        """Clear the per-sweep activation cache."""
        self._activation_cache.clear()


__all__ = [
    "SETTLE_STEP_CALIBRATED",
    "SETTLE_STEP_DEFAULT",
    "DiffusionDynamics",
    "EnergyMinimizationDynamics",
    "ErrorPredictiveCodingDynamics",
    "InstantaneousDynamics",
    "LazyStateDynamics",
    "PredictiveSettlingDynamics",
    "SpikeIntegrationDynamics",
    "StateDynamics",
    "StateDynamicsConfig",
    "settle_step_default",
]
