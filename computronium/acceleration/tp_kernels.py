"""Target Propagation Kernel Backend.

Inverse network forward + target propagation kernels.
"""

# ruff: file-ignore: PLR0915
from __future__ import annotations

from typing import TYPE_CHECKING

import torch
from torch import Tensor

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
from computronium.core.losses import one_hot_like
from computronium.core.utils.activations import get_activation

if TYPE_CHECKING:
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


class TPKernelBackend:
    """Target Propagation kernel backend with transpose feedback.

    Implements Target Propagation with transpose feedback (TargetInversionCredit):
    - Predictive settling dynamics for free/nudged phases
    - Transpose feedback target propagation: t_l = t_{l+1} @ W_l
    - Pseudo-gradients: (post - target).T @ pre / batch
    - Euclidean (SGD) weight updates

    Matches the reference pipeline: PredictiveSettlingDynamics + TargetInversionCredit + EuclideanUpdate
    """

    name = AlgorithmFamily.TP
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = False
    requires_settle = True
    memory_complexity = "O(1)"
    available = True
    complexity_verified = (
        False  # declared class; measured ladder pending (docs/BENCHMARKS.md)
    )
    locality_level = LocalityLevel.LAYERWISE
    supports_momentum = True

    def __init__(self) -> None:
        self._config: KernelConfig | None = None
        self._forward_layers: list[LinearView] = []
        self._lr: float = 1e-3
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._activation: torch.nn.Module = torch.nn.Tanh()
        self._beta: float = 0.1
        self._max_steps: int = 10
        self._step_size: float = 0.1
        self._convergence_threshold: float = 1e-4
        self._convergence_start: int = 5
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._grad_clip: float = 0.0
        self._feedback_scale: float = 1.0
        self._reference_aligned: bool = False

    def initialize(self, config: KernelConfig) -> None:
        """Initialize backend with configuration."""
        self._config = config
        self._device = torch.device(
            "cuda"
            if config.hardware in (HardwareTarget.CUDA, HardwareTarget.TRITON)  # ruff: ignore[literal-membership]
            else "cpu"
        )
        self._dtype = config.dtype

        self._lr = _cfg_float(config, "learning_rate", _cfg_float(config, "lr", 1e-3))
        self._grad_clip = _cfg_float(config, "grad_clip", 0.0)
        self._activation = get_activation(
            _cfg_str(config, "activation", "tanh"), default=torch.nn.Tanh
        )
        self._beta = _cfg_float(config, "beta", 0.1)
        self._max_steps = _cfg_int(config, "max_steps", 10)
        self._step_size = _cfg_float(config, "step_size", 0.1)
        self._convergence_threshold = _cfg_float(config, "convergence_threshold", 1e-4)
        self._convergence_start = _cfg_int(config, "convergence_start", 5)
        self._momentum = _cfg_float(config, "momentum", 0.0)
        self._velocity = {}
        self._feedback_scale = 1.0
        self._reference_aligned = False

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry (its only layer source)."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self._forward_layers = layers
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Adopt the bound predictive-settling + target-inversion semantics.

        The composed system's settle is the layered loop (feedforward init,
        top-down prediction / bottom-up correction, output beta-nudged after
        the loop) and its credit propagates one-hot targets through the
        weight transpose (the transpose box: learned / fixed-random /
        reconstruction inverses stay unaligned and the parity gate keeps
        the reference rung). When the bound system declares exactly that
        over a plain dense stack, the kernel mirrors it step for step:
        settle step size and nudge beta from the dynamics config,
        ``feedback_scale`` from the credit config, the geometry's own
        activation.
        """
        credit_cfg = getattr(getattr(system, "credit", None), "config", None)
        dynamics_cfg = getattr(getattr(system, "dynamics", None), "config", None)
        if str(getattr(credit_cfg, "credit_type", "")) != "target_inversion":
            return
        if str(getattr(dynamics_cfg, "dynamics_type", "")) != "predictive_settling":
            return
        if (
            getattr(credit_cfg, "learned_feedback", False)
            or getattr(credit_cfg, "fixed_random_inverse", False)
            or getattr(credit_cfg, "reconstruction_correction", False)
        ):
            return
        params = getattr(system.geometry, "params", None)
        if params is None or len(params) != 2 * len(self._forward_layers):
            return
        for module in getattr(system.geometry, "_layers", []) or []:
            name = type(module).__name__.lower()
            if name in {"relu", "tanh", "silu", "gelu"}:
                self._activation = get_activation(name, default=torch.nn.Tanh)
                break
        self._max_steps = int(getattr(dynamics_cfg, "max_steps", 10))
        self._step_size = min(float(getattr(dynamics_cfg, "step_size", 0.1)), 0.5)
        self._beta = float(getattr(dynamics_cfg, "beta", 0.5))
        self._feedback_scale = float(getattr(credit_cfg, "feedback_scale", 1.0))
        self._reference_aligned = True

    def _extract_layers(self, geometry) -> list[LinearView]:
        return linear_views(geometry)

    def _settle_layered(
        self,
        x: Tensor,
        target: Tensor | None = None,
        beta: float = 0.5,
        max_steps: int = 10,
        step_size: float = 0.1,
        convergence_threshold: float = 1e-4,
        convergence_start: int = 5,
    ) -> list[Tensor]:
        """Layer-wise predictive coding settle over the forward network layers.

        Each layer minimizes its prediction error against the layer below.
        The input layer is clamped to x; each subsequent layer predicts the
        previous layer's activity. Returns activations for all layers.

        This matches PredictiveSettlingDynamics._eager_layered_steps exactly:
        - Initial activations from feedforward pass (post-activation)
        - Settling loop: top-down prediction (no bias), bottom-up error correction (no bias)
        - No activation during settling (operates in post-activation space)
        - Runs ALL max_steps iterations (no early stopping, matching reference)
        - Nudge applied after settling loop

        Args:
            x: Input tensor [B, D_in]
            target: Optional target for nudged phase (one-hot labels)
            beta: Nudge strength for output layer
            max_steps: Maximum settling iterations (all steps executed)
            step_size: Learning rate for state updates
            convergence_threshold: Unused (kept for API compatibility)
            convergence_start: Unused (kept for API compatibility)

        Returns:
            List of activations [x, h1, h2, ..., output] after settling
        """
        # Initialize layer states from a feedforward pass (post-activation)
        acts: list[Tensor] = [x]
        h = x
        for i, layer in enumerate(self._forward_layers):
            h = layer(h)
            if i < len(self._forward_layers) - 1:
                h = self._activation(h)
            acts.append(h)

        # Run ALL max_steps iterations (matching PredictiveSettlingDynamics._eager_layered_steps)
        for step in range(max_steps):
            new_acts = [acts[0]]  # Input layer is clamped

            for i, layer in enumerate(self._forward_layers):
                weight = layer.weight

                # acts[i] is the lower layer activity (input to this layer)
                # weight maps from acts[i] to acts[i+1]: post = pre @ weight.T
                # Top-down prediction: h_upper @ weight (since forward op is x @ w.T)
                # h_upper [batch, out] @ weight [out, in] = [batch, in] -> predicts lower layer
                h_upper = acts[i + 1]
                prediction = h_upper @ weight
                error = acts[i] - prediction
                # Bottom-up correction: error @ weight.T
                # error [batch, in] @ weight.T [in, out] = [batch, out] -> corrects upper layer
                h_upper_new = h_upper + step_size * (error @ weight.T)

                new_acts.append(h_upper_new)

            acts = new_acts

        # Apply nudge to output layer if target provided (after settling)
        if target is not None:
            acts[-1] += beta * (one_hot_like(target, acts[-1]) - acts[-1])

        return acts

    def _settle_cfg(self) -> dict:
        """Settling configuration as a dict for reuse."""
        return {
            "beta": self._beta,
            "max_steps": self._max_steps,
            "step_size": self._step_size,
            "convergence_threshold": self._convergence_threshold,
            "convergence_start": self._convergence_start,
        }

    def _settle(self, x: Tensor, target: Tensor | None = None) -> list[Tensor]:
        """Settle with stored config."""
        return self._settle_layered(x, target=target, **self._settle_cfg())

    def _metrics(
        self, nudged_output: Tensor, post_output: Tensor, y: Tensor
    ) -> dict[str, float]:
        """Compute metrics from outputs."""
        with torch.no_grad():
            nudged_loss = torch.nn.functional.cross_entropy(nudged_output, y).item()
            nudged_acc = (nudged_output.argmax(-1) == y).float().mean().item()
            free_loss = torch.nn.functional.cross_entropy(post_output, y).item()
            free_acc = (post_output.argmax(-1) == y).float().mean().item()
            energy = nudged_output.pow(2).sum().item()
            free_energy = post_output.pow(2).sum().item()
        return {
            "loss": nudged_loss,
            "energy": energy,
            "nudged_fit_accuracy": nudged_acc,
            "free_loss": free_loss,
            "free_energy": free_energy,
            "free_accuracy": free_acc,
        }

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """The bound system's forward surface: the free-phase layered
        settle (composed ``System.forward`` is ``run_forward`` — settle,
        then read out)."""
        if not self._reference_aligned:
            raise RuntimeError(
                "TPKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)
        acts = self._settle(x, target=None)
        return acts[-1], acts

    def _train_step_reference(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """One step of the bound credit's transpose-feedback pseudo-gradients
        over the nudged settled acts: targets walked through the weight
        transpose, pseudo-gradients scaled by ``feedback_scale``, global-norm
        clipped, then heavy-ball — weights only, mirroring the pipeline
        (``TargetInversionCredit`` declares no bias pseudo-gradients)."""
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)
        y = y.to(device=self._device)
        nudged_activations = self._settle(x, target=y)
        nudged_output = nudged_activations[-1]
        targets = self._propagate_targets_transpose(nudged_activations, y)
        pseudo_grads = self._compute_pseudo_gradients(nudged_activations, targets)
        scaled = {
            f"layers.{i}.weight": grad * self._feedback_scale
            for i, grad in enumerate(pseudo_grads)
        }
        clipped = clip_global_norm(scaled, self._grad_clip)
        self._apply_updates(list(clipped.values()), self._lr)
        post_activations = self._settle(x, target=None)
        return self._metrics(nudged_output, post_activations[-1], y)

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using Target Propagation with transpose feedback.

        Matches the reference pipeline: PredictiveSettlingDynamics + TargetInversionCredit + EuclideanUpdate
        """
        if not self._reference_aligned:
            raise RuntimeError(
                "TPKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        return self._train_step_reference(x, y)

    def _propagate_targets_transpose(
        self,
        activations: list[Tensor],
        y: Tensor,
    ) -> list[Tensor]:
        """Transpose-feedback target propagation: t_L = one-hot(y), t_l = t_{l+1} @ W_l.

        Matches TargetInversionCredit._propagate_targets exactly.

        Args:
            activations: [x, h1, h2, ..., output] from nudged phase
            y: Target labels [batch]

        Returns:
            List of targets [t_0, t_1, ..., t_L] where t_L = one-hot(y)
            and t_l is target for activation l (same shape as activations[l])
        """
        targets: list[Tensor | None] = [None] * len(activations)
        targets[-1] = one_hot_like(y, activations[-1])

        # Get weight names in order (layer_0_weight, layer_1_weight, ...)
        # The forward_layers list is already in order
        for layer_idx in range(len(self._forward_layers) - 1, -1, -1):
            nxt = targets[layer_idx + 1]
            if nxt is None:
                break
            w = self._forward_layers[layer_idx].weight  # shape [out, in]
            if nxt.shape[-1] != w.shape[0]:
                # Shape mismatch - stop propagating
                break
            # t_l = t_{l+1} @ W_l (W_l has shape [out, in], so this gives [batch, in])
            targets[layer_idx] = tp_transpose_feedback_triton(nxt, w)

        # Filter out None values (shouldn't happen for well-formed networks)
        return [t for t in targets if t is not None]  # type: ignore[return-value]

    def _compute_pseudo_gradients(
        self,
        activations: list[Tensor],
        targets: list[Tensor],
    ) -> list[Tensor]:
        """Compute pseudo-gradients: (post - target).T @ pre / batch.

        Matches TargetInversionCredit pseudo-gradient computation.

        Args:
            activations: [x, h1, h2, ..., output] from nudged phase
            targets: [t_0, t_1, ..., t_L] from _propagate_targets_transpose

        Returns:
            List of pseudo-gradients [grad_0, grad_1, ..., grad_{L-1}] for each weight
        """
        n_trans = len(activations) - 1  # number of weight matrices
        pseudo_grads: list[Tensor] = []

        for i in range(n_trans):
            pre = activations[i]  # [batch, in]
            post = activations[i + 1]  # [batch, out]
            tgt = targets[i + 1]  # [batch, out] - target for this layer's output

            if tgt is None:
                # No target for this layer - zero gradient
                pseudo_grads.append(torch.zeros_like(self._forward_layers[i].weight))
                continue

            delta = post - tgt
            # pseudo_grad = delta.T @ pre / batch [out, in]
            pseudo_grads.append(tp_batched_outer_triton(pre, delta))

        return pseudo_grads

    def _apply_updates(self, pseudo_grads: list[Tensor], lr: float) -> None:
        """Apply Euclidean (SGD) updates: W -= lr * pseudo_grad.

        Note: TargetInversionCredit doesn't provide bias gradients, so biases
        are not updated (matching reference behavior).
        """
        with torch.no_grad():
            for i, grad in enumerate(pseudo_grads):
                layer = self._forward_layers[i]
                layer.weight.sub_(
                    lr
                    * heavy_ball(
                        self._velocity,
                        f"layers.{i}.weight",
                        layer.weight,
                        grad,
                        self._momentum,
                    )
                )
                # Biases are not updated (reference doesn't provide bias_grads)

    def get_memory_stats(self) -> dict[str, float | None]:
        fwd_params = sum(
            p.numel() for layer in self._forward_layers for p in layer.parameters()
        )
        return {
            "forward_params_mb": fwd_params * 4 / 1e6,
            "activations_mb": None,
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        return {
            "max_steps": self._max_steps,
            "step_size": self._step_size,
            "convergence_threshold": self._convergence_threshold,
        }


# Register backend for all HardwareTargets


__all__ = ["TPKernelBackend"]


# Triton kernels for fused TP operations
try:  # ruff: ignore[too-many-statements, too-many-statements-in-try-clause]
    import math

    import triton
    import triton.language as tl

    from computronium.acceleration import grid
    from computronium.acceleration.grid import grid_2d

    @triton.jit
    def _tp_transpose_feedback_kernel(
        target_ptr,
        weight_ptr,
        out_ptr,
        B,
        D_in,
        D_out,
        BLOCK_B: tl.constexpr,
        BLOCK_D: tl.constexpr,
    ):
        """Fused transpose feedback projection: target @ W.

        Weight matrix has shape [D_out, D_in] (row-major).
        Computes target @ W where target: [B, D_out], weight: [D_out, D_in].
        Output: [B, D_in]
        """
        pid_b = tl.program_id(0)
        pid_d = tl.program_id(1)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)
        offs_d = pid_d * BLOCK_D + tl.arange(0, BLOCK_D)

        mask_b = offs_b < B
        mask_d = offs_d < D_in

        acc = tl.zeros((BLOCK_B, BLOCK_D), dtype=tl.float32)
        for k in range(0, D_out, BLOCK_D):
            offs_k = k + tl.arange(0, BLOCK_D)
            mask_k = offs_k < D_out

            target_tile = tl.load(
                target_ptr + offs_b[:, None] * D_out + offs_k[None, :],
                mask=mask_b[:, None] & mask_k[None, :],
                other=0.0,
            )

            w_tile = tl.load(
                weight_ptr + offs_k[:, None] * D_in + offs_d[None, :],
                mask=mask_k[:, None] & mask_d[None, :],
                other=0.0,
            )

            acc += tl.dot(target_tile, w_tile, input_precision="ieee")

        tl.store(
            out_ptr + offs_b[:, None] * D_in + offs_d[None, :],
            acc,
            mask=mask_b[:, None] & mask_d[None, :],
        )

    @triton.jit
    def _tp_batched_outer_kernel(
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

    TRITON_IMPORTED_TP = True
except ImportError:
    TRITON_IMPORTED_TP = False


def tp_transpose_feedback_triton(
    target: torch.Tensor,
    weight: torch.Tensor,
) -> torch.Tensor:
    """Compute target @ W using Triton.

    Args:
        target: [B, D_out]
        weight: [D_out, D_in] (forward weight matrix)

    Returns:
        [B, D_in]
    """
    if not TRITON_IMPORTED_TP or not target.is_cuda:
        return target @ weight

    target = target.contiguous()
    weight = weight.contiguous()
    B, D_out = target.shape
    D_in = weight.shape[1]
    if weight.shape[0] != D_out:
        raise ValueError(
            f"weight projection must map D_out={D_out}, got {weight.shape[0]}"
        )

    out = torch.empty(B, D_in, device=target.device, dtype=target.dtype)

    BLOCK_B = 32
    BLOCK_D = 64
    grid = (math.ceil(B / BLOCK_B), math.ceil(D_in / BLOCK_D))

    _tp_transpose_feedback_kernel[grid](
        target,
        weight,
        out,
        B,
        D_in,
        D_out,
        BLOCK_B=32,  # type: ignore[arg-type]
        BLOCK_D=64,  # type: ignore[arg-type]
    )
    return out


def tp_batched_outer_triton(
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
    if not TRITON_IMPORTED_TP or not pre.is_cuda:
        return (post.T @ pre) / pre.shape[0]

    pre = pre.contiguous()
    post = post.contiguous()
    B, D_in = pre.shape
    D_out = post.shape[1]
    if post.shape[0] != B:
        raise ValueError(f"post-activation must have B={B} rows, got {post.shape[0]}")

    out = torch.empty(D_out, D_in, device=pre.device, dtype=pre.dtype)

    BLOCK_IN = 64
    BLOCK_OUT = 64
    grid = grid_2d(D_out, D_in, BLOCK_OUT, BLOCK_IN)

    _tp_batched_outer_kernel[grid](
        pre,
        post,
        out,
        B,
        D_in,
        D_out,
        BLOCK_IN=64,  # type: ignore[arg-type]
        BLOCK_OUT=64,  # type: ignore[arg-type]
    )
    return out


__all__ += [
    "TRITON_IMPORTED_TP",
    "tp_batched_outer_triton",
    "tp_transpose_feedback_triton",
]
