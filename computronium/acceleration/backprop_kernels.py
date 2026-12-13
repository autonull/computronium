"""Backprop Baseline Kernel Backend.

Fused BPTT kernel for the standard autograd family. Unlike the other
bio-plausible backends this is the *reference* the parity gates compare
against — it computes exact backpropagation gradients through the layer
stack (manual chain rule, no autograd graph) so a fused/settled kernel can be
verified to match within tolerance.

Memory complexity is O(L) because backprop stores an activation per layer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch
from torch import Tensor

from computronium.acceleration.activations import (
    activation_derivative,
    activation_from_name,
)
from computronium.acceleration.contrastive_primitives import batched_outer_product
from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelConfig,
    LinearView,
    LocalityLevel,
    linear_views,
)
from computronium.core.losses import one_hot_like

if TYPE_CHECKING:
    from computronium.ontology import System


class BackpropKernelBackend:
    """Fused backpropagation kernel backend (BPTT/reference baseline).

    Implements an explicit forward/backward chain-rule pass over a stack of
    ``nn.Linear`` layers. The backward pass computes each layer's weight and
    bias gradients from the back-propagated error and the cached activations,
    matching ``torch.autograd`` exactly (up to floating-point order).
    """

    name = AlgorithmFamily.BACKPROP
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = True
    requires_settle = False
    memory_complexity = "O(L)"
    available = True
    complexity_verified = (
        False  # declared class; measured ladder pending (docs/BENCHMARKS.md)
    )
    locality_level = LocalityLevel.GLOBAL
    supports_momentum = True

    def __init__(self) -> None:
        self._config: KernelConfig | None = None
        self._layers: list[LinearView] = []
        self._activation_name: str = "relu"
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._train_biases: bool = False
        self._grad_clip: float = 0.0
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}

    def initialize(self, config: KernelConfig) -> None:
        """Initialize backend with configuration."""
        self._config = config
        is_cuda = config.hardware in {HardwareTarget.CUDA, HardwareTarget.TRITON}
        self._device = torch.device("cuda" if is_cuda else "cpu")
        self._dtype = config.dtype
        self._activation_name = str(config.extra.get("activation", "relu"))
        self._train_biases = bool(config.extra.get("train_biases", False))
        self._grad_clip = float(config.extra.get("grad_clip", 0.0))  # type: ignore[arg-type]
        self._momentum = float(config.extra.get("momentum", 0.0) or 0.0)  # type: ignore[arg-type]
        self._velocity = {}

    def set_model_ref(self, layers: list[LinearView]) -> None:
        """Set reference to the model's linear layer stack."""
        self._layers = layers

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self.set_model_ref(layers)

    def _extract_layers(self, geometry) -> list[LinearView]:
        return linear_views(geometry)

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using backpropagation."""
        # Forward pass
        output, activations = self.forward(x)
        # dL/dlogits for softmax cross-entropy: p - target
        error = torch.softmax(output, dim=-1) - one_hot_like(y, output)
        # Backward pass
        gradients = self.backward(activations, error)
        if not self._train_biases:
            gradients = {
                name: grad for name, grad in gradients.items() if "bias" not in name
            }
        gradients = self._clip(gradients)
        # Apply updates with learning rate from config
        lr: float = 1.0
        if self._config:
            lr_val = self._config.extra.get("learning_rate", 1.0)
            lr = float(lr_val)  # type: ignore[arg-type]
        self.update_weights(gradients, lr)
        # Return metrics
        with torch.no_grad():
            loss = torch.nn.functional.cross_entropy(output, y).item()
            acc = (output.argmax(-1) == y).float().mean().item()
        return {"loss": loss, "accuracy": acc}

    def forward(self, x: Tensor) -> tuple[Tensor, tuple[list[Tensor], list[Tensor]]]:
        """Forward pass returning output and per-layer pre/post activations.

        Returns:
            ``(output, (pre_activations, post_activations))`` where:
            - ``pre_activations[i]`` is the pre-activation input to layer i's activation (or layer output for last layer)
            - ``post_activations[i]`` is the post-activation output of layer i
            - ``post_activations[0] == x`` (input)
        """
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)

        pre_activations: list[Tensor] = []
        post_activations: list[Tensor] = [x]
        h = x
        activation = activation_from_name(self._activation_name)

        for i, layer in enumerate(self._layers):
            pre = layer(h)
            pre_activations.append(pre)
            h = activation(pre) if i < len(self._layers) - 1 else pre
            post_activations.append(h)

        return post_activations[-1], (pre_activations, post_activations)

    def backward(
        self,
        activations: tuple[list[Tensor], list[Tensor]],
        error: Tensor,
    ) -> dict[str, Tensor]:
        """Manual backprop: compute weight and bias gradients.

        Args:
            activations: ``(pre_activations, post_activations)`` from :meth:`forward`.
            error: Output error (``p - target``) ``[B, D_out]``.

        Returns:
            Dict mapping ``layers.<i>.weight`` / ``layers.<i>.bias`` to gradients.
        """
        pre_activations, post_activations = activations
        weight_grads: dict[str, Tensor] = {}
        bias_grads: dict[str, Tensor] = {}
        propagated = error

        for i in reversed(range(len(self._layers))):
            h_prev = post_activations[i]

            if i < len(self._layers) - 1:
                # Use PRE-activation for derivative (input to activation function)
                pre = pre_activations[i]
                propagated *= activation_derivative(pre, self._activation_name)

            weight_grads[f"layers.{i}.weight"] = batched_outer_product(
                h_prev, propagated
            )
            if self._layers[i].bias is not None:
                bias_grads[f"layers.{i}.bias"] = propagated.mean(dim=0)

            propagated @= self._layers[i].weight.data

        result = dict(weight_grads)
        result.update(bias_grads)
        return result

    def _clip(self, gradients: dict[str, Tensor]) -> dict[str, Tensor]:
        """Global-norm clip over the weight gradients, as the update rule does."""
        if self._grad_clip <= 0.0:
            return gradients
        weights = [g for name, g in gradients.items() if ".weight" in name]
        if not weights:
            return gradients
        total_norm = torch.linalg.vector_norm(torch.stack([g.norm() for g in weights]))
        if total_norm <= self._grad_clip:
            return gradients
        scale = self._grad_clip / (total_norm + 1e-8)
        return {
            name: g * scale if ".weight" in name else g for name, g in gradients.items()
        }

    def update_weights(self, gradients: dict[str, Tensor], lr: float) -> None:
        """Apply weight updates in-place, heavy-ball when momentum is set.

        Mirrors ``EuclideanUpdate`` order: gradients arrive already
        clipped (``train_step`` clips weights only), the buffer accumulates
        the clipped gradient, and the step applies ``lr · buffer``.
        Buffers re-init zero on shape/device divergence, lossless because
        momentum state is zero-warm-started.
        """
        with torch.no_grad():
            for name, grad in gradients.items():
                layer_idx = int(name.split(".")[1])
                if "weight" in name:
                    param = self._layers[layer_idx].weight
                elif "bias" in name:
                    param = self._layers[layer_idx].bias
                    if param is None:
                        continue
                else:
                    continue
                if self._momentum > 0.0:
                    buf = self._velocity.get(name)
                    if (
                        buf is None
                        or buf.shape != param.shape
                        or buf.device != param.device
                    ):
                        buf = torch.zeros_like(param)
                        self._velocity[name] = buf
                    buf.mul_(self._momentum).add_(grad)
                    param.sub_(lr * buf)
                else:
                    param.sub_(lr * grad)

    def get_memory_stats(self) -> dict[str, float | None]:
        """Return memory usage stats (activations stored per layer: O(L))."""
        total_params = sum(
            p.numel() for layer in self._layers for p in layer.parameters()
        )
        return {
            "params_mb": total_params * 4 / 1e6,
            "activations_mb": None,
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        """Backprop has no settling dynamics."""
        return None


# Register backend for all HardwareTargets

__all__ = ["BackpropKernelBackend"]
