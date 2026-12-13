"""Hebbian / 3-Factor Kernel Backend.

Batched outer product kernels for Hebbian and 3-factor learning rules.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch
from torch import Tensor

from computronium.acceleration.contrastive_primitives import (
    batched_outer_product,
    contrastive_delta,
    contrastive_hebbian_update,
)
from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelConfig,
    LinearView,
    LocalityLevel,
    clip_global_norm,
    heavy_ball,
    linear_views,
)
from computronium.core.utils.activations import get_activation

if TYPE_CHECKING:
    from computronium.ontology import System


class HebbianKernelBackend:
    """Hebbian kernel backend with Oja's rule and 3-factor modulation."""

    name = AlgorithmFamily.HEBBIAN
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = False
    requires_settle = False
    memory_complexity = "O(1)"
    available = True
    complexity_verified = (
        False  # declared class; measured ladder pending (docs/BENCHMARKS.md)
    )
    locality_level = LocalityLevel.LOCAL
    supports_momentum = True

    def __init__(self) -> None:
        self._config: KernelConfig | None = None
        self._layers: list[LinearView] = []
        self._use_oja: bool = True
        self._learning_rate: float = 0.01
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._activation: torch.nn.Module = torch.nn.Identity()
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._grad_clip: float = 0.0
        self._credit_clip: float = 0.0
        self._a_plus: float = 1.0
        self._a_minus: float = 1.0
        self._reference_aligned: bool = False

    def initialize(self, config: KernelConfig) -> None:
        """Initialize backend with configuration."""
        self._config = config
        self._device = torch.device(
            "cuda"
            if config.hardware in {HardwareTarget.CUDA, HardwareTarget.TRITON}
            else "cpu"
        )
        self._dtype = config.dtype

        extra = config.extra
        self._use_oja = bool(extra.get("use_oja", True))  # type: ignore[arg-type]
        self._learning_rate = float(extra.get("learning_rate", 0.01))  # type: ignore[arg-type]
        self._momentum = float(extra.get("momentum", 0.0) or 0.0)  # type: ignore[arg-type]
        self._velocity = {}
        self._grad_clip = float(extra.get("grad_clip", 0.0) or 0.0)  # type: ignore[arg-type]
        self._reference_aligned = False

    def set_model_ref(self, layers: list[LinearView]) -> None:
        """Set reference to model layers."""
        self._layers = layers

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self.set_model_ref(layers)
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Adopt the bound instantaneous + temporal-trace semantics.

        The composed system's credit is the rate-coded STDP fallback
        (instantaneous dynamics carry no spike rasters): per layer
        ``grad = -(a_plus * post^T@pre/B - a_minus * pre^T@post/B transposed)``,
        per-parameter clipped at the credit's ``grad_clip``, weights only.
        At ``a_plus == a_minus`` the two correlations coincide and the
        reference step is identically zero — the kernel must land there
        too. When the bound system declares exactly that over a plain
        feedforward stack, the kernel mirrors it step for step (the
        geometry's own activation, ``a_plus``/``a_minus`` and credit clip
        from the credit config); anything else keeps the legacy Hebbian
        path and the parity gate decides.
        """
        credit_cfg = getattr(getattr(system, "credit", None), "config", None)
        dynamics_cfg = getattr(getattr(system, "dynamics", None), "config", None)
        if str(getattr(credit_cfg, "credit_type", "")) != "temporal_trace":
            return
        if str(getattr(dynamics_cfg, "dynamics_type", "")) != "instantaneous":
            return
        if getattr(credit_cfg, "homeostatic_scaling", False):
            return
        topology = str(
            getattr(getattr(system.geometry, "config", None), "topology_type", "") or ""
        )
        if topology not in {"feedforward", ""}:
            return
        params = getattr(system.geometry, "params", None)
        if params is None or len(params) != 2 * len(self._layers):
            return
        for module in getattr(system.geometry, "_layers", []) or []:
            name = type(module).__name__.lower()
            if name in {"relu", "tanh", "silu", "gelu"}:
                self._activation = get_activation(name, default=torch.nn.Identity)
                break
        self._a_plus = float(getattr(credit_cfg, "a_plus", 1.0))
        self._a_minus = float(getattr(credit_cfg, "a_minus", 1.0))
        self._credit_clip = float(getattr(credit_cfg, "grad_clip", 0.0))
        self._reference_aligned = True

    def _extract_layers(self, geometry) -> list[LinearView]:
        return linear_views(geometry)

    def _train_step_reference(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """One step of the bound credit's rate-STDP pseudo-gradients:
        causal/anti-causal correlations per layer, per-parameter credit
        clip, global-norm update clip, then heavy ball — weights only,
        mirroring the pipeline (``TemporalTraceCredit`` declares no bias
        pseudo-gradients)."""
        output, activations = self.forward(x)
        gradients: dict[str, Tensor] = {}
        for i, layer in enumerate(self._layers):
            pre = activations[i]
            post = activations[i + 1]
            causal = post.T @ pre / pre.shape[0]
            anticausal_w = (pre.T @ post / pre.shape[0]).T
            grad = -(self._a_plus * causal - self._a_minus * anticausal_w)
            if self._credit_clip > 0:
                norm = grad.norm()
                if norm > self._credit_clip:
                    grad *= self._credit_clip / (norm + 1e-8)
            gradients[f"layers.{i}.weight"] = grad
        clipped = clip_global_norm(gradients, self._grad_clip)
        with torch.no_grad():
            for i, layer in enumerate(self._layers):
                name = f"layers.{i}.weight"
                layer.weight.sub_(
                    self._learning_rate
                    * heavy_ball(
                        self._velocity,
                        name,
                        layer.weight,
                        clipped[name],
                        self._momentum,
                    )
                )
            loss = torch.nn.functional.cross_entropy(output, y).item()
            acc = (output.argmax(-1) == y).float().mean().item()
        return {"loss": loss, "accuracy": acc}

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using Hebbian learning."""
        if self._reference_aligned:
            return self._train_step_reference(x, y)
        output, activations = self.forward(x)
        # Hebbian update for each layer
        gradients: dict[str, Tensor] = {}
        for i in range(len(self._layers)):
            pre = activations[i]
            post = activations[i + 1]
            layer_grads = self.hebbian_update(pre, post, i)
            gradients.update(layer_grads)
        # Apply updates
        self.update_weights(gradients, self._learning_rate)
        # Return metrics
        with torch.no_grad():
            loss = torch.nn.functional.cross_entropy(output, y).item()
            acc = (output.argmax(-1) == y).float().mean().item()
        return {"loss": loss, "accuracy": acc}

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """Forward pass returning output and activations."""
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)

        activations: list[Tensor] = [x]
        h = x

        for i, layer in enumerate(self._layers):
            h = layer(h)
            if hasattr(self, "_activation") and i < len(self._layers) - 1:
                h = self._activation(h)
            activations.append(h)

        return activations[-1], activations

    def hebbian_update(
        self,
        pre: Tensor,
        post: Tensor,
        layer_idx: int,
    ) -> dict[str, Tensor]:
        """Single Hebbian update with Oja's rule.

        Delta W = lr * (post.T @ pre / B - post^2 @ W)

        Args:
            pre: Pre-synaptic activations [B, D_in]
            post: Post-synaptic activations [B, D_out]
            layer_idx: Layer index

        Returns:
            Dict with weight and bias gradients
        """
        layer = self._layers[layer_idx]

        # Hebbian term: post.T @ pre / B
        hebbian = batched_outer_product(pre, post)

        # Oja's subtraction term
        if self._use_oja:
            post_sq = post.pow(2).mean(dim=0, keepdim=True).T  # [D_out, 1]
            weight = layer.weight.data
            oja_term = post_sq * weight
            delta = self._learning_rate * (hebbian - oja_term)
        else:
            delta = self._learning_rate * hebbian

        result = {f"layers.{layer_idx}.weight": delta}

        if layer.bias is not None:
            bias_delta = self._learning_rate * post.mean(dim=0)
            result[f"layers.{layer_idx}.bias"] = bias_delta

        return result

    def backward(
        self,
        activations: list[Tensor],
        modulator: Tensor | None = None,
    ) -> dict[str, Tensor]:
        """Full backward pass through all layers.

        Args:
            activations: [x, h1, h2, ..., output]
            modulator: Optional 3rd factor modulator [B, D_out] (for 3-factor)

        Returns:
            Dict mapping parameter names to gradients
        """
        all_grads: dict[str, Tensor] = {}

        for i in range(len(self._layers)):
            pre = activations[i]
            post = activations[i + 1]

            # Apply 3-factor modulation if provided
            if modulator is not None and i == len(self._layers) - 1:
                # Modulate output layer by error signal
                post_mod = post * modulator
                grads = self.hebbian_update(pre, post_mod, i)
            else:
                grads = self.hebbian_update(pre, post, i)

            all_grads.update(grads)

        return all_grads

    def backward_contrastive(
        self,
        free_activations: list[Tensor],
        nudged_activations: list[Tensor],
        beta: float,
        modulator: Tensor | None = None,
    ) -> dict[str, Tensor]:
        """Contrastive Hebbian update for all layers."""
        all_deltas: dict[str, Tensor] = {}

        for i in range(len(self._layers)):
            src_free = free_activations[i]
            dst_free = free_activations[i + 1]
            src_nudged = nudged_activations[i]
            dst_nudged = nudged_activations[i + 1]

            # Apply modulator to nudged phase if provided (3-factor)
            if modulator is not None and i == len(self._layers) - 1:
                dst_nudged *= modulator

            delta = contrastive_hebbian_update(
                src_free, dst_free, src_nudged, dst_nudged, self._learning_rate, beta
            )
            all_deltas[f"layers.{i}.weight"] = delta

            # Bias
            if self._layers[i].bias is not None:
                free_bias = dst_free.mean(dim=0)
                nudged_bias = dst_nudged.mean(dim=0)
                all_deltas[f"layers.{i}.bias"] = (
                    contrastive_delta(free_bias, nudged_bias, beta)
                    * self._learning_rate
                )

        return all_deltas

    def update_weights(self, gradients: dict[str, Tensor], lr: float = 1.0) -> None:
        """Apply weight updates in-place (lr already baked into gradients)."""
        with torch.no_grad():
            for name, grad in gradients.items():
                if "weight" in name:
                    layer_idx = int(name.split(".")[1])
                    param = self._layers[layer_idx].weight
                    param.add_(
                        heavy_ball(self._velocity, name, param, grad, self._momentum)
                    )
                elif "bias" in name:
                    layer_idx = int(name.split(".")[1])
                    bias = self._layers[layer_idx].bias
                    if bias is not None:
                        bias.add_(
                            heavy_ball(self._velocity, name, bias, grad, self._momentum)
                        )

    def get_memory_stats(self) -> dict[str, float | None]:
        total_params = sum(
            p.numel() for layer in self._layers for p in layer.parameters()
        )
        return {
            "params_mb": total_params * 4 / 1e6,
            "activations_mb": None,
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        return None


class ThreeFactorKernelBackend(HebbianKernelBackend):
    """Three-Factor Hebbian kernel backend.

    Delta W = lr * M * pre * post
    where M is a neuromodulatory signal.
    """

    name = AlgorithmFamily.HEBBIAN  # Same family, different implementation
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = False
    requires_settle = False
    memory_complexity = "O(1)"
    available = True
    complexity_verified = (
        False  # declared class; measured ladder pending (docs/BENCHMARKS.md)
    )
    locality_level = LocalityLevel.LOCAL

    def __init__(self) -> None:
        super().__init__()
        self._out_layer: LinearView | None = None

    def set_model_ref(
        self,
        layers: list[LinearView],
        out_layer: LinearView | None,
    ) -> None:
        self._layers = layers
        self._out_layer = out_layer

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry."""
        layers = self._extract_layers(system.geometry)
        if layers:
            # For ThreeFactor, we need the output layer separately
            out_layer = layers[-1] if layers else None
            hidden_layers = layers[:-1] if len(layers) > 1 else layers
            self.set_model_ref(hidden_layers, out_layer)

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using 3-factor Hebbian learning."""
        output, activations = self.forward(x)
        # Compute output modulator (error signal)
        output_modulator = torch.nn.functional.one_hot(
            y, num_classes=output.shape[1]
        ).float() - torch.softmax(output, dim=-1)
        # Backward pass
        gradients = self.backward(activations, output_modulator)
        # Apply updates
        self.update_weights(gradients, self._learning_rate)
        # Return metrics
        with torch.no_grad():
            loss = torch.nn.functional.cross_entropy(output, y).item()
            acc = (output.argmax(-1) == y).float().mean().item()
        return {"loss": loss, "accuracy": acc}

    def backward(
        self,
        activations: list[Tensor],
        output_modulator: Tensor,
    ) -> dict[str, Tensor]:
        """3-factor backward: backproject output modulator to hidden layers.

        Args:
            activations: [x, h1, h2, ..., output]
            output_modulator: Error signal at output [B, D_out] (continuous)

        Returns:
            Weight deltas for all layers
        """
        all_grads: dict[str, Tensor] = {}

        # Backproject modulator through output weights
        if self._out_layer is None:
            return all_grads
        hidden_modulator = output_modulator @ self._out_layer.weight.data
        hidden_modulator /= max(hidden_modulator.abs().max().item(), 1.0)

        # Hidden layers
        for i in range(len(self._layers)):
            pre = activations[i]
            post = activations[i + 1]

            if i == len(self._layers) - 1:
                # Last hidden layer gets backprojected modulator
                post_mod = post * hidden_modulator
                grads = self.hebbian_update(pre, post_mod, i)
            else:
                grads = self.hebbian_update(pre, post, i)

            all_grads.update(grads)

        # Output layer: direct error modulation
        if self._out_layer is not None:
            pre = activations[-2]
            error = output_modulator
            delta = self._learning_rate * batched_outer_product(pre, error)
            all_grads["out_layer.weight"] = delta
            if self._out_layer.bias is not None:
                all_grads["out_layer.bias"] = self._learning_rate * error.mean(dim=0)

        return all_grads


# Register backends for all HardwareTargets


# Triton kernels for fused Hebbian operations
try:  # ruff: ignore[too-many-statements-in-try-clause]
    import triton
    import triton.language as tl

    from computronium.acceleration import grid

    @triton.jit
    def _hebbian_update_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        pre_ptr,
        post_ptr,
        weight_ptr,
        delta_ptr,
        B,
        D_in,
        D_out,
        lr,
        use_oja,
        BLOCK_IN: tl.constexpr,
        BLOCK_OUT: tl.constexpr,
    ):
        """Hebbian weight update with Oja's rule: Delta W = lr * (post.T @ pre / B - post^2 @ W)"""
        offs_out, offs_in, mask_out, mask_in = grid.tile_2d(
            D_out, D_in, BLOCK_OUT, BLOCK_IN
        )

        acc = tl.zeros((BLOCK_OUT, BLOCK_IN), dtype=tl.float32)

        for b in range(B):
            pre = tl.load(
                pre_ptr + b * D_in + offs_in[None, :], mask=mask_in[None, :], other=0.0
            )
            post = tl.load(
                post_ptr + b * D_out + offs_out[:, None],
                mask=mask_out[:, None],
                other=0.0,
            )
            acc += post * pre

        acc /= B

        if use_oja:
            # Oja's subtraction term: post^2 @ W
            post_sq = tl.zeros((BLOCK_OUT, 1), dtype=tl.float32)
            for b in range(B):
                post = tl.load(
                    post_ptr + b * D_out + offs_out[:, None],
                    mask=mask_out[:, None],
                    other=0.0,
                )
                post_sq += post * post
            post_sq /= B

            weight = grid.load_2d(
                weight_ptr, D_in, offs_out, offs_in, mask_out, mask_in
            )
            acc -= post_sq * weight

        delta = lr * acc

        grid.store_2d(delta_ptr, delta, D_in, offs_out, offs_in, mask_out, mask_in)

    @triton.jit
    def _three_factor_hebbian_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        pre_ptr,
        post_ptr,
        modulator_ptr,
        delta_ptr,
        B,
        D_in,
        D_out,
        lr,
        BLOCK_IN: tl.constexpr,
        BLOCK_OUT: tl.constexpr,
    ):
        """Three-factor Hebbian: Delta W = lr * modulator * (post.T @ pre / B)"""
        offs_out, offs_in, mask_out, mask_in = grid.tile_2d(
            D_out, D_in, BLOCK_OUT, BLOCK_IN
        )

        acc = tl.zeros((BLOCK_OUT, BLOCK_IN), dtype=tl.float32)

        for b in range(B):
            pre = tl.load(
                pre_ptr + b * D_in + offs_in[None, :], mask=mask_in[None, :], other=0.0
            )
            post = tl.load(
                post_ptr + b * D_out + offs_out[:, None],
                mask=mask_out[:, None],
                other=0.0,
            )
            mod = tl.load(
                modulator_ptr + b * D_out + offs_out[:, None],
                mask=mask_out[:, None],
                other=0.0,
            )
            post_mod = post * mod
            acc += post_mod * pre

        acc /= B
        delta = lr * acc

        grid.store_2d(delta_ptr, delta, D_in, offs_out, offs_in, mask_out, mask_in)

    @triton.jit
    def _contrastive_hebbian_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        pre_free_ptr,
        post_free_ptr,
        pre_nudged_ptr,
        post_nudged_ptr,
        delta_ptr,
        B,
        D_in,
        D_out,
        lr,
        beta,
        BLOCK_IN: tl.constexpr,
        BLOCK_OUT: tl.constexpr,
    ):
        """Contrastive Hebbian update."""
        offs_out, offs_in, mask_out, mask_in = grid.tile_2d(
            D_out, D_in, BLOCK_OUT, BLOCK_IN
        )

        acc_free = tl.zeros((BLOCK_OUT, BLOCK_IN), dtype=tl.float32)
        acc_nudged = tl.zeros((BLOCK_OUT, BLOCK_IN), dtype=tl.float32)

        for b in range(B):
            pre_f = tl.load(
                pre_free_ptr + b * D_in + offs_in[None, :],
                mask=mask_in[None, :],
                other=0.0,
            )
            post_f = tl.load(
                post_free_ptr + b * D_out + offs_out[:, None],
                mask=mask_out[:, None],
                other=0.0,
            )
            acc_free += post_f * pre_f

            pre_n = tl.load(
                pre_nudged_ptr + b * D_in + offs_in[None, :],
                mask=mask_in[None, :],
                other=0.0,
            )
            post_n = tl.load(
                post_nudged_ptr + b * D_out + offs_out[:, None],
                mask=mask_out[:, None],
                other=0.0,
            )
            acc_nudged += post_n * pre_n

        acc_free /= B
        acc_nudged /= B

        delta = lr * (acc_nudged - acc_free) / beta

        grid.store_2d(delta_ptr, delta, D_in, offs_out, offs_in, mask_out, mask_in)

    HAS_TRITON_HEBBIAN = True
except ImportError:
    HAS_TRITON_HEBBIAN = False


__all__ = ["HAS_TRITON_HEBBIAN", "HebbianKernelBackend", "ThreeFactorKernelBackend"]
