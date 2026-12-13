"""Feedback Alignment Kernel Backend.

Fused kernels for Feedback Alignment backward pass:
- Matmul + activation derivative fusion
- Batched outer product for weight gradients
- Support for dropout on feedback weights (Stochastic FA)
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import torch
from torch import Tensor

from computronium.acceleration.contrastive_primitives import (
    batched_outer_product,
    contrastive_delta,
)
from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelConfig,
    LinearView,
    LocalityLevel,
    heavy_ball,
    linear_views,
)
from computronium.core.losses import compute_loss, one_hot_like
from computronium.core.utils.activations import (
    apply_activation_derivative,
    get_activation,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from computronium.ontology import System


def _cfg_int(config: KernelConfig, key: str, default: int) -> int:
    """Extract int from config.extra with default."""
    val = config.extra.get(key, default)
    return int(val)  # type: ignore[return-value]


def _cfg_float(config: KernelConfig, key: str, default: float) -> float:
    """Extract float from config.extra with default."""
    val = config.extra.get(key, default)
    return float(val)  # type: ignore[return-value]


def _cfg_str(config: KernelConfig, key: str, default: str) -> str:
    """Extract str from config.extra with default."""
    val = config.extra.get(key, default)
    return str(val)  # type: ignore[return-value]


class FAKernelBackend:
    """Feedback Alignment kernel backend.

    Implements fused FA backward loop with optional contrastive phases.
    """

    name = AlgorithmFamily.FA
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = False
    requires_settle = False
    memory_complexity = "O(1)"
    available = True
    complexity_verified = (
        False  # declared class; measured ladder pending (docs/BENCHMARKS.md)
    )
    locality_level = LocalityLevel.LAYERWISE
    supports_momentum = True

    def __init__(self) -> None:
        self._config: KernelConfig | None = None
        self._layers: list[LinearView] = []
        self._feedback_weights: list[Tensor] = []
        self._activation: torch.nn.Module = torch.nn.ReLU()
        self._dropout_prob: float = 0.0
        self._num_layers: int = 0
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._pre_activations: list[Tensor] = []
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._grad_clip: float = 0.0
        self._loss_fn: Callable[..., Tensor] | None = None
        self._credit_norm: str = "none"
        self._adaptive_feedback: bool = False
        self._feedback_lr: float = 0.05
        self._reference_aligned: bool = False

    def initialize(self, config: KernelConfig) -> None:
        """Initialize backend with configuration."""
        self._config = config
        is_cuda = config.hardware in {HardwareTarget.CUDA, HardwareTarget.TRITON}
        self._device = torch.device("cuda" if is_cuda else "cpu")
        self._dtype = config.dtype

        # Extract algorithm-specific config
        self._num_layers = _cfg_int(config, "num_layers", 3)
        self._dropout_prob = _cfg_float(config, "dropout_prob", 0.0)
        self._activation = get_activation(_cfg_str(config, "activation", "relu"))
        self._lr = _cfg_float(config, "learning_rate", 0.01)
        self._momentum = _cfg_float(config, "momentum", 0.0)
        self._velocity = {}
        self._grad_clip = _cfg_float(config, "grad_clip", 0.0)
        self._reference_aligned = False

        # Initialize feedback weights (fixed random)
        hidden_dim = _cfg_int(config, "hidden_dim", 256)
        input_dim = _cfg_int(config, "input_dim", 784)
        output_dim = _cfg_int(config, "output_dim", 10)

        # Flatten input_dim if it's a tuple (spatial format like (C, H, W))
        if isinstance(input_dim, tuple):
            import math

            input_dim = math.prod(input_dim)

        dims = [input_dim] + [hidden_dim] * (self._num_layers - 1) + [output_dim]
        self._feedback_weights = []
        for i in range(len(dims) - 1):
            B = (
                torch.randn(
                    dims[i + 1], dims[i], device=self._device, dtype=self._dtype
                )
                * 0.1
            )
            self._feedback_weights.append(B)

    def set_model_ref(
        self,
        layers: list[LinearView],
        activation: torch.nn.Module | None = None,
    ) -> None:
        """Set reference to model layers for weight updates.

        Feedback weights are (re)built from the bound layers' actual shapes so
        the backend stays consistent with the real model depth regardless of
        the ``num_layers`` hint in the kernel config. They are built **once**
        (only when empty) — FA's feedback weights are fixed across steps, so a
        per-step rebuild would inject fresh randomness into every update.
        """
        self._layers = layers
        if activation is not None:
            self._activation = activation
        if self._layers and len(self._feedback_weights) != len(self._layers):
            device = self._layers[0].weight.device
            dtype = self._layers[0].weight.dtype
            self._feedback_weights = [
                torch.randn(
                    layer.out_features, layer.in_features, device=device, dtype=dtype
                )
                * 0.1
                for layer in self._layers
            ]

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self.set_model_ref(layers)
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Capture the bound credit's feedback matrices and task loss.

        Step parity is against the composed system's credit: its fixed
        feedback matrices (seeded per weight name, scaled by the credit
        config) carry ``dL/dlogits`` down the stack. Cloning them here —
        rather than drawing fresh random feedback — makes the bound kernel
        reproduce that credit's layered path; an unbound backend keeps the
        legacy standalone FA step.
        """
        credit = getattr(system, "credit", None)
        init_feedback = getattr(credit, "_init_feedback_weights", None)
        if callable(init_feedback):
            init_feedback(system.geometry)
        weights = getattr(credit, "_feedback_weights", None)
        if not weights:
            return
        captured: list[Tensor] = []
        for layer in self._layers:
            source = getattr(layer, "source", None)
            tensor = weights.get(source[0]) if source else None
            if tensor is None:
                return
            captured.append(tensor.detach().clone())
        config = getattr(credit, "config", None)
        self._feedback_weights = captured
        self._loss_fn = getattr(system, "loss_fn", None)
        self._credit_norm = str(getattr(config, "credit_norm", "none"))
        self._adaptive_feedback = bool(getattr(config, "adaptive_feedback", False))
        self._feedback_lr = float(getattr(config, "feedback_lr", 0.05))
        self._reference_aligned = True

    def _extract_layers(self, geometry) -> list[LinearView]:
        return linear_views(geometry)

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using contrastive FA."""
        # Run forward to get activations
        _, activations = self.forward(x)
        output = activations[-1]
        if self._reference_aligned:
            return self._train_step_reference(output, activations, y)
        # Compute error
        target_vec = one_hot_like(y, output)
        error = target_vec - output
        # FA backward: the fixed feedback pathways carry the output error
        # down the stack. The contrastive pass compares the free phase with
        # itself, so every delta is zero and the rung trains nothing — the
        # defect ``test_an_arm_trains_the_system_it_is_bound_to`` found.
        gradients = self.backward(activations, error)
        # Apply updates
        self.update_weights(gradients, self._lr if hasattr(self, "_lr") else 0.01)
        # Return metrics
        with torch.no_grad():
            loss = error.pow(2).mean().item()
            acc = (output.argmax(-1) == y).float().mean().item()
        return {"loss": loss, "accuracy": acc}

    def _train_step_reference(
        self, output: Tensor, activations: list[Tensor], y: Tensor
    ) -> dict[str, float]:
        """One step of the bound credit's layered path (step-parity shape)."""
        loss = compute_loss(self._loss_fn, output, y)
        if output.requires_grad:
            delta_out = torch.autograd.grad(loss, output)[0].detach()
        else:
            # No graph (frozen params): the analytic mean-CE delta. The
            # parity gate still guards cells whose task loss is not CE.
            probs = torch.softmax(output.detach(), dim=-1)
            delta_out = (probs - one_hot_like(y, output)) / output.shape[0]
        gradients = self._clip_weight_grads(
            self._backward_reference(activations, delta_out)
        )
        self.update_weights(gradients, self._lr if hasattr(self, "_lr") else 0.01)
        target = y.argmax(-1) if y.dim() > 1 else y
        with torch.no_grad():
            acc = (output.argmax(-1) == target).float().mean().item()
        return {"loss": loss.item(), "accuracy": acc}

    def _backward_reference(
        self, activations: list[Tensor], delta_out: Tensor
    ) -> dict[str, Tensor]:
        """``RandomProjectionsCredit._layered_path``, mirrored: ``dL/dlogits``
        walked through the bound feedback matrices with no activation
        derivative, ``err.T @ a / batch`` per layer, weights only."""
        batch = activations[0].shape[0]
        err = self._norm([delta_out])[0]
        gradients: dict[str, Tensor] = {}
        for i in reversed(range(len(self._layers))):
            gradients[f"layers.{i}.weight"] = err.T @ activations[i] / batch
            if self._adaptive_feedback:
                with torch.no_grad():
                    self._feedback_weights[i].add_(
                        self._feedback_lr * err.T @ activations[i].detach() / batch
                    )
            if i:
                err = self._norm([err @ self._feedback_weights[i]], [activations[i]])[0]
        return gradients

    def _norm(
        self, grads: list[Tensor], refs: list[Tensor] | None = None
    ) -> list[Tensor]:
        """The bound credit's ``credit_norm`` (identity at ``"none"``)."""
        if self._credit_norm == "none":
            return grads
        from computronium.ontology._utils import apply_norm

        return apply_norm(grads, self._credit_norm, refs)

    def _clip_weight_grads(self, gradients: dict[str, Tensor]) -> dict[str, Tensor]:
        """Global-norm clip over weight grads (``ClippingMixin`` semantics)."""
        if self._grad_clip <= 0 or not gradients:
            return gradients
        total = torch.linalg.vector_norm(
            torch.stack([g.norm() for g in gradients.values()])
        )
        if total > self._grad_clip:
            scale = self._grad_clip / (total + 1e-8)
            return {name: grad * scale for name, grad in gradients.items()}
        return gradients

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """Forward pass returning output and per-layer activations.

        Returns:
            (output, activations) where activations = [x, h1, h2, ..., output]
        """
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)

        activations: list[Tensor] = [x]
        pre_activations: list[Tensor] = []
        h = x

        for i, layer in enumerate(self._layers):
            h = layer(h)
            pre_activations.append(h)
            if i < len(self._layers) - 1:
                h = self._activation(h)
            activations.append(h)

        self._pre_activations = pre_activations

        return activations[-1], activations

    def backward(
        self,
        activations: list[Tensor],
        error: Tensor,
    ) -> dict[str, Tensor]:
        """FA backward loop: compute weight and bias gradients.

        Args:
            activations: [x, h1, h2, ..., output] from forward
            error: Output error (output - target) [B, D_out]

        Returns:
            Dict mapping parameter names to gradients
        """
        num_layers = len(self._layers)
        propagated_error = error

        weight_grads: dict[str, Tensor] = {}
        bias_grads: dict[str, Tensor] = {}

        for i in reversed(range(num_layers)):
            h_prev = activations[i]

            if i < num_layers - 1:
                B = self._feedback_weights[i + 1]

                use_dropout = (
                    self._dropout_prob > 0.0
                    and self._config is not None
                    and self._config.use_autograd
                )
                if use_dropout:
                    mask = (torch.rand_like(B) > self._dropout_prob).float()
                    B_eff = B * mask * (1.0 / (1.0 - self._dropout_prob))
                else:
                    B_eff = B

                # Feedback weight B maps output-of-layer-(i+1) back to layer i:
                # B = feedback_weights[i+1] is shaped [D_{i+1}, D_i].
                grad_h = propagated_error @ B_eff

                grad_h = apply_activation_derivative(
                    grad_h, self._pre_activation(i), self._activation
                )
            else:
                grad_h = propagated_error

            # Weight gradient: grad_h.T @ h_prev / batch_size
            wgrad = batched_outer_product(h_prev, grad_h)
            weight_grads[f"layers.{i}.weight"] = wgrad

            # Bias gradient: mean over batch
            bgrad = grad_h.mean(dim=0)
            if self._layers[i].bias is not None:
                bias_grads[f"layers.{i}.bias"] = bgrad

            propagated_error = grad_h

        # Combine
        result = {}
        result.update(weight_grads)
        result.update(bias_grads)
        return result

    def _pre_activation(self, layer_index: int) -> Tensor:
        """Pre-activation of ``layer_index``, as recorded by :meth:`forward`.

        The activation derivative is a function of the pre-activation, and for
        SiLU and GELU it is not recoverable from the post-activation value the
        activations list carries (for ReLU and Tanh it is: sign(h) and
        ``1 - h**2`` respectively). The backward pass therefore depends on
        ``forward`` having run on this backend.
        """
        if len(self._pre_activations) != len(self._layers):
            raise RuntimeError(
                "FA backward requires the pre-activations recorded by forward(); "
                f"got {len(self._pre_activations)} for {len(self._layers)} layers"
            )
        return self._pre_activations[layer_index]

    def backward_contrastive(
        self,
        free_activations: list[Tensor],
        nudged_activations: list[Tensor],
        beta: float,
    ) -> dict[str, Tensor]:
        """Contrastive FA backward: free vs nudged phases.

        Args:
            free_activations: Activations from free phase
            nudged_activations: Activations from nudged phase (with target)
            beta: Nudge strength

        Returns:
            Contrastive weight deltas
        """
        weight_deltas: dict[str, Tensor] = {}
        bias_deltas: dict[str, Tensor] = {}

        num_layers = len(self._layers)
        for i in range(num_layers):
            free_in = free_activations[i]
            free_out = free_activations[i + 1]
            nudged_in = nudged_activations[i]
            nudged_out = nudged_activations[i + 1]

            free_wgrad = batched_outer_product(free_in, free_out)
            nudged_wgrad = batched_outer_product(nudged_in, nudged_out)
            weight_deltas[f"layers.{i}.weight"] = contrastive_delta(
                free_wgrad, nudged_wgrad, beta
            )

            free_bgrad = free_out.mean(dim=0)
            nudged_bgrad = nudged_out.mean(dim=0)
            if self._layers[i].bias is not None:
                bias_deltas[f"layers.{i}.bias"] = contrastive_delta(
                    free_bgrad, nudged_bgrad, beta
                )

        result = {}
        result.update(weight_deltas)
        result.update(bias_deltas)
        return result

    def update_weights(self, gradients: dict[str, Tensor], lr: float) -> None:
        """Apply weight updates in-place."""
        with torch.no_grad():
            for name, grad in gradients.items():
                if "weight" in name:
                    layer_idx = int(name.split(".")[1])
                    param = self._layers[layer_idx].weight
                    param.sub_(
                        lr
                        * heavy_ball(self._velocity, name, param, grad, self._momentum)
                    )
                elif "bias" in name:
                    layer_idx = int(name.split(".")[1])
                    bias = self._layers[layer_idx].bias
                    if bias is not None:
                        bias.sub_(
                            lr
                            * heavy_ball(
                                self._velocity, name, bias, grad, self._momentum
                            )
                        )

    def get_memory_stats(self) -> dict[str, float | None]:
        """Return memory usage stats."""
        total_params = sum(
            p.numel() for layer in self._layers for p in layer.parameters()
        )
        feedback_params = sum(w.numel() for w in self._feedback_weights)
        return {
            "params_mb": total_params * 4 / 1e6,
            "activations_mb": None,
            "feedback_weights_mb": feedback_params * 4 / 1e6,
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        """FA doesn't have settling dynamics."""
        return None


try:  # ruff: ignore[too-many-statements, too-many-statements-in-try-clause]
    import triton
    import triton.language as tl

    from computronium.acceleration import grid
    from computronium.acceleration.grid import grid_2d

    @triton.jit
    def _fa_feedback_projection_kernel(
        error_ptr,
        feedback_ptr,
        out_ptr,
        B,
        D_in,
        D_out,
        BLOCK_B: tl.constexpr,
        BLOCK_D: tl.constexpr,
    ):
        """Fused feedback weight projection: error @ B (no transpose).

        feedback matrix has shape [D_out, D_in] (row-major, stride D_in).
        Computes error @ feedback where error: [B, D_out], feedback: [D_out, D_in].
        Output: [B, D_in]
        """
        pid_b = tl.program_id(0)
        pid_d = tl.program_id(1)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)
        offs_d = pid_d * BLOCK_D + tl.arange(0, BLOCK_D)

        mask_b = offs_b < B
        mask_d = offs_d < D_in

        # Accumulate error @ feedback
        acc = tl.zeros((BLOCK_B, BLOCK_D), dtype=tl.float32)
        for k in range(0, D_out, BLOCK_D):
            offs_k = k + tl.arange(0, BLOCK_D)
            mask_k = offs_k < D_out

            # Load error tile [BLOCK_B, BLOCK_D] from error[offs_b, offs_k]
            error_tile = tl.load(
                error_ptr + offs_b[:, None] * D_out + offs_k[None, :],
                mask=mask_b[:, None] & mask_k[None, :],
                other=0.0,
            )

            # Load feedback tile [BLOCK_D, BLOCK_D] from feedback[offs_k, offs_d]
            # feedback is [D_out, D_in], so feedback[offs_k, offs_d]
            fb_tile = tl.load(
                feedback_ptr + offs_k[:, None] * D_in + offs_d[None, :],
                mask=mask_k[:, None] & mask_d[None, :],
                other=0.0,
            )

            acc += tl.dot(error_tile, fb_tile, input_precision="ieee")

        tl.store(
            out_ptr + offs_b[:, None] * D_in + offs_d[None, :],
            acc,
            mask=mask_b[:, None] & mask_d[None, :],
        )

    @triton.jit
    def _fa_batched_outer_kernel(
        pre_ptr,
        post_ptr,
        grad_ptr,
        B,
        D_in,
        D_out,
        BLOCK_IN: tl.constexpr,
        BLOCK_OUT: tl.constexpr,
    ):
        """Fused batched outer product for weight gradients."""
        offs_out, offs_in, mask_out, mask_in = grid.tile_2d(
            D_out, D_in, BLOCK_OUT, BLOCK_IN
        )

        acc = tl.zeros((BLOCK_OUT, BLOCK_IN), dtype=tl.float32)

        for b in range(B):
            pre = tl.load(
                pre_ptr + b * D_in + offs_in[None, :],
                mask=mask_in[None, :],
                other=0.0,
            )
            post = tl.load(
                post_ptr + b * D_out + offs_out[:, None],
                mask=mask_out[:, None],
                other=0.0,
            )
            acc += post * pre

        acc /= B
        grid.store_2d(grad_ptr, acc, D_in, offs_out, offs_in, mask_out, mask_in)

    TRITON_IMPORTED_FA = True
except ImportError:
    TRITON_IMPORTED_FA = False


# Register the backend for all HardwareTargets


# Standalone Triton functions for primitive-level FA acceleration
# Triton kernels for fused FA operations


# Standalone Triton functions for primitive-level FA acceleration
# These can be used by primitive kernels without the full FAKernelBackend
def fa_feedback_projection_triton(
    error: torch.Tensor,
    feedback: torch.Tensor,
) -> torch.Tensor:
    """Compute error @ feedback using Triton.

    Args:
        error: [B, D_out]
        feedback: [D_out, D_in]

    Returns:
        [B, D_in]
    """
    if not TRITON_IMPORTED_FA or not error.is_cuda:
        return error @ feedback

    B, D_out = error.shape
    D_in = feedback.shape[1]
    if feedback.shape[0] != D_out:
        raise ValueError(
            f"feedback projection must map D_out={D_out}, got {feedback.shape[0]}"
        )

    out = torch.empty(B, D_in, device=error.device, dtype=error.dtype)

    BLOCK_B = 32
    BLOCK_D = 64
    grid = (math.ceil(B / BLOCK_B), math.ceil(D_in / BLOCK_D))

    _fa_feedback_projection_kernel[grid](
        error,
        feedback,
        out,
        B,
        D_in,
        D_out,
        BLOCK_B=BLOCK_B,  # type: ignore[arg-type]
        BLOCK_D=BLOCK_D,  # type: ignore[arg-type]
    )
    return out


def fa_batched_outer_triton(
    pre: torch.Tensor,
    post: torch.Tensor,
) -> torch.Tensor:
    """Compute batched outer product using Triton.

    Args:
        pre: [B, D_in]
        post: [B, D_out]

    Returns:
        [D_out, D_in] (averaged over batch)
    """
    if not TRITON_IMPORTED_FA or not pre.is_cuda:
        return (post.T @ pre) / pre.shape[0]

    B, D_in = pre.shape
    D_out = post.shape[1]
    if post.shape[0] != B:
        raise ValueError(f"post-activation must have B={B} rows, got {post.shape[0]}")

    out = torch.empty(D_out, D_in, device=pre.device, dtype=pre.dtype)

    BLOCK_IN = 64
    BLOCK_OUT = 64
    grid = grid_2d(D_out, D_in, BLOCK_OUT, BLOCK_IN)

    _fa_batched_outer_kernel[grid](
        pre,
        post,
        out,
        B,
        D_in,
        D_out,
        BLOCK_IN=BLOCK_IN,  # type: ignore[arg-type]
        BLOCK_OUT=BLOCK_OUT,  # type: ignore[arg-type]
    )
    return out


__all__ = [
    "TRITON_IMPORTED_FA",
    "FAKernelBackend",
    "fa_batched_outer_triton",
    "fa_feedback_projection_triton",
]
