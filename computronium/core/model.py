"""
Bio-Plausible Model Base Class.

Extracted from ``zoo/base.py`` so that ``equitile/`` can depend on
``core/`` instead of ``zoo/``.
"""

from abc import ABC
from typing import TYPE_CHECKING

import torch
from torch import nn

from computronium.core.checkpoint_mixin import CheckpointMixin
from computronium.core.losses import compute_accuracy
from computronium.core.spectral_mixin import SpectralMixin
from computronium.core.training_mixin import TrainingMixin

if TYPE_CHECKING:
    from computronium.config.experiment import ModelConfig

__all__ = [
    "BioModel",
]


class BioModel(nn.Module, ABC, TrainingMixin, SpectralMixin, CheckpointMixin):
    """
    Abstract base class for all bio-plausible models/algorithms.

    Unifies:
    - NEBCBase (Spectral Norm, Lipschitz) via SpectralMixin
    - BaseAlgorithm (train_step, config) via TrainingMixin
    - Checkpointing via CheckpointMixin
    """

    algorithm_name: str = "BioModel"

    # Default activation for _get_activation; subclasses can override.
    default_activation: str = "relu"

    # Capability declaration for Registry (REFACTOR3 §4).
    provides: list[str] = ["transition_graph", "standard_autograd"]  # ruff: ignore[mutable-class-default]

    def __init__(
        self,
        config: ModelConfig,
    ):
        super().__init__()

        self.config = config

        # Shortcuts for convenience
        self.input_dim = self.config.input_dim
        self.output_dim = self.config.output_dim
        self.hidden_dim = self.config.hidden_dims[0] if self.config.hidden_dims else 0
        self.use_spectral_norm = self.config.use_spectral_norm
        self.max_steps = self.config.max_steps
        self.learning_rate = self.config.learning_rate
        self.beta = self.config.beta
        self.lipschitz_mode = self.config.lipschitz_mode
        self.spectral_norm_power_iterations = getattr(
            self.config,
            "spectral_norm_power_iterations",
            5,
        )

        # Helper for activation
        self.activation = self._get_activation(self.config.activation)

        # TrainingMixin expects _step_count
        self._step_count = 0

        # NEBCBase compatibility: Check for _build_layers hook
        if hasattr(self, "_build_layers"):
            self._build_layers()  # type: ignore[misc]

    def _get_activation(self, name: str) -> nn.Module:
        from computronium.core.utils.activations import get_activation

        return get_activation(name, default=self.default_activation)

    def train(self, mode: bool = True):
        """Override train to clear caches."""
        # Call SpectralMixin.train() which calls super().train()
        super().train(mode)
        return self

    def _forward_train(
        self, x: torch.Tensor, y: torch.Tensor
    ) -> tuple[torch.Tensor, dict]:
        """Single training forward pass.

        Returns:
            (logits, aux_dict) where aux_dict contains additional metrics
            to include in the train_step return value.

        Override this for models that follow the standard TrainingMixin protocol.
        Models with custom train_step (e.g. EquiTile, EqPropModel) can override
        train_step directly instead.
        """
        raise NotImplementedError(
            f"{type(self).__name__} must implement _forward_train or override train_step"
        )

    def compute_loss(self, logits: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
        """Compute loss from logits and targets. Override for custom losses."""
        return torch.nn.functional.cross_entropy(logits, y)

    def compute_metrics(self, logits: torch.Tensor, y: torch.Tensor) -> float:
        """Compute accuracy from logits and targets."""
        return compute_accuracy(logits, y)

    def train_step(self, x: torch.Tensor, y: torch.Tensor) -> dict[str, float]:
        """Execute one training step using TrainingMixin protocol."""
        return super().train_step(x, y)

    @classmethod
    def create_pair(
        cls, input_dim: int, hidden_dim: int, output_dim: int, **kwargs
    ) -> tuple[BioModel, BioModel]:
        """Create a pair of models: with and without spectral norm (for ablation)."""
        from computronium.config.experiment import ModelConfig

        base_config = ModelConfig(
            name=kwargs.pop("name", cls.__name__),
            model_type=kwargs.pop("model_type", "mlp"),
            input_dim=input_dim,
            output_dim=output_dim,
            hidden_dims=(hidden_dim,),
            num_layers=kwargs.pop("num_layers", 2),
            learning_rate=kwargs.pop("learning_rate", 0.01),
            beta=kwargs.pop("beta", 0.5),
            max_steps=kwargs.pop("max_steps", 100),
            convergence_threshold=kwargs.pop("convergence_threshold", 1e-4),
            convergence_start=kwargs.pop("convergence_start", 5),
            use_spectral_norm=True,
            spectral_norm_power_iterations=kwargs.pop(
                "spectral_norm_power_iterations", 5
            ),
            activation=kwargs.pop("activation", "relu"),
            lipschitz_mode=kwargs.pop("lipschitz_mode", "power_iteration"),
            output_scaling_mode=kwargs.pop("output_scaling_mode", "uniform"),
            dropout=kwargs.pop("dropout", 0.0),
            neurons_per_tile=kwargs.pop("neurons_per_tile", 32),
            tiles_per_layer=kwargs.pop("tiles_per_layer", 4),
            algorithm=kwargs.pop("algorithm", "ep"),
            mode=kwargs.pop("mode", "ep"),
            inference_steps=kwargs.pop("inference_steps", 30),
            step_size=kwargs.pop("step_size", 0.1),
            input_channels=kwargs.pop("input_channels", 1),
            input_size=kwargs.pop("input_size", 28),
            conv_channels=kwargs.pop("conv_channels", (32, 64)),
            kernel_sizes=kwargs.pop("kernel_sizes", (3, 3)),
            use_pooling=kwargs.pop("use_pooling", False),
            pooling_size=kwargs.pop("pooling_size", 2),
            attention_heads=kwargs.pop("attention_heads", 8),
            use_positional_encoding=kwargs.pop("use_positional_encoding", True),
            use_temporal_attention=kwargs.pop("use_temporal_attention", False),
            seq_len=kwargs.pop("seq_len", 128),
            hidden_dim=hidden_dim,
            **kwargs,
        )

        with_sn = cls(base_config)
        without_sn_config = ModelConfig(**{
            **base_config.__dict__,
            "use_spectral_norm": False,
        })
        without_sn = cls(without_sn_config)
        return with_sn, without_sn

    # ------------------------------------------------------------------
    # TransitionGraph protocol (REFACTOR3 §1)
    # ------------------------------------------------------------------
    def transition_modules(self) -> list[nn.Module]:
        """Modules called in order during one forward step.

        Auto-discovers from common patterns:
        ``self.layers: nn.ModuleList`` or ``self.forward_layers: nn.ModuleList``.

        Subclasses with non-standard structure (e.g. ``LoopedMLP``,
        ``HomeostaticEqProp``, ``NeuralCube``) MUST override this method.
        """
        layers = getattr(self, "layers", None)
        if isinstance(layers, nn.ModuleList):
            return list(layers)
        forward_layers = getattr(self, "forward_layers", None)
        if isinstance(forward_layers, nn.ModuleList):
            return list(forward_layers)

        raise NotImplementedError(
            f"{type(self).__name__} has no transition_modules(). "
            "Define `self.layers: nn.ModuleList[nn.Module]` or implement "
            "transition_modules()."
        )

    def initial_state(self, x: torch.Tensor) -> torch.Tensor:
        """Default: use the input as the initial state."""
        return x

    def readout(self, final_state: torch.Tensor) -> torch.Tensor:
        """Default: return the final state as the output."""
        return final_state

    def num_settling_steps(self) -> int:
        """Default: 1 (feedforward). Override for settling-based models."""
        return 1
