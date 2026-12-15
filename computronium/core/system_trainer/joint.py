"""Factory functions for composing 6-D JointSystems from configurations."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Self

import torch
from torch import Tensor, nn

from computronium.core.joint.context import build_system_context
from computronium.core.joint.transition import NullPlasticity, PlasticityConfig
from computronium.core.plasticity import (
    NullPlasticity as _NullPlasticity,
)
from computronium.core.utils.device import get_device
from computronium.ontology import (
    CreditAssignment,
    CreditAssignmentConfig,
    DigitalSubstrate,
    EnergyMinimizationDynamics,
    EuclideanUpdate,
    Geometry,
    GeometryConfig,
    ParameterUpdate,
    ParameterUpdateConfig,
    PlasticityPrimitive,
    StateDynamics,
    StateDynamicsConfig,
    Substrate,
    SubstrateConfig,
    System,
    ThermodynamicContrast,
    dynamics_from_config,
    geometry_from_config,
    substrate_from_config,
    update_from_config,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from computronium.acceleration.kernel_backend import KernelBackend
    from computronium.core.system_trainer.protocol import JointSystem
    from computronium.state.context import SystemContext

# Type variables for the 6-D composition (Substrate, Geometry, Dynamics,
# Plasticity, Credit, Update) - defined at module level to avoid shadowing.
type SubstrateT = Substrate
type GeometryT = Geometry
type DynamicsT = StateDynamics
type PlasticityT = PlasticityPrimitive
type CreditT = CreditAssignment
type UpdateT = ParameterUpdate


def _credit_from_config(config: CreditAssignmentConfig):
    """Instantiate the credit implementation named by ``config.credit_type``."""
    from computronium.core.system_trainer.spec import (
        _credit_from_config as _spec_credit_from_config,
    )

    return _spec_credit_from_config(config)


def compose_joint_system(  # ruff: ignore[complex-structure]
    substrate: SubstrateT,
    geometry: GeometryT,
    dynamics: DynamicsT,
    plasticity: PlasticityT,
    credit: CreditT,
    update: UpdateT,
    *,
    device: str | torch.device | None = None,
    loss_fn: Callable[[Tensor, Tensor], Tensor] | None = None,
) -> JointSystem[SubstrateT, GeometryT, DynamicsT, PlasticityT, CreditT, UpdateT]:
    """Compose a JointSystem from six orthogonal components.

    Args:
        device: Optional target device; parameters are placed on it at
            construction (``None`` keeps components where they were built).

    This is the primary factory function for creating computronium joint systems
    from the 6-D ontology primitives (S ⊗ G ⊗ D ⊗ M ⊗ C ⊗ U).

    This is the primary factory function for creating computronium joint systems
    from the 6-D ontology primitives (S ⊗ G ⊗ D ⊗ M ⊗ C ⊗ U).

    The 6-D composition enables combining plasticity mechanisms with any
    credit assignment and update rule, allowing novel architectures like:

    Example 1 - Routing + EqProp (meta-learning credit assignment):
        joint = compose_joint_system(
            substrate=DigitalSubstrate(),
            geometry=RecurrentGeometry(GeometryConfig.recurrent(
                input_dim=784, output_dim=10, hidden_dims=(512, 512, 512)
            ), hidden_dim=512),
            dynamics=EnergyMinimizationDynamics(StateDynamicsConfig.energy_minimization(
                max_steps=20, beta=0.1
            )),
            plasticity=RoutingPlasticity(gate_dim=64, decay=0.99),
            credit=ThermodynamicContrast(CreditAssignmentConfig.thermodynamic_contrast(beta=0.1)),
            update=EuclideanUpdate(ParameterUpdateConfig.euclidean(step_size=0.001)),
        )

    Example 2 - Fast Weights + Backprop (working memory + gradient descent):
        joint = compose_joint_system(
            substrate=DigitalSubstrate(),
            geometry=FeedforwardGeometry(GeometryConfig.feedforward(
                input_dim=784, output_dim=10, hidden_dims=(256, 128)
            )),
            dynamics=InstantaneousDynamics(StateDynamicsConfig.instantaneous()),
            plasticity=FastWeightPlasticity(fast_weight_dim=512, decay=0.9),
            credit=BackpropCredit(CreditAssignmentConfig.gradient()),
            update=EuclideanUpdate(ParameterUpdateConfig.euclidean(step_size=0.001)),
        )

    Example 3 - Rule State Plasticity for Hebbian meta-learning (Z3 benchmark):
        joint = compose_joint_system(
            substrate=DigitalSubstrate(),
            geometry=FeedforwardGeometry(GeometryConfig.feedforward(
                input_dim=64, output_dim=2, hidden_dims=(128,)
            )),
            dynamics=InstantaneousDynamics(StateDynamicsConfig.instantaneous()),
            plasticity=RuleStatePlasticity(num_operators=8, operator_dim=64),
            credit=LocalGoodnessCredit(CreditAssignmentConfig.local_goodness()),
            update=EuclideanUpdate(ParameterUpdateConfig.euclidean(step_size=0.01)),
        )
        # Freeze theta for Z3 evaluation: joint.plasticity.freeze_theta()

    Args:
        substrate: Physical substrate (digital, analog, memristive, etc.)
        geometry: Network topology and connectivity
        dynamics: State evolution dynamics (settling, spiking, etc.)
        plasticity: Plasticity mechanism (routing, fast weights, rule state, etc.)
        credit: Credit assignment method (thermodynamic contrast, backprop, FA, etc.)
        update: Parameter update rule (SGD, Adam, Muon, spectral, etc.)

    Returns:
        A composed 6-D JointSystem ready for training via train_step().
    """

    @dataclasses.dataclass(frozen=True, slots=True)
    class _JointSystem:
        substrate: SubstrateT
        geometry: GeometryT
        dynamics: DynamicsT
        plasticity: PlasticityT
        credit: CreditT
        update: UpdateT
        _kernel_backend: KernelBackend | None = None
        _training: bool = True
        # The task's declared loss; ``None`` means the pipeline's CE fallback.
        loss_fn: Callable[[Tensor, Tensor], Tensor] | None = None

        def train_step(self, x: Tensor, y: Tensor, **graph_kwargs) -> dict[str, float]:
            """Execute one training step through the family-neutral pipeline."""
            if self._kernel_backend is not None:
                return self._kernel_backend.train_step(x, y, **graph_kwargs)
            # Initialize ψ for this episode
            psi = self.plasticity.initial_psi(self.context, batch_size=x.shape[0])
            from computronium.core.pipeline import run_train_step

            return run_train_step(
                self.substrate,
                self.geometry,
                self.dynamics,
                self.credit,
                self.update,
                x,
                y,
                plasticity=self.plasticity,
                psi=psi,
                context=self.context,
                loss_fn=self.loss_fn,
                **graph_kwargs,
            )

        @property
        def device(self) -> torch.device:
            """Device of the learnable parameters (CPU when unparameterized)."""
            for param in self.geometry.params.values():
                return param.device
            return torch.device("cpu")

        def to(self, device: torch.device | str) -> _JointSystem:
            """Move every component that owns tensors to ``device``.

            Not just geometry/plasticity: dynamics and credit implementations can
            hold tensors built at construction on CPU, which then meet CUDA
            activations (``cuda:0`` vs ``cpu`` cat) during settle or credit.
            """
            target = get_device(device)
            geometry = self.geometry
            if isinstance(geometry, nn.Module):
                geometry.to(target)
            for component in (self.dynamics, self.plasticity, self.credit, self.update):
                mover = getattr(component, "to", None)
                if callable(mover):
                    mover(target)
            self.substrate.config = dataclasses.replace(
                self.substrate.config, device=str(target)
            )
            return self

        def forward(self, x: Tensor, *args, **kwargs) -> Tensor:
            from computronium.core.pipeline import run_forward

            return run_forward(
                self.substrate, self.geometry, self.dynamics, x, *args, **kwargs
            )

        def __call__(self, x: Tensor, *args, **kwargs) -> Tensor:
            return self.forward(x, *args, **kwargs)

        def detach_state(self) -> None:
            """Truncate the graph the geometry's buffers carry between steps."""
            from computronium.ontology.system import detach_geometry_state

            detach_geometry_state(self.geometry)

        @property
        def training(self) -> bool:
            """PyTorch compatibility: training mode flag."""
            return getattr(self, "_training", True)

        def train(self, mode: bool = True) -> _JointSystem:
            """Set training mode. Compatibility with PyTorch nn.Module interface."""
            object.__setattr__(self, "_training", mode)
            return self

        def eval(self) -> _JointSystem:
            """Set evaluation mode. Compatibility with PyTorch nn.Module interface."""
            object.__setattr__(self, "_training", False)
            return self

        def attach_kernel_backend(self, backend: KernelBackend) -> None:
            """Attach a kernel backend for accelerated training.

            The 6-D counterpart of ``System.attach_kernel_backend``. The dataclass
            is frozen, so the field is set through ``object.__setattr__`` for the
            same reason the 5-D factory's mutable dataclass can assign directly.
            """
            backend.bind_system(self)  # type: ignore[arg-type]
            object.__setattr__(self, "_kernel_backend", backend)

        def detach_kernel_backend(self) -> None:
            """Drop the attached rung; ``train_step`` returns to the reference."""
            object.__setattr__(self, "_kernel_backend", None)

        def _make_context(self) -> SystemContext:
            """Create SystemContext from this joint system."""
            return build_system_context(
                geometry=self.geometry,
                substrate=self.substrate,
                dynamics=self.dynamics,
                credit=self.credit,
                update=self.update,
                plasticity=self.plasticity,
            )

        @property
        def context(self) -> SystemContext:
            """SystemContext bound to the current θ and component configs."""
            return self._make_context()

        def to_spec(self) -> dict[str, object]:
            """Serialize the JointSystem to a specification dictionary."""
            geometry_dict = dataclasses.asdict(self.geometry.config)
            recurrent_weight = getattr(self.geometry, "_recurrent_weight", None)
            if recurrent_weight is not None:
                geometry_dict["recurrent_weight"] = recurrent_weight.tolist()

            geometry_params = {}
            for name, param in self.geometry.params.items():
                geometry_params[name] = param.tolist()
            geometry_dict["params"] = geometry_params

            return {
                "schema_version": "2.0",  # 6-D schema
                "substrate": dataclasses.asdict(self.substrate.config),
                "geometry": geometry_dict,
                "dynamics": dataclasses.asdict(self.dynamics.config),
                "plasticity": dataclasses.asdict(
                    getattr(self.plasticity, "config", PlasticityConfig.null())
                ),
                "credit": dataclasses.asdict(self.credit.config),
                "update": dataclasses.asdict(self.update.config),
            }

        @classmethod
        def from_spec(cls, spec: dict) -> JointSystem:
            """Reconstruct a JointSystem from a specification dictionary."""
            return _joint_from_spec(spec)

    # Check if plasticity is NullPlasticity (or equivalent)
    if isinstance(plasticity, (_NullPlasticity, NullPlasticity)):
        # For NullPlasticity, we can just use the 5-D system
        from computronium.core.system_trainer.factory import compose_system

        base_system = compose_system(
            substrate, geometry, dynamics, credit, update, loss_fn=loss_fn
        )
        if device is not None:
            base_system.to(device)  # type: ignore[attr-defined]  # type: ignore[attr-defined]

        # Wrap with a null plasticity interface
        class _NullJointSystem:
            def __init__(
                self,
                system: System[SubstrateT, GeometryT, DynamicsT, CreditT, UpdateT],
            ):
                self._system = system
                self.substrate = system.substrate
                self.geometry = system.geometry
                self.dynamics = system.dynamics
                self.credit = system.credit
                self.update = system.update
                self.plasticity = NullPlasticity()
                self.loss_fn = system.loss_fn
                self._kernel_backend = None

            def attach_kernel_backend(self, backend) -> None:
                """Bind the arm to this wrapper, the system the caller holds.

                The 5-D inner system also accepts an attach; this wrapper is the
                object every caller sees, so it is the one whose arm decides the
                step and whose ``_kernel_backend`` reports the rung.
                """
                backend.bind_system(self)
                self._kernel_backend = backend

            def detach_kernel_backend(self) -> None:
                """Drop the attached rung; ``train_step`` returns to the reference."""
                self._kernel_backend = None

            def train_step(
                self, x: Tensor, y: Tensor, **graph_kwargs
            ) -> dict[str, float]:
                if self._kernel_backend is not None:
                    return self._kernel_backend.train_step(x, y, **graph_kwargs)
                return self._system.train_step(x, y, **graph_kwargs)  # type: ignore[attr-defined]

            def forward(self, x: Tensor, *args, **kwargs) -> Tensor:
                return self._system.forward(x, *args, **kwargs)  # type: ignore[attr-defined]

            def __call__(self, x: Tensor, *args, **kwargs) -> Tensor:
                return self.forward(x, *args, **kwargs)

            @property
            def device(self) -> torch.device:
                """Device of the learnable parameters."""
                return self._system.device  # type: ignore[attr-defined]

            def to(self, device: torch.device | str) -> Self:
                """Move learnable parameters to ``device``."""
                self._system.to(device)  # type: ignore[attr-defined]
                return self

            @property
            def context(self) -> SystemContext:
                """SystemContext bound to the current θ and component configs."""
                return self._make_context()

            def _make_context(self) -> SystemContext:
                from computronium.core.joint.transition import PlasticityConfig
                from computronium.state import (
                    StateRegistry,
                    StateVariable,
                    SystemContext,
                )

                # Build registry from all components
                registry = StateRegistry()

                # Register persistent parameters (theta)
                for name, param in self.geometry.params.items():
                    registry.register(
                        StateVariable(
                            name=name,
                            persistent=True,
                            fast_plastic=False,
                            consolidatable=False,
                        )
                    )

                # Build configs from components
                substrate_config = self.substrate.config
                geometry_config = self.geometry.config
                dynamics_config = self.dynamics.config
                credit_config = self.credit.config
                update_config = self.update.config
                plasticity_config = PlasticityConfig.null()

                return SystemContext(
                    theta=self.geometry.params,
                    geometry=self.geometry,
                    substrate=self.substrate,
                    substrate_config=substrate_config,
                    geometry_config=geometry_config,
                    dynamics_config=dynamics_config,
                    credit_config=credit_config,
                    update_config=update_config,
                    plasticity_config=plasticity_config,
                    registry=registry,
                )

            def to_spec(self) -> dict[str, object]:
                spec = base_system.to_spec()
                spec["plasticity"] = dataclasses.asdict(PlasticityConfig.null())
                spec["schema_version"] = "2.0"
                return spec

            @classmethod
            def from_spec(cls, spec: dict) -> JointSystem:
                return _joint_from_spec(spec)

        return _NullJointSystem(base_system)  # type: ignore[return-value]

    joint = _JointSystem(
        substrate=substrate,
        geometry=geometry,
        dynamics=dynamics,
        plasticity=plasticity,
        credit=credit,
        update=update,
        loss_fn=loss_fn,
    )
    if device is not None:
        joint.to(device)
    return joint  # type: ignore[return-value]


def _joint_from_spec(spec: dict) -> JointSystem:
    """Reconstruct a JointSystem from a ``to_spec`` payload (both wrappers)."""
    from computronium.core.system_trainer.factory import (
        _geometry_spec_parts,
        _restore_geometry_params,
    )
    from computronium.core.system_trainer.joint import compose_joint_system_from_configs

    geometry_cfg, serialized_params = _geometry_spec_parts(dict(spec["geometry"]))
    joint = compose_joint_system_from_configs(
        SubstrateConfig(**spec["substrate"]),
        geometry_cfg,
        StateDynamicsConfig(**spec["dynamics"]),
        PlasticityConfig(
            **spec.get("plasticity", dataclasses.asdict(PlasticityConfig.null()))
        ),
        CreditAssignmentConfig(**spec["credit"]),
        ParameterUpdateConfig(**spec["update"]),
    )
    _restore_geometry_params(joint.geometry, serialized_params)
    return joint


def compose_joint_system_from_configs(  # ruff: ignore[complex-structure]
    substrate: SubstrateConfig,
    geometry: GeometryConfig,
    dynamics: StateDynamicsConfig,
    plasticity: PlasticityConfig,
    credit: CreditAssignmentConfig,
    update: ParameterUpdateConfig,
    *,
    device: str | torch.device | None = None,
    validate: bool = False,
    loss_fn: Callable[[Tensor, Tensor], Tensor] | None = None,
) -> JointSystem[
    Substrate,
    Geometry,
    StateDynamics,
    PlasticityPrimitive,
    CreditAssignment,
    ParameterUpdate,
]:
    """Compose a JointSystem from six configuration objects.

    Args:
        device: Optional target device; parameters are placed on it at
            construction (``None`` keeps components where they were built).
        validate: If True, run cross-axis validation via ``SystemConfig.validate()``
            before composing the system. Default False for backward compatibility
            with existing code that bypasses validation.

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
    # Optional cross-axis validation
    if validate:
        from computronium.ontology.system import SystemConfig

        sys_config = SystemConfig(
            substrate=substrate,
            geometry=geometry,
            dynamics=dynamics,
            credit=credit,
            update=update,
            plasticity=plasticity,
        )
        sys_config.validate()

    # Instantiate substrate from config (class named by the explicit type tag)
    substrate_instance = substrate_from_config(substrate)

    # Instantiate geometry from config
    geometry_instance = geometry_from_config(geometry)

    # Instantiate dynamics from config via the registry — unknown values raise
    # (a silent fallback here once ran "diffusion" coordinates as Instantaneous).
    # The registry is the single source of truth: every declared dynamics_type
    # (including pc_alm, lazy, error_predictive_coding) composes here.
    dynamics_instance = dynamics_from_config(dynamics)

    # Instantiate credit from config
    credit_instance = _credit_from_config(credit)

    # Instantiate update from config — unknown values raise (no silent
    # Euclidean fallback: a typo'd update_type must not masquerade as SGD).
    update_instance = update_from_config(update)

    # Instantiate plasticity from config — unknown values raise (no silent
    # Null fallback: null plasticity must be declared, not defaulted).
    from computronium.core.plasticity import plasticity_from_config

    plasticity_instance = plasticity_from_config(plasticity)

    return compose_joint_system(
        substrate_instance,
        geometry_instance,
        dynamics_instance,
        plasticity_instance,
        credit_instance,
        update_instance,
        device=device,
        loss_fn=loss_fn,
    )


# Convenience factory for common joint compositions
def create_routing_eqprop_system(
    input_dim: int,
    hidden_dim: int,
    output_dim: int,
    num_layers: int = 1,
    beta: float = 0.5,
    settle_steps: int = 30,
    lr: float = 0.01,
    gate_dim: int = 64,
    gate_init_scale: float = 0.1,
) -> JointSystem:
    """Create an EqProp system with RoutingPlasticity (6-D coordinate)."""
    from computronium.core.plasticity import RoutingPlasticity
    from computronium.ontology import (
        CreditAssignmentConfig,
        GeometryConfig,
        ParameterUpdateConfig,
        RecurrentGeometry,
        StateDynamicsConfig,
        SubstrateConfig,
    )

    substrate = DigitalSubstrate(
        SubstrateConfig(
            precision="float32",
            noise_level=0.0,
            weight_bounds=None,
            sparsity=0.0,
            device="cpu",
        )
    )

    dims = [hidden_dim] * max(num_layers, 1)
    geometry_cfg = GeometryConfig.recurrent(
        input_dim=input_dim,
        output_dim=output_dim,
        hidden_dims=tuple(dims),
        init_scale=0.1,
    )
    geometry = RecurrentGeometry(geometry_cfg, hidden_dim=hidden_dim)

    dynamics = EnergyMinimizationDynamics(
        StateDynamicsConfig.energy_minimization(
            max_steps=settle_steps,
            convergence_threshold=1e-4,
            convergence_start=5,
            step_size=0.1,
            beta=beta,
            track_free_energy_per_iter=False,
        )
    )

    credit = ThermodynamicContrast(
        CreditAssignmentConfig(
            credit_type="thermodynamic_contrast",
            beta=beta,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
        )
    )

    update = EuclideanUpdate(
        ParameterUpdateConfig(
            update_type="euclidean",
            step_size=lr,
            momentum=0.9,
            ortho_steps=0,
            spectral_norm=1.0,
            fisher_damping=1e-3,
            ewc_lambda=1000.0,
        )
    )

    plasticity = RoutingPlasticity(
        gate_dim=gate_dim,
        temperature=1.0,
        decay=0.99,
        learning_rate=0.01,
    )

    return compose_joint_system(
        substrate, geometry, dynamics, plasticity, credit, update
    )


def create_fast_weight_eqprop_system(
    input_dim: int,
    hidden_dim: int,
    output_dim: int,
    num_layers: int = 1,
    beta: float = 0.5,
    settle_steps: int = 30,
    lr: float = 0.01,
    fast_weight_dim: int = 512,
) -> JointSystem:
    """Create an EqProp system with FastWeightPlasticity (6-D coordinate)."""
    from computronium.core.plasticity import (
        FastWeightPlasticity,
    )
    from computronium.ontology import (
        CreditAssignmentConfig,
        GeometryConfig,
        ParameterUpdateConfig,
        RecurrentGeometry,
        StateDynamicsConfig,
        SubstrateConfig,
    )

    substrate = DigitalSubstrate(
        SubstrateConfig(
            precision="float32",
            noise_level=0.0,
            weight_bounds=None,
            sparsity=0.0,
            device="cpu",
        )
    )

    dims = [hidden_dim] * max(num_layers, 1)
    geometry_cfg = GeometryConfig.recurrent(
        input_dim=input_dim,
        output_dim=output_dim,
        hidden_dims=tuple(dims),
        init_scale=0.1,
    )
    geometry = RecurrentGeometry(geometry_cfg, hidden_dim=hidden_dim)

    dynamics = EnergyMinimizationDynamics(
        StateDynamicsConfig.energy_minimization(
            max_steps=settle_steps,
            convergence_threshold=1e-4,
            convergence_start=5,
            step_size=0.1,
            beta=beta,
            track_free_energy_per_iter=False,
        )
    )

    credit = ThermodynamicContrast(
        CreditAssignmentConfig(
            credit_type="thermodynamic_contrast",
            beta=beta,
            feedback_matrix=None,
            local_objective="ff",
            orthogonal_init=False,
            feedback_scale=0.01,
        )
    )

    update = EuclideanUpdate(
        ParameterUpdateConfig(
            update_type="euclidean",
            step_size=lr,
            momentum=0.9,
            ortho_steps=0,
            spectral_norm=1.0,
            fisher_damping=1e-3,
            ewc_lambda=1000.0,
        )
    )

    plasticity = FastWeightPlasticity(
        fast_weight_dim=fast_weight_dim,
        decay=0.99,
        learning_rate=0.1,
    )

    return compose_joint_system(
        substrate, geometry, dynamics, plasticity, credit, update
    )


__all__ = [
    "compose_joint_system",
    "compose_joint_system_from_configs",
    "create_fast_weight_eqprop_system",
    "create_routing_eqprop_system",
]
