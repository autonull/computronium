"""Predictive Coding Kernel Backend.

Graph-parallel inference + PCN loss kernels.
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

if TYPE_CHECKING:
    from computronium.ontology import System


class PCKernelBackend:
    """Predictive Coding kernel backend.

    Implements Predictive Coding Network (PCN) with:
    - Graph-parallel inference (all layers settle simultaneously)
    - PCN loss: sum of prediction errors
    - Local weight updates from prediction errors
    """

    name = AlgorithmFamily.PC
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = False
    requires_settle = True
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
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._activation: str = "tanh"
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._lr: float = 0.01
        self._grad_clip: float = 0.0
        self._reference_aligned: bool = False
        self._settle_steps: int = 10
        self._settle_step_size: float = 0.1
        self._nudge_beta: float = 0.5
        self._readout_error: bool = False
        self._last_settle_telemetry: dict[str, object] | None = None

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

        def _num(key: str, default: float) -> float:
            value = extra.get(key, default)
            return value if isinstance(value, (int, float)) else default

        def _text(key: str, default: str) -> str:
            value = extra.get(key, default)
            return value if isinstance(value, str) else default

        self._momentum = _num("momentum", 0.0)
        self._velocity = {}
        self._activation = _text("activation", "tanh")
        self._lr = _num("learning_rate", 0.01)
        self._grad_clip = _num("grad_clip", 0.0)
        self._reference_aligned = False

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry (its only layer source)."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self._layers = layers
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Adopt the bound predictive-settling + goodness semantics.

        The composed system's settle is the layered loop (top-down
        prediction, bottom-up correction, output beta-nudged after the
        loop) and its credit differentiates the layer-local goodness
        contrast over the settled acts. When the bound system declares
        exactly that over a plain dense stack, the kernel mirrors it step
        for step; anything else stays unaligned and the parity gate
        keeps the reference rung.
        """
        credit_cfg = getattr(getattr(system, "credit", None), "config", None)
        dynamics_cfg = getattr(getattr(system, "dynamics", None), "config", None)
        if str(getattr(credit_cfg, "local_objective", "")) != "ff":
            return
        if str(getattr(dynamics_cfg, "dynamics_type", "")) != "predictive_settling":
            return
        params = getattr(system.geometry, "params", None)
        if params is None or len(params) != 2 * len(self._layers):
            return
        for module in getattr(system.geometry, "_layers", []) or []:
            name = type(module).__name__.lower()
            if name in {"relu", "tanh", "silu", "gelu"}:
                self._activation = name
                break
        self._settle_steps = int(getattr(dynamics_cfg, "max_steps", 10))
        self._settle_step_size = min(
            float(getattr(dynamics_cfg, "step_size", 0.1)), 0.5
        )
        self._nudge_beta = float(getattr(dynamics_cfg, "beta", 0.5))
        self._readout_error = bool(getattr(credit_cfg, "readout_error", False))
        self._reference_aligned = True

    def _extract_layers(self, geometry) -> list[LinearView]:
        return linear_views(geometry)

    def _init_acts(self, x: Tensor) -> list[Tensor]:
        """Feedforward init activations over the bound stack."""
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)
        acts: list[Tensor] = [x]
        h = x
        for i, layer in enumerate(self._layers):
            act = self._activation if i < len(self._layers) - 1 else "none"
            h = pc_prediction_triton(h, layer.weight, layer.bias, act)
            acts.append(h)
        return acts

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """The bound system's forward surface: the free-phase settle
        (composed ``System.forward`` is ``run_forward`` — settle, then
        read out)."""
        if not self._reference_aligned:
            raise RuntimeError(
                "PCKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        acts = self._settle_acts(x, None)
        return acts[-1], acts

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step over the settled goodness contrast."""
        if not self._reference_aligned:
            raise RuntimeError(
                "PCKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        return self._train_step_reference(x, y)

    def _settle_acts(self, x: Tensor, target: Tensor | None) -> list[Tensor]:
        """Layered predictive settle, mirroring the reference dynamics:
        feedforward init, ``max_steps`` top-down/bottom-up iterations
        (weights only, input clamped), output beta-nudged after the loop.
        Differentiable wrt the layer weights (the goodness objective's
        autograd flows through the init pass and every iteration).
        """
        acts = self._init_acts(x)
        # Transposed-contiguous weights once per settle (the settle loop
        # otherwise re-copies W.T on every iteration).
        weights_t = [layer.weight.T.contiguous() for layer in self._layers]
        for _ in range(self._settle_steps):
            new_acts: list[Tensor] = [acts[0]]
            for i, layer in enumerate(self._layers):
                h_upper = acts[i + 1]
                error = acts[i] - pc_prediction_triton(
                    h_upper, weights_t[i], None, "none"
                )
                new_acts.append(
                    h_upper
                    + self._settle_step_size
                    * pc_prediction_triton(error, layer.weight, None, "none")
                )
            acts = new_acts
        if target is not None:
            from computronium.ontology._settle_kernel import nudged_output

            acts = [
                *acts[:-1],
                nudged_output(acts[-1], target.to(self._device), self._nudge_beta),
            ]
        return acts

    def _train_step_reference(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """One step of the bound credit's goodness objective over settled acts."""
        if x.dim() > 2:
            x = x.view(x.size(0), -1)
        x = x.to(device=self._device, dtype=self._dtype)
        y = y.to(device=self._device)
        free_acts = self._settle_acts(x, None)
        nudged_acts = self._settle_acts(x, y)
        total = torch.zeros((), device=x.device, dtype=x.dtype)
        for free_act, nudged_act in zip(free_acts[1:], nudged_acts[1:], strict=True):
            total = total + free_act.pow(2).mean() - nudged_act.pow(2).mean()
        if self._readout_error:
            total = torch.add(
                total, torch.nn.functional.cross_entropy(free_acts[-1], y)
            )
        weights = [layer.weight for layer in self._layers]
        grads = torch.autograd.grad(total, weights, allow_unused=True)
        gradients = {
            f"layers.{i}.weight": (g if g is not None else torch.zeros_like(w))
            for i, (w, g) in enumerate(zip(weights, grads, strict=True))
        }
        gradients = clip_global_norm(gradients, self._grad_clip)
        with torch.no_grad():
            for i, layer in enumerate(self._layers):
                name = f"layers.{i}.weight"
                layer.weight.sub_(
                    self._lr
                    * heavy_ball(
                        self._velocity,
                        name,
                        layer.weight,
                        gradients[name],
                        self._momentum,
                    )
                )
            acc = (free_acts[-1].argmax(-1) == y).float().mean().item()
        return {"loss": total.item(), "accuracy": acc}

    def update_weights(self, gradients: dict[str, Tensor], lr: float = 1.0) -> None:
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
        # No state is retained between steps: the settled acts are local
        # to ``train_step``.
        return {
            "params_mb": total_params * 4 / 1e6,
            "states_mb": 0.0,
            "activations_mb": None,
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        """Return the most recent settle loop's telemetry, if any."""
        return self._last_settle_telemetry


def _apply_activation(x: Tensor, activation: str) -> Tensor:
    if activation == "relu":
        return torch.relu(x)
    if activation == "silu":
        return torch.nn.functional.silu(x)
    if activation == "tanh":
        return torch.tanh(x)
    if activation == "gelu":
        return torch.nn.functional.gelu(x)
    return torch.tanh(x)


# Triton kernels for fused PC operations
try:  # ruff: ignore[too-many-statements-in-try-clause]
    import triton
    import triton.language as tl
    from triton.language.extra import libdevice

    @triton.jit
    def _pc_prediction_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        mu_ptr,
        W_ptr,
        b_ptr,
        pred_ptr,
        B,
        D_in,
        D_out,
        activation_type,
        BLOCK_B: tl.constexpr,
        BLOCK_D: tl.constexpr,
    ):
        """Compute prediction: act(mu @ W.T + b)

        ``input_precision="ieee"`` is not optional: triton's default for ``tl.dot``
        is TF32 on Ampere and later, which puts this kernel ~1e-2 away from the
        fp32 expression it claims to compute (cosine 1.0, max_abs_diff 1.6e-2).
        The Muon kernels in ``triton_kernels`` carry the same directive for the
        same reason.
        """
        pid_b = tl.program_id(0)
        pid_d = tl.program_id(1)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)
        offs_d = pid_d * BLOCK_D + tl.arange(0, BLOCK_D)

        mask_b = offs_b < B
        mask_d = offs_d < D_out

        acc = tl.zeros((BLOCK_B, BLOCK_D), dtype=tl.float32)
        for k in range(0, D_in, BLOCK_D):
            offs_k = k + tl.arange(0, BLOCK_D)
            mask_k = offs_k < D_in

            mu_tile = tl.load(
                mu_ptr + offs_b[:, None] * D_in + offs_k[None, :],
                mask=mask_b[:, None] & mask_k[None, :],
                other=0.0,
            )
            W_tile = tl.load(
                W_ptr + offs_d[:, None] * D_in + offs_k[None, :],
                mask=mask_d[:, None] & mask_k[None, :],
                other=0.0,
            )
            acc += tl.dot(mu_tile, tl.trans(W_tile), input_precision="ieee")

        # Add bias
        if b_ptr is not None:
            bias = tl.load(b_ptr + offs_d, mask=mask_d, other=0.0)
            acc += bias[None, :]

        # Apply activation
        if activation_type == 0:  # ReLU
            pred = tl.maximum(acc, 0.0)
        elif activation_type == 1:  # SiLU
            sig = tl.sigmoid(acc)
            pred = acc * sig
        elif activation_type == 2:  # Tanh
            pred = libdevice.tanh(acc)
        elif activation_type == 3:  # GELU
            cdf = 0.5 * (1.0 + libdevice.erf(acc * 0.7071067811865475))  # pyright: ignore[reportOperatorIssue] — Triton DSL values are untyped
            pred = acc * cdf  # pyright: ignore[reportOperatorIssue] — Triton DSL values are untyped
        else:  # 4 == identity (no activation)
            pred = acc

        tl.store(
            pred_ptr + offs_b[:, None] * D_out + offs_d[None, :],
            pred,
            mask=mask_b[:, None] & mask_d[None, :],
        )

    HAS_TRITON_PC = True
except ImportError:
    HAS_TRITON_PC = False


_ACT_TYPE = {"relu": 0, "silu": 1, "tanh": 2, "gelu": 3, "none": 4}


def _torch_prediction(
    mu: Tensor, weight: Tensor, bias: Tensor | None, activation: str
) -> Tensor:
    """The torch expression the prediction kernel replaces (fallback path)."""
    out = torch.nn.functional.linear(mu, weight, bias)
    if activation == "none":
        return out
    return _apply_activation(out, activation)


def _activation_derivative(z: Tensor, activation: str) -> Tensor:
    """Derivative of the kernel's activations at pre-activation ``z``."""
    match activation:
        case "relu":
            return (z > 0).to(z.dtype)
        case "silu":
            sig = torch.sigmoid(z)
            return sig * (1.0 + z * (1.0 - sig))
        case "tanh":
            return 1.0 - torch.tanh(z).pow(2)
        case "gelu":
            cdf = 0.5 * (1.0 + torch.erf(z * 0.7071067811865475))
            pdf = torch.exp(-z * z * 0.5) * 0.3989422804014327
            return cdf + z * pdf
        case _:
            return torch.ones_like(z)


class _PcPredictionFn(torch.autograd.Function):
    """Prediction kernel with an analytic backward.

    Forward launches ``_pc_prediction_kernel``; backward recomputes the
    pre-activation with one torch linear and applies the activation
    derivative table, so autograd.grad over the bound settle sees exact
    gradients wrt input, weight, and bias.
    """

    @staticmethod
    def forward(ctx, mu, weight, bias, act_type):  # type: ignore[no-untyped-def]
        mu_c = mu.contiguous()
        weight_c = weight.contiguous()
        bias_c = bias.contiguous() if bias is not None else None
        out = torch.empty(
            mu.shape[0], weight.shape[0], device=mu.device, dtype=mu.dtype
        )
        BLOCK_B = BLOCK_D = 32
        grid = (
            (mu.shape[0] + BLOCK_B - 1) // BLOCK_B,
            (weight.shape[0] + BLOCK_D - 1) // BLOCK_D,
        )
        _pc_prediction_kernel[grid](
            mu_c,
            weight_c,
            bias_c,
            out,
            mu.shape[0],
            mu.shape[1],
            weight.shape[0],
            act_type,
            BLOCK_B=BLOCK_B,  # type: ignore[arg-type]
            BLOCK_D=BLOCK_D,  # type: ignore[arg-type]
        )
        saved = [mu.detach(), weight.detach()]
        if bias is not None:
            saved.append(bias.detach())
        ctx.save_for_backward(*saved)
        ctx.act_type = act_type
        ctx.has_bias = bias is not None
        return out

    @staticmethod
    def backward(ctx, grad_out):  # type: ignore[no-untyped-def]
        saved = list(ctx.saved_tensors)
        has_bias = ctx.has_bias
        mu, weight = saved[0], saved[1]
        bias = saved[2] if has_bias else None
        activation = next(
            name for name, code in _ACT_TYPE.items() if code == ctx.act_type
        )
        z = torch.nn.functional.linear(mu, weight, bias)
        gz = grad_out * _activation_derivative(z, activation)
        grad_mu = gz @ weight
        grad_weight = gz.T @ mu
        grad_bias = gz.sum(dim=0) if has_bias else None
        return grad_mu, grad_weight, grad_bias, None


def pc_prediction_triton(
    mu: Tensor, weight: Tensor, bias: Tensor | None, activation: str
) -> Tensor:
    """Compute ``act(mu @ W.T + b)`` — the PC prediction op.

    Args:
        mu: ``[B, D_in]`` input activations.
        weight: ``[D_out, D_in]`` forward weight.
        bias: ``[D_out]`` bias or ``None``.
        activation: ``relu|silu|tanh|gelu|none`` (unknown falls back to the
            torch path, which mirrors ``_apply_activation`` semantics).

    Returns:
        ``[B, D_out]`` predictions (differentiable on the kernel path).
    """
    act_type = _ACT_TYPE.get(activation)
    if not HAS_TRITON_PC or act_type is None or not mu.is_cuda or not weight.is_cuda:
        return _torch_prediction(mu, weight, bias, activation)
    return _PcPredictionFn.apply(mu, weight, bias, act_type)


__all__ = ["HAS_TRITON_PC", "PCKernelBackend", "pc_prediction_triton"]
