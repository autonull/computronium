"""ContinualJointSystem: Joint system adapted for continual learning."""

from __future__ import annotations

from typing import TYPE_CHECKING

from torch import Tensor, nn

from computronium.core.joint.context import build_system_context
from computronium.ontology import (
    CreditAssignment,
    Geometry,
    ParameterUpdate,
    StateDynamics,
    Substrate,
)
from computronium.state import SystemContext
from computronium.state.transitions import PlasticityPrimitive


class ContinualJointSystem(nn.Module):
    """Joint system adapted for continual learning with 10-class output.

    Uses task masking instead of task-specific heads. The joint system
    outputs total_classes logits (task_id * classes_per_task), and we mask
    the loss to the current task's classes_per_task classes.

    Maintains plastic state (ψ) across training steps for ψ/θ decoupling.
    """

    def __init__(
        self,
        substrate: Substrate | None = None,
        geometry: Geometry | None = None,
        dynamics: StateDynamics | None = None,
        credit: CreditAssignment | None = None,
        update: ParameterUpdate | None = None,
        plasticity: PlasticityPrimitive | None = None,
        classes_per_task: int = 2,
    ):
        super().__init__()
        from typing import cast
        from types import SimpleNamespace

        # Backward compat: if first arg is a joint_system object, extract components.
        # hasattr doesn't narrow for pyright; ignore the attr access on the union.
        if (
            geometry is None
            and substrate is not None
            and hasattr(substrate, "substrate")
        ):  # type: ignore[attr-defined]
            joint_system = cast(SimpleNamespace, substrate)
            self.substrate = joint_system.substrate
            self.geometry = joint_system.geometry
            self.dynamics = joint_system.dynamics
            self.credit = joint_system.credit
            self.update = joint_system.update
            self.plasticity = joint_system.plasticity
        else:
            self.substrate = substrate
            self.geometry = geometry
            self.dynamics = dynamics
            self.credit = credit
            self.update = update
            self.plasticity = plasticity

        # Register geometry as submodule so .to(device) works
        if isinstance(geometry, nn.Module):
            self.register_module("geometry", geometry)

        # Current task
        self.current_task = 0

        # Classes per task for loss masking
        self.classes_per_task = classes_per_task

        # Plastic state (ψ) - maintained across steps for fast weights
        self._psi: dict[str, Tensor] | None = None

    @classmethod
    def from_joint_system(
        cls, joint_system, classes_per_task: int = 2
    ) -> ContinualJointSystem:
        """Create from a composed JointSystem."""
        return cls(
            substrate=joint_system.substrate,
            geometry=joint_system.geometry,
            dynamics=joint_system.dynamics,
            credit=joint_system.credit,
            update=joint_system.update,
            plasticity=joint_system.plasticity,
            classes_per_task=classes_per_task,
        )

    @property
    def joint_system(self):
        """Backward compatibility: return a joint-system-like object."""
        from types import SimpleNamespace

        return SimpleNamespace(
            substrate=self.substrate,
            geometry=self.geometry,
            dynamics=self.dynamics,
            credit=self.credit,
            update=self.update,
            plasticity=self.plasticity,
            context=self.context,
        )

    def copy(self):
        """Create a copy of this ContinualJointSystem (for LwF previous model)."""
        # Create a new geometry with the same config (deep copy of parameters)
        from computronium.ontology import FeedforwardGeometry

        # self.geometry is Geometry | None; copy() is only called when geometry exists
        geometry = self.geometry
        assert geometry is not None
        # geometry is FeedforwardGeometry (nn.Module + Geometry) at runtime
        new_geometry = FeedforwardGeometry(geometry.config)
        new_geometry.load_state_dict(geometry.state_dict())  # type: ignore[attr-defined]

        # Create a new instance with copied geometry, shared other components
        new_model = self.__class__(
            substrate=self.substrate,
            geometry=new_geometry,
            dynamics=self.dynamics,
            credit=self.credit,
            update=self.update,
            plasticity=self.plasticity,
        )
        # Copy plastic state
        new_model.current_task = self.current_task
        if self._psi is not None:
            new_model._psi = {k: v.clone() for k, v in self._psi.items()}
        # Ensure it's on the same device
        device = next(self.parameters()).device
        new_model.to(device)
        return new_model

    def __deepcopy__(self, memo):
        """Support copy.deepcopy."""
        return self.copy()

    def to(self, *args, **kwargs):
        """Override to ensure joint system components are moved to device."""
        self = super().to(*args, **kwargs)  # ruff: ignore[self-or-cls-assignment]
        device = args[0] if args else kwargs.get("device")
        if device is not None:
            # Components are protocol types; hasattr is the runtime check.
            # The protocols don't declare .to(), so we guard at runtime.
            if hasattr(self.substrate, "to"):
                self.substrate.to(device)  # type: ignore[attr-defined]
            if hasattr(self.plasticity, "to"):
                self.plasticity.to(device)  # type: ignore[attr-defined]
            if hasattr(self.credit, "to"):
                self.credit.to(device)  # type: ignore[attr-defined]
            if hasattr(self.update, "to"):
                self.update.to(device)  # type: ignore[attr-defined]
            if hasattr(self.dynamics, "to"):
                self.dynamics.to(device)  # type: ignore[attr-defined]
        return self

    @property
    def context(self) -> SystemContext:
        """SystemContext bound to the current θ and component configs."""
        return self._make_context()

    def _make_context(self) -> SystemContext:
        """Create SystemContext from this joint system."""
        # build_system_context requires all components except plasticity.
        # All are provided by from_joint_system; direct construction must supply them.
        assert self.geometry is not None
        assert self.substrate is not None
        assert self.dynamics is not None
        assert self.credit is not None
        assert self.update is not None
        return build_system_context(
            geometry=self.geometry,
            substrate=self.substrate,
            dynamics=self.dynamics,
            credit=self.credit,
            update=self.update,
            plasticity=self.plasticity,
        )

    def forward(self, x: Tensor, task_id: int | None = None) -> Tensor:
        """Forward pass through joint system with plastic state modulation.

        For FastWeightPlasticity, modulates the last hidden layer with fast weights.
        Returns full 10-class logits.
        """
        # Check if we have plastic state and fast weight plasticity
        plasticity = self.plasticity
        has_fast_weights = (
            self._psi is not None
            and "fast_weights" in self._psi
            and getattr(plasticity, "fast_weight_dim", None) is not None
        )

        if not has_fast_weights:
            return self._joint_forward(x)

        # Get intermediate activations from geometry
        substrate = self.substrate
        geometry = self.geometry
        # Both are non-None when has_fast_weights is True (checked above)
        assert substrate is not None and geometry is not None
        acts = geometry.forward_with_intermediates(x, substrate)  # type: ignore[attr-defined]
        # acts: [input, hidden1, hidden2, ..., output]  # ruff: ignore[commented-out-code]
        # forward_with_intermediates returns list[Tensor] per Geometry protocol
        assert acts is not None and isinstance(acts, list)

        # Modulate last hidden layer with fast weights
        # Last hidden is acts[-2] (before output layer)
        if len(acts) >= 2:
            # acts is list[Tensor] | None; assert above guarantees non-None at runtime
            # Pyright doesn't narrow across calls; inline with explicit check
            if isinstance(acts, list):
                last_hidden = acts[-2]
            else:
                last_hidden = x.new_empty(x.shape[0], 0)  # unreachable
            # has_fast_weights guarantees _psi is not None and has "fast_weights"
            assert self._psi is not None
            fast_weights = self._psi["fast_weights"]  # [batch, fast_weight_dim]

            # Handle batch size mismatch - resize to current batch
            batch_size = x.shape[0]
            if fast_weights.shape[0] != batch_size:
                if fast_weights.shape[0] == 1:
                    fast_weights = fast_weights.expand(batch_size, -1)
                elif fast_weights.shape[0] > batch_size:
                    fast_weights = fast_weights[:batch_size]
                else:
                    # Cannot expand smaller batch to larger - fallback to standard forward
                    return self._joint_forward(x)

            # Project fast weights to hidden_dim and add
            # Need a projection layer - create if not exists
            if not hasattr(self, "_fast_weight_proj"):
                hidden_dim = last_hidden.shape[-1]
                # plasticity is non-None when has_fast_weights is True
                assert plasticity is not None
                fast_weight_dim = getattr(plasticity, "fast_weight_dim", None)
                assert fast_weight_dim is not None
                self._fast_weight_proj = nn.Linear(
                    fast_weight_dim, hidden_dim, bias=False
                ).to(x.device)
                # Initialize with small weights
                nn.init.normal_(self._fast_weight_proj.weight, std=0.01)

            modulation = self._fast_weight_proj(fast_weights)
            modulated_hidden = last_hidden + modulation

            # Apply output layer (last layer in geometry)
            # The output layer is the last Linear layer in geometry._layers
            output_layer = None
            # _layers is not in the Geometry protocol; FeedforwardGeometry exposes it.
            layers = getattr(geometry, "_layers", None)
            if layers is not None:
                for layer in reversed(layers):
                    if isinstance(layer, nn.Linear):
                        output_layer = layer
                        break

            if output_layer is not None:
                logits = output_layer(modulated_hidden)
                return logits

        # Fallback to standard forward
        return self._joint_forward(x)

    def _joint_forward(self, x: Tensor) -> Tensor:
        """Standard forward through joint system."""
        from computronium.core.pipeline import run_forward

        # run_forward requires all components; they are provided by from_joint_system
        assert self.substrate is not None
        assert self.geometry is not None
        assert self.dynamics is not None
        return run_forward(self.substrate, self.geometry, self.dynamics, x)

    def train_step(
        self, x: Tensor, y: Tensor, task_id: int | None = None
    ) -> dict[str, float]:
        """Training step using joint system's pipeline with task-masked loss and plasticity stepping."""
        task_id = task_id if task_id is not None else self.current_task
        from computronium.core.continual.training import run_continual_train_step

        metrics, self._psi = run_continual_train_step(
            self, x, y, task_id, self._psi, self.classes_per_task
        )
        return metrics

    def set_task(self, task_id: int) -> None:
        self.current_task = task_id

    def reset_plastic_state(self) -> None:
        """Reset plastic state (e.g., at task boundary for new episode)."""
        self._psi = None


__all__ = ["ContinualJointSystem"]
