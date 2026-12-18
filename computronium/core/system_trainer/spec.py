"""Serialization/deserialization utilities for System and JointSystem."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.ontology import (
    BackpropCredit,
    CreditAssignmentConfig,
    DiffusionEstimatorCredit,
    EligibilityPropCredit,
    ForwardTangentCredit,
    GeometryConfig,
    HomeostaticCredit,
    HybridCredit,
    LocalContrastiveCredit,
    LocalGoodnessCredit,
    LocalSupervisionCredit,
    ParameterUpdateConfig,
    PCALMCredit,
    PepitaCredit,
    RandomProjectionsCredit,
    RTRLReference,
    ScoreFunctionCredit,
    SettleAwareEstimatorCredit,
    StateDynamicsConfig,
    SubstrateConfig,
    SurrogateCredit,
    TargetInversionCredit,
    TemporalTraceCredit,
    ThermodynamicContrast,
    UnbiasedOnlineRTRLCredit,
    ZerothOrderCredit,
    geometry_from_config,
    substrate_from_config,
    update_from_config,
)

if TYPE_CHECKING:
    from computronium.core.joint.transition import PlasticityConfig, PlasticityPrimitive
    from computronium.core.system_trainer.protocol import JointSystem
    from computronium.ontology import (
        CreditAssignment,
        Geometry,
        ParameterUpdate,
        StateDynamics,
        Substrate,
        System,
    )


def extract_config(system: System) -> dict[str, object]:
    """Extract configuration from a composed System.

    Returns a dictionary mapping layer names to their configuration objects.
    This enables round-trip: System -> configs -> System.

    Args:
        system: A composed System instance.

    Returns:
        Dictionary with keys: substrate, geometry, dynamics, credit, update.
    """
    return {
        "substrate": system.substrate.config,
        "geometry": system.geometry.config,
        "dynamics": system.dynamics.config,
        "credit": system.credit.config,
        "update": system.update.config,
    }


def _geometry_from_config(geometry: GeometryConfig) -> Geometry:
    """Instantiate geometry from config (single dispatcher in ontology)."""
    return geometry_from_config(geometry)


def _dynamics_from_config(dynamics: StateDynamicsConfig) -> StateDynamics:
    """Instantiate dynamics from config via the ontology registry."""
    from computronium.ontology.dynamics import dynamics_from_config

    return dynamics_from_config(dynamics)


def _credit_from_config(config: CreditAssignmentConfig) -> CreditAssignment:  # ruff: ignore[too-many-branches, too-many-return-statements, complex-structure]
    """Instantiate the credit implementation named by ``config.credit_type``.

    Single dispatcher for the whole trainer family: the axis registry
    advertises every credit primitive, so a missing case here surfaces as an
    ``Unknown credit_type`` crash on a legal cell rather than a filtered one.
    """
    match config.credit_type.lower():
        case "thermodynamic_contrast" | "equilibrium":
            return ThermodynamicContrast(config)
        case (
            "random_projections" | "feedback_alignment" | ("direct_feedback_alignment")
        ):
            return RandomProjectionsCredit(config)
        case "local_goodness" | "forward_only":
            return LocalGoodnessCredit(config)
        case "pepita":
            return PepitaCredit(config)
        case "local_contrastive" | "per_layer_ff":
            return LocalContrastiveCredit(config)
        case "temporal_trace" | "spiking":
            return TemporalTraceCredit(config)
        case "target_inversion" | "target_prop":
            return TargetInversionCredit(config)
        case "homeostatic":
            return HomeostaticCredit(config)
        case "gradient" | "backprop":
            return BackpropCredit(config)
        case "hybrid":
            return HybridCredit(config)
        case "pc_alm":
            return PCALMCredit(config)
        case "forward_tangent":
            return ForwardTangentCredit(config)
        case "score_function":
            return ScoreFunctionCredit(config)
        case "zeroth_order":
            return ZerothOrderCredit(config)
        case "settle_aware_estimator":
            return SettleAwareEstimatorCredit(config)
        case "diffusion_estimator":
            return DiffusionEstimatorCredit(config)
        case "surrogate":
            return SurrogateCredit(config)
        case "local_supervision":
            return LocalSupervisionCredit(config)
        case "eligibility_prop":
            return EligibilityPropCredit(config)
        case "unbiased_rtrl":
            return UnbiasedOnlineRTRLCredit(config)
        case "rtrl_reference":
            return RTRLReference(config)
        case other:
            raise ValueError(f"Unknown credit_type: {other!r}")


def _credit_instance(credit: str) -> object | None:
    """The implementation ``credit`` names, or ``None`` for an unknown name."""
    factory = getattr(CreditAssignmentConfig, credit, None)
    if factory is None:
        return None
    return _credit_from_config(factory())


def error_blind_credit(credit: str) -> bool:
    """Whether a credit declares that it reads no error signal.

    Reads the ``error_blind`` ClassVar on the implementation the config names.
    Single source for the corpus instrument and the RL refusal rule: a credit
    that changes its declaration moves both, without a second table.
    """
    instance = _credit_instance(credit)
    return bool(getattr(instance, "error_blind", False))


def stochastic_credit(credit: str) -> bool:
    """Whether a credit declares a Monte Carlo pseudo-gradient.

    Reads the ``stochastic`` ClassVar on the implementation the config names.
    A stochastic estimate can draw exactly zero without the law being a no-op,
    so rung 0's all-zero check must skip it (TODO118 P3).
    """
    instance = _credit_instance(credit)
    return bool(getattr(instance, "stochastic", False))


def sequence_credit(credit: str) -> bool:
    """Whether a credit declares that it reads a time-major state.

    Reads the config classmethod's ``requires_sequence`` field, the declaration
    the composer uses to give the geometry its time axis. The declared space
    reads this one, so a task that emits ``(time, batch, features)`` is matched
    with a credit that reads it.
    """
    factory = getattr(CreditAssignmentConfig, credit, None)
    if not callable(factory):
        # A credit's name may collide with a dataclass field (a member
        # descriptor is not a factory); it declares no sequence lane.
        return False
    declared = getattr(factory(), "requires_sequence", False)
    return bool(declared)


def credit_identity_card(credit: str) -> object | None:
    """The identity card of the implementation ``credit`` names, or ``None``."""
    instance = _credit_instance(credit)
    return None if instance is None else getattr(instance, "IDENTITY_CARD", None)


def estimator_coordinate(credit: str) -> tuple[str, str]:
    """The ``(estimator_kind, bias_reference)`` a credit declares.

    One declaration, on the credit's identity card, read by the axis row and
    the claim-table lock. An unregistered or card-less credit reads
    ``unspecified`` so a missing declaration is visible, never defaulted into
    the taxonomy (TODO93 §2 estimator taxonomy).
    """
    card = credit_identity_card(credit)
    if card is None:
        return ("unspecified", "unspecified")
    return (
        str(getattr(card, "estimator_kind", "unspecified")),
        str(getattr(card, "bias_reference", "unspecified")),
    )


def _update_from_config(update: ParameterUpdateConfig) -> ParameterUpdate:
    """Instantiate update from config (canonical dispatch in ontology.update)."""
    return update_from_config(update)


def _plasticity_from_config(plasticity: PlasticityConfig):
    """Instantiate plasticity from config."""
    from computronium.core.plasticity import (
        NullPlasticity,
        closed_form_ridge_from_config,
        conflict_adaptive_from_config,
        create_fast_weight_plasticity,
        create_routing_plasticity,
        create_rule_state_plasticity,
        create_substrate_coupled_plasticity,
        temporal_psi_from_config,
    )

    # The retired rows (``rule_state``, ``substrate_coupled``) stay here: their
    # benchmarks construct them directly, and ``schema.gaps.GAPS`` records why
    # they are out of the inventory (TODO95 D1).
    factories = {
        "routing": create_routing_plasticity,
        "fast_weights": create_fast_weight_plasticity,
        "substrate_coupled": create_substrate_coupled_plasticity,
        "rule_state": create_rule_state_plasticity,
        "closed_form_ridge": closed_form_ridge_from_config,
        "temporal_psi": temporal_psi_from_config,
        "conflict_adaptive": conflict_adaptive_from_config,
    }
    plasticity_type = plasticity.plasticity_type.lower()
    factory = factories.get(plasticity_type)
    if factory is not None:
        return factory(plasticity)
    if plasticity_type == "null":
        return NullPlasticity()
    raise ValueError(f"Unknown plasticity_type: {plasticity_type!r}")


def compose_system_from_configs(
    substrate: SubstrateConfig,
    geometry: GeometryConfig,
    dynamics: StateDynamicsConfig,
    credit: CreditAssignmentConfig,
    update: ParameterUpdateConfig,
) -> System:
    """Compose a System from five configuration objects.

    This is the inverse of extract_config(), enabling the round-trip:
    System --extract_config--> configs --compose_system_from_configs--> System

    Args:
        substrate: Substrate configuration
        geometry: Geometry configuration
        dynamics: StateDynamics configuration
        credit: CreditAssignment configuration
        update: ParameterUpdate configuration

    Returns:
        A composed System with default implementations for each layer.
    """
    # Instantiate substrate from config (class named by the explicit type tag)
    substrate_instance = substrate_from_config(substrate)

    # Instantiate geometry from config
    geometry_instance = _geometry_from_config(geometry)

    # Instantiate dynamics from config
    dynamics_instance = _dynamics_from_config(dynamics)

    # Instantiate credit from config
    credit_instance = _credit_from_config(credit)

    # Instantiate update from config
    update_instance = _update_from_config(update)

    from computronium.core.system_trainer.factory import compose_system

    return compose_system(
        substrate_instance,
        geometry_instance,
        dynamics_instance,
        credit_instance,
        update_instance,
    )


def compose_joint_system_from_configs(
    substrate: SubstrateConfig,
    geometry: GeometryConfig,
    dynamics: StateDynamicsConfig,
    plasticity: PlasticityConfig,
    credit: CreditAssignmentConfig,
    update: ParameterUpdateConfig,
) -> JointSystem[
    Substrate,
    Geometry,
    StateDynamics,
    PlasticityPrimitive,
    CreditAssignment,
    ParameterUpdate,
]:
    """Compose a JointSystem from six configuration objects.

    This is the inverse of extract_config(), enabling the round-trip:
    JointSystem --extract_config--> configs --compose_joint_system_from_configs--> JointSystem

    Args:
        substrate: Substrate configuration
        geometry: Geometry configuration
        dynamics: StateDynamics configuration
        plasticity: Plasticity configuration
        credit: CreditAssignment configuration
        update: ParameterUpdate configuration

    Returns:
        A composed JointSystem with default implementations for each layer.
    """
    # Instantiate substrate from config (class named by the explicit type tag)
    substrate_instance = substrate_from_config(substrate)

    # Instantiate geometry from config
    geometry_instance = _geometry_from_config(geometry)

    # Instantiate dynamics from config
    dynamics_instance = _dynamics_from_config(dynamics)

    # Instantiate credit from config
    credit_instance = _credit_from_config(credit)

    # Instantiate update from config
    update_instance = _update_from_config(update)

    # Instantiate plasticity from config
    plasticity_instance = _plasticity_from_config(plasticity)

    from computronium.core.system_trainer.joint import compose_joint_system

    return compose_joint_system(
        substrate_instance,
        geometry_instance,
        dynamics_instance,
        plasticity_instance,
        credit_instance,
        update_instance,
    )


__all__ = [
    "compose_joint_system_from_configs",
    "compose_system_from_configs",
    "credit_identity_card",
    "error_blind_credit",
    "estimator_coordinate",
    "extract_config",
]
