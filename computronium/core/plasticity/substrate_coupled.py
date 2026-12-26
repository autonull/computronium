"""Substrate-Coupled Plasticity: Reuse substrate physics as plasticity."""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch
from torch import Tensor

from computronium.core.identity_card import AlgorithmIdentityCard
from computronium.core.joint.transition import PlasticityConfig

if TYPE_CHECKING:
    from computronium.ontology.geometry import ActivationLayout
    from computronium.state import CompositeState, SystemContext


class SubstrateCoupledPlasticity:
    """Substrate-coupled plasticity: reuse substrate adapters as physical plasticity.

    In this formulation, the plastic state ψ IS the substrate state σ
    (or a subset thereof). The plasticity dynamics are exactly the
    substrate's physical evolution laws (memristive drift, analog noise,
    quantum decoherence, etc.).

    The standard step reads the substrate-owned σ carried in ``z.substrate``
    and exposes a read-only plastic readout to ``modulate``; σ itself mutates
    only through the substrate's own operators (J4).

    ψ ≡ σ  (plastic state is a readout of substrate state)
    """

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="SubstrateCoupledPlasticity",
        reference_equations="physical plasticity = substrate state evolution (memristive drift, analog noise, decoherence); internal formulation",
        deviations_from_literature=(
            "no separate plasticity law: the standard step reads substrate "
            "state σ and modulates activity through a read-only σ readout, "
            "while σ evolves only via the substrate's own operators",
        ),
        objective_function=None,
        pseudo_gradient_def="read-only σ readout from z.substrate; substrate weight_update_operator evolves σ within the joint transition",
        symmetry_requirements=("inherits the substrate's physical constraints",),
        approximation_parameters=(),
        validated_limits=(
            "J4 lock: substrate_owned variables mutate only via "
            "Substrate.forward_operator; physical-hardware validation is "
            "future work (simulated substrates only)",
        ),
    )

    config: PlasticityConfig

    def __init__(self, **kwargs: object) -> None:
        """Initialize substrate-coupled plasticity.

        Args:
            **kwargs: Ignored (kept for config compatibility).
        """
        self.config = PlasticityConfig.substrate_coupled()

    def initial_psi(
        self, context: SystemContext | None, batch_size: int = 1
    ) -> dict[str, Tensor]:
        """Create initial plastic state.

        Substrate-coupled plasticity has no separate plastic state —
        plasticity IS the substrate state evolution.

        Args:
            context: System context (unused).
            batch_size: Batch size (unused, kept for protocol compliance).

        Returns:
            Empty dict (ψ is empty, substrate state in σ).
        """
        return {}

    def step(
        self,
        psi: dict[str, Tensor],
        z: CompositeState,
        context: SystemContext,
    ) -> dict[str, Tensor]:
        """Read substrate-owned σ into a read-only plastic readout.

        Args:
            psi: Current plastic state.
            z: Full joint state (substrate state in z.substrate).
            context: Immutable system context.

        Returns:
            Plastic state carrying the σ readout, or unchanged ψ if σ is absent.
        """
        del context
        sigma = z.substrate
        if not sigma:
            return psi
        tensors = [v for v in sigma.values() if isinstance(v, Tensor)]
        if not tensors:
            return psi
        device = tensors[0].device
        stat = torch.stack([
            torch.tanh(v.detach().float().mean()).clamp(-1.0, 1.0).to(device)
            if torch.isfinite(v).all()
            else torch.zeros((), device=device)
            for v in tensors
        ])
        return {**psi, "sigma": stat.mean().reshape(1)}

    def modulate(
        self,
        activations: list[Tensor] | Tensor | None,
        psi: dict[str, Tensor],
        layout: ActivationLayout | None = None,
    ) -> list[Tensor] | Tensor | None:
        """Scale activations by the substrate σ readout."""
        del layout
        sigma = psi.get("sigma")
        if sigma is None or activations is None:
            return activations
        scale = 1.0 + 0.1 * torch.tanh(sigma.detach().float().mean())

        def _apply(a: Tensor) -> Tensor:
            return a * scale.to(a.device, a.dtype)

        if isinstance(activations, list):
            return [_apply(a) for a in activations]
        return _apply(activations)


def create_substrate_coupled_plasticity(
    config: PlasticityConfig,
) -> SubstrateCoupledPlasticity:
    """Factory to create SubstrateCoupledPlasticity from PlasticityConfig.

    Args:
        config: PlasticityConfig with plasticity_type="substrate_coupled".

    Returns:
        SubstrateCoupledPlasticity instance.

    Raises:
        ValueError: If config is not substrate_coupled type.
    """
    if config.plasticity_type != "substrate_coupled":
        raise ValueError(
            f"Expected substrate_coupled config, got {config.plasticity_type}"
        )

    return SubstrateCoupledPlasticity(**(config.consolidation_config or {}))
