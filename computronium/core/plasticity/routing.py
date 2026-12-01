"""Routing Plasticity: State-dependent pathway gating and sparse routing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import torch
from torch import Tensor

from computronium.core.identity_card import AlgorithmIdentityCard
from computronium.core.joint.transition import PlasticityConfig
from computronium.core.plasticity._config import knob

if TYPE_CHECKING:
    from computronium.ontology.geometry import ActivationLayout
    from computronium.state import CompositeState, SystemContext


@dataclass(frozen=True, slots=True)
class RoutingPlasticityConfig:
    """Configuration for routing plasticity dynamics.

    Attributes:
        gate_dim: Dimension of gate logits and active routes.
        temperature: Gumbel-Softmax temperature for differentiable routing.
        top_k: Number of routes to activate (None = all above threshold).
        decay: Decay factor for gate logits between steps.
        learning_rate: Learning rate for gate logit updates.
    """

    gate_dim: int = 64
    temperature: float = 1.0
    top_k: int | None = None
    decay: float = 0.99
    learning_rate: float = 0.01


class RoutingPlasticity:
    """Routing plasticity: state-dependent pathway gating.

    Maintains gate logits that control which pathways are active.
    Uses differentiable routing (Gumbel-Softmax) during training,
    hard selection at evaluation.

    ψ = (gate_logits, active_routes) where:
    - gate_logits: learnable gating parameters [batch, gate_dim]
    - active_routes: binary/soft mask of active pathways [batch, gate_dim]

    The plasticity law:
        gate_logits_{t+1} = decay * gate_logits_t + lr * (x @ G)
        active_routes = GumbelSoftmax(gate_logits, temperature)  # training
                    = top_k(gate_logits)                         # eval

    G is a fixed random input→gate projection (deterministically seeded
    per input_dim), so each gate receives its own state-dependent drive —
    gates differentiate across units AND samples (audited F3 fix: the
    previous scalar |x|-mean drive left every gate identical, reducing
    modulate to constant gain control).

    Modulation is per-unit: each layer's activations are scaled by
    sigmoid(gate_logits @ U_ℓ) where U_ℓ is a fixed gate→unit projection
    seeded by layer index — real per-sample, per-unit routing over the
    network's units (the flat-MLP re-spec of pathway gating; there are no
    distinct physical pathways to mask in a distinct physical pathways to mask in a dense geometry).
    """

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="RoutingPlasticity",
        reference_equations="state-dependent gating / sparse conditional computation (mixture-of-experts lineage); framework re-spec",
        deviations_from_literature=(
            "gates driven by a fixed random input→gate projection G "
            "seeded per input_dim (F3 fix: scalar |x|-mean drive left "
            "every gate identical — gain control, not routing)",
            "modulation is per-unit via fixed gate→unit projections "
            "(dense geometries have no distinct physical pathways)",
            "Gumbel-Softmax during training, top-k hard selection at eval",
        ),
        objective_function=None,
        pseudo_gradient_def="gate_logits_{t+1} = decay·gate_logits_t + lr·(x @ G); active_routes = GumbelSoftmax(logits)/top-k",
        symmetry_requirements=("none",),
        approximation_parameters=(
            "gate_dim",
            "temperature",
            "top_k",
            "decay",
            "learning_rate",
        ),
        validated_limits=(
            "L2 gate-entropy lock (≥ 0); compute-efficiency question is "
            "an open experimental suite, not an established result",
        ),
    )

    config: PlasticityConfig

    def __init__(
        self,
        gate_dim: int = 64,
        temperature: float = 1.0,
        top_k: int | None = None,
        decay: float = 0.99,
        learning_rate: float = 0.01,
    ) -> None:
        """Initialize routing plasticity.

        Args:
            gate_dim: Number of routing gates.
            temperature: Gumbel-Softmax temperature.
            top_k: Number of routes to keep active (None = threshold-based).
            decay: Gate logit decay per step.
            learning_rate: Gate logit update learning rate.
        """
        self._config = RoutingPlasticityConfig(
            gate_dim=gate_dim,
            temperature=temperature,
            top_k=top_k,
            decay=decay,
            learning_rate=learning_rate,
        )
        self.config = PlasticityConfig.routing(gate_dim=gate_dim)
        # Fixed random projections, lazy per input_dim / layer width
        self._gate_proj: dict[int, Tensor] = {}
        self._unit_proj: dict[int, Tensor] = {}
        self.training: bool = True  # nn.Module-like training flag

    def train(self, mode: bool = True) -> RoutingPlasticity:
        """Set training mode (nn.Module compatibility)."""
        self.training = mode
        return self

    def eval(self) -> RoutingPlasticity:
        """Set evaluation mode (nn.Module compatibility)."""
        self.training = False
        return self

    @property
    def gate_dim(self) -> int:
        return self._config.gate_dim

    def _gate_projection(self, input_dim: int, device: torch.device) -> Tensor:
        """Fixed input→gate drive matrix, [input_dim, gate_dim]."""
        if input_dim not in self._gate_proj:
            generator = torch.Generator(device=device)
            generator.manual_seed(input_dim * 7717 + 13)
            self._gate_proj[input_dim] = torch.randn(
                input_dim, self.gate_dim, generator=generator, device=device
            ) / (input_dim**0.5)
        return self._gate_proj[input_dim]

    def _unit_projection(
        self, layer_index: int, width: int, device: torch.device
    ) -> Tensor:
        """Fixed gate→unit mask matrix for a layer, [gate_dim, width]."""
        key = layer_index * 100_003 + width
        if key not in self._unit_proj:
            generator = torch.Generator(device=device)
            generator.manual_seed(layer_index * 2654435761 + width)
            self._unit_proj[key] = torch.randn(
                self.gate_dim, width, generator=generator, device=device
            ) / (self.gate_dim**0.5)
        return self._unit_proj[key]

    def to(self, device: torch.device) -> RoutingPlasticity:
        """Move projection matrices to device."""
        self._gate_proj = {k: v.to(device) for k, v in self._gate_proj.items()}
        self._unit_proj = {k: v.to(device) for k, v in self._unit_proj.items()}
        return self

    def initial_psi(
        self, context: SystemContext | None, batch_size: int = 1
    ) -> dict[str, Tensor]:
        """Create initial plastic state.

        Args:
            context: System context supplying the target device (unused otherwise).
            batch_size: Batch size for the plastic state tensors.

        Returns:
            Dict with gate_logits and active_routes initialized to zero.
        """
        device = context.device if context is not None else None
        return {
            "gate_logits": torch.zeros(batch_size, self.gate_dim, device=device),
            "active_routes": torch.zeros(batch_size, self.gate_dim, device=device),
        }

    def step(
        self,
        psi: dict[str, Tensor],
        z: CompositeState,
        context: SystemContext | None,
    ) -> dict[str, Tensor]:
        """Compute next plastic state.

        Args:
            psi: Current plastic state with gate_logits and active_routes.
            z: Full joint state (activity, plastic, substrate).
            context: Immutable system context.

        Returns:
            Updated plastic state.
        """
        gate_logits = psi["gate_logits"]
        batch_size = gate_logits.shape[0]

        # Decay gate logits
        new_gate_logits = self._config.decay * gate_logits

        # Update based on activity if available
        if "x" in z.activity:
            # The joint transition stores activity["x"] as the input tensor;
            # ActivityValue's other arms are for output/metric channels.
            x = cast("Tensor", z.activity["x"])  # [batch, input_dim]
            # Handle batch size mismatch
            if x.shape[0] != batch_size:
                # Expand or truncate gate logits to match x
                if x.shape[0] > batch_size:
                    # expand() only grows singleton dims — a psi batch
                    # smaller than the data batch needs a repeat+truncate.
                    reps = -(-x.shape[0] // batch_size)
                    new_gate_logits = new_gate_logits.repeat(reps, 1)[: x.shape[0]]
                else:
                    new_gate_logits = new_gate_logits[: x.shape[0]]
                batch_size = x.shape[0]

            # Per-gate drive from input statistics (fixed projection). The
            # width is the *flattened* input, not dim 1: a [B, C, H, W] batch
            # would otherwise project 784 features through a C-wide matrix
            # (measured 2026-11-13, TODO91 S6: mnist patched transformer died
            # on "32x784 and 1x64").
            x_flat = x.flatten(1) if x.dim() > 2 else x
            gate_proj = self._gate_projection(x_flat.shape[1], x.device)
            gate_drive = x_flat @ gate_proj  # [batch, gate_dim]
            new_gate_logits += self._config.learning_rate * gate_drive

        # Compute active routes
        # Use training mode if context has theta with requires_grad
        if context is not None and hasattr(context, "theta"):
            is_training = any(p.requires_grad for p in context.theta.values())
        else:
            is_training = self.training
        if is_training:
            # Training: differentiable Gumbel-Softmax
            active_routes = self._gumbel_softmax(new_gate_logits)
        else:
            # Evaluation: hard top-k or threshold
            active_routes = self._hard_select(new_gate_logits)

        return {
            "gate_logits": new_gate_logits,
            "active_routes": active_routes,
        }

    def _gumbel_softmax(self, logits: Tensor) -> Tensor:
        """Differentiable routing via Gumbel-Softmax."""
        gumbels = -torch.empty_like(logits).exponential_().log()
        gumbels = (logits + gumbels) / self._config.temperature
        return torch.softmax(gumbels, dim=-1)

    def _hard_select(self, logits: Tensor) -> Tensor:
        """Hard route selection for evaluation."""
        if self._config.top_k is not None:
            # Top-k selection
            _, indices = torch.topk(logits, k=self._config.top_k, dim=-1)
            routes = torch.zeros_like(logits)
            routes.scatter_(-1, indices, 1.0)
            return routes
        else:
            # Threshold-based (sigmoid > 0.5)  # ruff: ignore[commented-out-code]
            return (torch.sigmoid(logits) > 0.5).float()

    def modulate(
        self,
        activations: list[Tensor] | Tensor,
        psi: dict[str, Tensor],
        layout: ActivationLayout | None = None,
    ) -> list[Tensor] | Tensor:
        """Apply per-unit routing gates to activations.

        Each layer is scaled by sigmoid(gate_logits @ U_ℓ): a per-sample,
        per-unit soft mask (per-layer fixed projection, seeded by layer
        index). Zero ψ yields the uniform 0.5 mask; stepped ψ differentiates
        units — the realized routing mechanism.

        If layout is provided, it is accepted for signature compatibility but
        not used by this plasticity (routing is per-unit, not per-feature).
        """
        gate_logits = psi.get("gate_logits")
        if gate_logits is None:
            return activations

        acts = activations if isinstance(activations, list) else [activations]
        modulated: list[Tensor] = []
        for i, a in enumerate(acts):
            width = a.shape[-1]
            unit_proj = self._unit_projection(i, width, gate_logits.device)
            mask = torch.sigmoid(gate_logits @ unit_proj)  # [batch, width]
            # A time-major sequence activation is (time, batch, width); its
            # gate logits are per time, so the mask broadcasts across the
            # batch axis instead of matching the leading axis.
            while a.dim() > mask.dim():
                mask = mask.unsqueeze(1)
            if a.dim() > 2 or a.shape[0] == mask.shape[0]:
                modulated.append(a * mask)
            else:
                modulated.append(a)
        return modulated if isinstance(activations, list) else modulated[0]


def create_routing_plasticity(config: PlasticityConfig) -> RoutingPlasticity:
    """Factory to create RoutingPlasticity from PlasticityConfig.

    Args:
        config: PlasticityConfig with plasticity_type="routing".

    Returns:
        Configured RoutingPlasticity instance.

    Raises:
        ValueError: If config is not routing type.
    """
    if config.plasticity_type != "routing":
        raise ValueError(f"Expected routing config, got {config.plasticity_type}")

    gate_dim = (
        config.plastic_state_dims.get("gate_logits", 64)
        if config.plastic_state_dims
        else 64
    )
    consolidation = config.consolidation_config or {}

    return RoutingPlasticity(
        gate_dim=gate_dim,
        temperature=knob(consolidation, "temperature", 1.0),
        top_k=cast("int | None", consolidation.get("top_k")),
        decay=knob(consolidation, "decay", 0.99),
        learning_rate=knob(consolidation, "learning_rate", 0.01),
    )
