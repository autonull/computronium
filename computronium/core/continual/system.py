"""ContinualJointSystem: Joint system adapted for continual learning."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from torch import Tensor, nn

from computronium.core.joint.context import build_system_context

if TYPE_CHECKING:
    from types import SimpleNamespace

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

        # Backward compat: if first arg is a joint_system object, extract components.
        # hasattr doesn't narrow for pyright; ignore the attr access on the union.
        if (
            geometry is None
            and substrate is not None
            and hasattr(substrate, "substrate")
        ):  # type: ignore[attr-defined]
            joint_system = cast("SimpleNamespace", substrate)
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
        if geometry is None:
            raise RuntimeError("Cannot copy: geometry is None")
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
        if self.geometry is None:
            raise RuntimeError("geometry must be set")
        if self.substrate is None:
            raise RuntimeError("substrate must be set")
        if self.dynamics is None:
            raise RuntimeError("dynamics must be set")
        if self.credit is None:
            raise RuntimeError("credit must be set")
        if self.update is None:
            raise RuntimeError("update must be set")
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

        return self._forward_with_fast_weights(x, plasticity)

    def _forward_with_fast_weights(self, x: Tensor, plasticity) -> Tensor:
        """Forward pass when fast weights are available."""
        substrate = self.substrate
        geometry = self.geometry
        if substrate is None or geometry is None:
            raise RuntimeError(
                "substrate and geometry must be set when has_fast_weights is True"
            )

        acts = geometry.forward_with_intermediates(x, substrate)  # type: ignore[attr-defined]
        if acts is None or not isinstance(acts, list):
            raise RuntimeError(
                "Expected list of activations from forward_with_intermediates"
            )

        if len(acts) < 2:
            return self._joint_forward(x)

        last_hidden = acts[-2]
        if self._psi is None:
            raise RuntimeError("Expected _psi to be set when has_fast_weights is True")
        fast_weights = self._psi["fast_weights"]  # [batch, fast_weight_dim]

        # Handle batch size mismatch - resize to current batch
        batch_size = x.shape[0]
        if fast_weights.shape[0] != batch_size:
            if fast_weights.shape[0] == 1:
                fast_weights = fast_weights.expand(batch_size, -1)
            elif fast_weights.shape[0] > batch_size:
                fast_weights = fast_weights[:batch_size]
            else:
                return self._joint_forward(x)

        # Project fast weights to hidden_dim and add
        if not hasattr(self, "_fast_weight_proj"):
            self._init_fast_weight_proj(last_hidden, plasticity)

        modulation = self._fast_weight_proj(fast_weights)
        modulated_hidden = last_hidden + modulation

        # Apply output layer (last layer in geometry)
        output_layer = self._get_output_layer(geometry)
        if output_layer is not None:
            return output_layer(modulated_hidden)

        return self._joint_forward(x)

    def _init_fast_weight_proj(self, last_hidden: Tensor, plasticity) -> None:
        """Initialize fast weight projection layer."""
        hidden_dim = last_hidden.shape[-1]
        if plasticity is None:
            raise RuntimeError(
                "Expected plasticity to be set when has_fast_weights is True"
            )
        fast_weight_dim = getattr(plasticity, "fast_weight_dim", None)
        if fast_weight_dim is None:
            raise RuntimeError("Expected plasticity.fast_weight_dim to be set")
        self._fast_weight_proj = nn.Linear(fast_weight_dim, hidden_dim, bias=False).to(
            last_hidden.device
        )
        nn.init.normal_(self._fast_weight_proj.weight, std=0.01)

    def _get_output_layer(self, geometry) -> nn.Linear | None:
        """Get the output Linear layer from geometry."""
        layers = getattr(geometry, "_layers", None)
        if layers is not None:
            for layer in reversed(layers):
                if isinstance(layer, nn.Linear):
                    return layer
        return None

    def _joint_forward(self, x: Tensor) -> Tensor:
        """Standard forward through joint system."""
        from computronium.core.pipeline import run_forward

        # run_forward requires all components; they are provided by from_joint_system
        if self.substrate is None:
            raise RuntimeError("substrate must be set")
        if self.geometry is None:
            raise RuntimeError("geometry must be set")
        if self.dynamics is None:
            raise RuntimeError("dynamics must be set")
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
