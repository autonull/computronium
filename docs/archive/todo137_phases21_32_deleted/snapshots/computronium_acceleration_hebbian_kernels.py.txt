"""Hebbian kernel backend.

Bound mirror of the temporal-trace credit's rate-STDP pseudo-gradients;
the correlation outer product launches as a standalone triton kernel.
"""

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
from computronium.core.utils.activations import get_activation

if TYPE_CHECKING:
    from computronium.ontology import System


class HebbianKernelBackend:
    """Bound Hebbian backend mirroring the temporal-trace credit."""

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
        self._learning_rate = float(extra.get("learning_rate", 0.01))  # type: ignore[arg-type]
        self._momentum = float(extra.get("momentum", 0.0) or 0.0)  # type: ignore[arg-type]
        self._velocity = {}
        self._grad_clip = float(extra.get("grad_clip", 0.0) or 0.0)  # type: ignore[arg-type]
        self._reference_aligned = False

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry (its only layer source)."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self._layers = layers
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
        from the credit config); anything else stays unaligned and the
        parity gate keeps the reference rung.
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
            # causal and anti-causal correlations are the same outer product;
            # the bound credit combines them with gains a_plus/a_minus.
            grad = hebbian_update_triton(pre, post, -(self._a_plus - self._a_minus))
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
        if not self._reference_aligned:
            raise RuntimeError(
                "HebbianKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        return self._train_step_reference(x, y)

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """Forward pass returning output and activations."""
        if not self._layers:
            raise RuntimeError(
                "HebbianKernelBackend is not bound to a system; "
                "call bind_system(system) first"
            )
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
        delta_ptr,
        B,
        D_in,
        D_out,
        lr,
        BLOCK_IN: tl.constexpr,
        BLOCK_OUT: tl.constexpr,
    ):
        """Plain Hebbian outer product: delta = lr * (post.T @ pre / B)."""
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

        delta = lr * acc

        grid.store_2d(delta_ptr, delta, D_in, offs_out, offs_in, mask_out, mask_in)

    HAS_TRITON_HEBBIAN = True
except ImportError:
    HAS_TRITON_HEBBIAN = False


def hebbian_update_triton(pre: Tensor, post: Tensor, lr: float) -> Tensor:
    """Compute ``lr * (post.T @ pre / B)`` — the bound credit's correlation.

    Args:
        pre: ``[B, D_in]`` layer input.
        post: ``[B, D_out]`` layer output.
        lr: scalar gain folded into the delta.

    Returns:
        ``[D_out, D_in]`` weight delta.
    """
    if not HAS_TRITON_HEBBIAN or not pre.is_cuda:
        return lr * (post.T @ pre) / pre.shape[0]

    pre = pre.contiguous()
    post = post.contiguous()
    B, D_in = pre.shape
    D_out = post.shape[1]
    if post.shape[0] != B:
        raise ValueError(f"post-activation must have B={B} rows, got {post.shape[0]}")

    out = torch.empty(D_out, D_in, device=pre.device, dtype=pre.dtype)
    BLOCK_IN = BLOCK_OUT = 16
    _hebbian_update_kernel[grid.grid_2d(D_out, D_in, BLOCK_OUT, BLOCK_IN)](
        pre,
        post,
        out,
        B,
        D_in,
        D_out,
        lr,
        BLOCK_IN=BLOCK_IN,  # type: ignore[arg-type]
        BLOCK_OUT=BLOCK_OUT,  # type: ignore[arg-type]
    )
    return out


__all__ = ["HAS_TRITON_HEBBIAN", "HebbianKernelBackend", "hebbian_update_triton"]
