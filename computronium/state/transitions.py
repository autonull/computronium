"""Plasticity Primitives and Coupled Transition Protocol."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from computronium.core.identity_card import AlgorithmIdentityCard

if TYPE_CHECKING:
    from torch import Tensor

    from computronium.state.composite import CompositeState
    from computronium.state.context import SystemContext


# ============================================================
# PlasticityConfig: 6th Axis Configuration
# ============================================================


@dataclass(frozen=True, slots=True)
class PlasticityConfig:
    """Configuration for the Plasticity/MetaDynamics axis (M).

    Attributes:
        plasticity_type: Type of plasticity primitive.
        plastic_state_dims: Dimensions for plastic state variables (ψ).
        consolidation_config: Configuration for episode-boundary consolidation.
    """

    plasticity_type: str = "null"
    plastic_state_dims: dict[str, int] | None = None
    consolidation_config: dict[str, object] | None = None

    @classmethod
    def null(cls) -> PlasticityConfig:
        """Null plasticity configuration (Zero-Extension Theorem)."""
        return cls(plasticity_type="null")

    @classmethod
    def routing(cls, gate_dim: int = 64, **kwargs: object) -> PlasticityConfig:
        """Routing plasticity: state-dependent pathway gating."""
        return cls(
            plasticity_type="routing",
            plastic_state_dims={"gate_logits": gate_dim, "active_routes": gate_dim},
            consolidation_config=kwargs,
        )

    @classmethod
    def fast_weights(
        cls, fast_weight_dim: int = 512, **kwargs: object
    ) -> PlasticityConfig:
        """Fast weight plasticity: episode-local associative memory."""
        return cls(
            plasticity_type="fast_weights",
            plastic_state_dims={"fast_weights": fast_weight_dim},
            consolidation_config=kwargs,
        )

    @classmethod
    def substrate_coupled(cls, **kwargs: object) -> PlasticityConfig:
        """Substrate-coupled plasticity: reuse substrate adapters as physical plasticity."""
        return cls(
            plasticity_type="substrate_coupled",
            plastic_state_dims=None,  # ψ ≡ σ or tightly coupled
            consolidation_config=kwargs,
        )

    @classmethod
    def rule_state(cls, num_operators: int = 8, **kwargs: object) -> PlasticityConfig:
        """Rule state plasticity (Z3): operator selection via ψ."""
        return cls(
            plasticity_type="rule_state",
            plastic_state_dims={"operator_logits": num_operators},
            consolidation_config=kwargs,
        )

    @classmethod
    def temporal_psi(
        cls,
        trace_decay: float = 0.9,
        trace_decay_schedule: str = "constant",
        **kwargs: object,
    ) -> PlasticityConfig:
        """Temporal-ψ plasticity (TODO19): trace-decayed ridge readout.

        ρ < 1 forgets: enables frozen-θ task migration A₀ → A₁ where the
        forget-free ρ = 1 law blends conflicting task fits.
        ``trace_decay_schedule``: "constant" (default), "exponential", or "linear".
        ``replace_readout`` defaults to True — the margin-robust channel is
        the validated operating point (the additive residual channel is
        inert on confident frozen-net margins, X-TPC-001 defect D-TPC-b).
        """
        return cls(
            plasticity_type="temporal_psi",
            plastic_state_dims=None,
            consolidation_config={
                "trace_decay": trace_decay,
                "trace_decay_schedule": trace_decay_schedule,
                "replace_readout": True,
                **kwargs,
            },
        )

    @classmethod
    def conflict_adaptive(
        cls, conflict_threshold: float = 0.65, **kwargs: object
    ) -> PlasticityConfig:
        """Conflict-adaptive ψ (TODO19 R7): self-switching trace decay.

        The law detects fit conflict from its own readout agreement and
        switches ρ between ``forget_decay`` and 1.0 — no task boundaries
        handed in. ``replace_readout`` defaults to True (margin-robust
        channel, see ``temporal_psi``).
        """
        return cls(
            plasticity_type="conflict_adaptive",
            plastic_state_dims=None,
            consolidation_config={"conflict_threshold": conflict_threshold, **kwargs},
        )

    @classmethod
    def closed_form_ridge(
        cls, ridge_lambda: float = 1e-3, **kwargs: object
    ) -> PlasticityConfig:
        """Closed-form ridge plasticity: ψ computed from nudged activity."""
        return cls(
            plasticity_type="closed_form_ridge",
            plastic_state_dims=None,
            consolidation_config={"ridge_lambda": ridge_lambda, **kwargs},
        )

    @classmethod
    def hyperparameters(cls, _primitive_name: str = "") -> dict[str, object]:
        """Hyperparameter ranges owned by the plasticity axis.

        These are the knobs the plasticity config reads. The sweep unions the
        hyperparameters() of all primitives named by a coordinate.

        Args:
            primitive_name: The specific plasticity primitive name for availability predicates.
        """
        from computronium.experiment.legality.dsl import expr_from_string

        return {
            "gate_dim": {
                "domain": (8, 512, "int"),
                "availability": expr_from_string('plasticity == "routing"'),
            },
            "fast_weight_dim": {
                "domain": (64, 2048, "int"),
                "availability": expr_from_string('plasticity == "fast_weights"'),
            },
            "num_operators": {
                "domain": (2, 32, "int"),
                "availability": expr_from_string('plasticity == "rule_state"'),
            },
            "trace_decay": {
                "domain": (0.5, 1.0, "linear"),
                # The axis's ladder: the one continuous knob the plasticity
                # axis declares. ``conflict_adaptive`` and ``temporal_psi`` are
                # its only readers, and both read at chance for a reason the
                # step cannot fix (no gradient reaches their indices), so the
                # ladder moves a knob before it calls the rule broken (D17).
                "primary": True,
                "availability": expr_from_string(
                    'plasticity in ["temporal_psi", "conflict_adaptive"]'
                ),
            },
            "trace_decay_schedule": {
                "domain": ["constant", "exponential", "linear"],
                "availability": expr_from_string('plasticity == "temporal_psi"'),
            },
            "conflict_threshold": {
                "domain": (0.1, 0.9, "linear"),
                "availability": expr_from_string('plasticity == "conflict_adaptive"'),
            },
        }


# ============================================================
# PlasticityPrimitive: Protocol for plasticity laws
# ============================================================


@runtime_checkable
class PlasticityPrimitive(Protocol):
    """Protocol for plasticity dynamics: ψ_{t+1} = P(ψ_t, z_t; θ, G, S).

    Plasticity receives the full joint state and returns updated plastic state.
    It does NOT modify θ directly — only consolidation at episode boundaries
    can promote consolidatable ψ to θ.
    """

    config: PlasticityConfig

    @abstractmethod
    def step(
        self,
        psi: dict[str, Tensor],
        z: CompositeState,
        context: SystemContext,
    ) -> dict[str, Tensor]:
        """Compute next plastic state.

        Args:
            psi: Current plastic state ψ_t
            z: Full joint state (activity, plastic, substrate)
            context: Immutable system context (θ, geometry, substrate, configs)

        Returns:
            Updated plastic state ψ_{t+1}
        """
        ...

    @abstractmethod
    def initial_psi(
        self, context: SystemContext, batch_size: int = 1
    ) -> dict[str, Tensor]:
        """Create initial plastic state for a new episode."""
        ...


# ============================================================
# NullPlasticity: Zero-Extension Theorem (ψ_{t+1} = ψ_t)
# ============================================================


class NullPlasticity:
    """Null plasticity: ψ_{t+1} = ψ_t — Joint system with M=Null ≡ 5-D system.

    This is the compatibility slice that makes every 5-D system a valid
    6-D coordinate with M=Null. The Zero-Extension Theorem guarantees
    behavioral equivalence.
    """

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="NullPlasticity",
        reference_equations="Zero-Extension Invariant (internal, J1 lock): F_θ^Null(z)|_x = D_θ(x)",
        deviations_from_literature=(
            "not a learning rule: the identity law ψ_{t+1} = ψ_t that "
            "makes 5-D systems valid 6-D coordinates",
        ),
        objective_function=None,
        pseudo_gradient_def="none (ψ constant; no credit routed through P)",
        symmetry_requirements=("none",),
        approximation_parameters=(),
        validated_limits=(
            "J1 lock: 5-D build trained identically produces bitwise-equal "
            "θ (numerical-tolerance certification, Level 4)",
        ),
    )

    config = PlasticityConfig.null()

    def step(
        self,
        psi: dict[str, Tensor],
        z: CompositeState,
        context: SystemContext,
    ) -> dict[str, Tensor]:
        """Null plasticity: plastic state unchanged."""
        return psi

    def initial_psi(
        self, context: SystemContext, batch_size: int = 1
    ) -> dict[str, Tensor]:
        """Null plasticity has no plastic state."""
        return {}


# ============================================================
# CoupledTransition Protocol: The Linchpin
# ============================================================


@runtime_checkable
class CoupledTransition(Protocol):
    """Joint dynamical system transition: z_{t+1} = F_θ(z_t; G, S, M).

    The core protocol for the 6-D joint architecture. Executes one step
    of the coupled system, including:
    1. Activity evolution (StateDynamics)
    2. Plasticity projection (PlasticityPrimitive)
    3. Substrate physics (Substrate)
    """

    @abstractmethod
    def step(
        self,
        z: CompositeState,
        context: SystemContext,
    ) -> CompositeState:
        """Execute one step of the joint dynamical system.

        Args:
            z: Current joint state z_t = (x_t, ψ_t, σ_t)
            context: Immutable context containing θ, geometry, substrate, configs

        Returns:
            Next joint state z_{t+1}
        """
        ...


# Type aliases for external API
TransitionFn = "CoupledTransition"


# Import for TYPE_CHECKING (avoid circular)
