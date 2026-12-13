"""Forward-Forward / PEPITA kernel backends (bound mirrors).

Each backend binds to a composed system and mirrors its credit's step:
FF the goodness objective over free/nudged acts (goodness values launch
as a standalone triton kernel behind an autograd wrapper), PEPITA the
modulated second pass (the error projection launches the FA feedback
kernel).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch
from torch import Tensor

from computronium.acceleration.fa_kernels import fa_feedback_projection_triton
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


def _cfg_float(config: KernelConfig, key: str, default: float) -> float:
    """Extract float from config.extra with default."""
    val = config.extra.get(key, default)
    return float(val)  # type: ignore[return-value]


def _cfg_str(config: KernelConfig, key: str, default: str) -> str:
    """Extract str from config.extra with default."""
    val = config.extra.get(key, default)
    return str(val)  # type: ignore[return-value]


class FFKernelBackend:
    """Forward-Forward kernel backend.

    Implements the Forward-Forward algorithm with positive/negative passes
    and goodness-based contrastive updates.
    """

    name = AlgorithmFamily.FF
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = False
    requires_settle = False
    memory_complexity = "O(1)"
    available = True
    complexity_verified = (
        False  # bound step retains the autograd graph; depth ladder pending
    )
    locality_level = LocalityLevel.FORWARD_ONLY
    supports_momentum = True

    def __init__(self) -> None:
        self._config: KernelConfig | None = None
        self._layers: list[LinearView] = []
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._activation: torch.nn.Module = torch.nn.ReLU()
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._lr: float = 0.01
        self._grad_clip: float = 0.0
        self._reference_aligned: bool = False
        self._nudge_beta: float = 0.5
        self._readout_error: bool = False

    def initialize(self, config: KernelConfig) -> None:
        """Initialize backend with configuration."""
        self._config = config
        is_cuda = config.hardware in {HardwareTarget.CUDA, HardwareTarget.TRITON}
        self._device = torch.device("cuda" if is_cuda else "cpu")
        self._dtype = config.dtype

        self._lr = _cfg_float(config, "learning_rate", 0.01)
        self._grad_clip = _cfg_float(config, "grad_clip", 0.0)
        self._reference_aligned = False
        self._activation = get_activation(_cfg_str(config, "activation", "relu"))
        self._momentum = _cfg_float(config, "momentum", 0.0)
        self._velocity = {}

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry (its only layer source)."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self._layers = layers
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Adopt the bound credit's goodness-objective semantics.

        The composed system's ``LocalGoodnessCredit`` (ff objective) steps
        on ``sum(mean(free^2) - mean(nudged^2))`` under instantaneous
        dynamics, whose nudged state beta-nudges only the output. When the
        bound system declares exactly that (ff objective, no gain
        control), the kernel mirrors it step for step; anything else
        stays unaligned and the parity gate keeps the reference rung.
        """
        credit_cfg = getattr(getattr(system, "credit", None), "config", None)
        if str(getattr(credit_cfg, "local_objective", "")) != "ff":
            return
        dynamics_cfg = getattr(getattr(system, "dynamics", None), "config", None)
        if str(getattr(dynamics_cfg, "gain_control", "none")) != "none":
            return
        self._nudge_beta = float(getattr(dynamics_cfg, "beta", 0.5))
        self._readout_error = bool(getattr(credit_cfg, "readout_error", False))
        self._reference_aligned = True

    def _extract_layers(self, geometry) -> list[LinearView]:
        return linear_views(geometry)

    def _train_step_reference(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """One step of the bound credit's goodness objective."""
        from computronium.ontology._settle_kernel import nudged_output

        y = y.to(device=self._device)
        _, free_acts = self._forward_layers(x)
        nudged_acts = [
            *free_acts[:-1],
            nudged_output(free_acts[-1], y, self._nudge_beta),
        ]
        total = torch.zeros((), device=x.device, dtype=x.dtype)
        for free_act, nudged_act in zip(free_acts[1:], nudged_acts[1:], strict=True):
            total += ff_goodness_triton(free_act, nudged_act).sum() / free_act.numel()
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

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step of the bound goodness objective."""
        if not self._reference_aligned:
            raise RuntimeError(
                "FFKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        return self._train_step_reference(self._flatten(x), y)

    def _flatten(self, x: Tensor) -> Tensor:
        x = x.to(device=self._device, dtype=self._dtype)
        return x.view(x.size(0), -1) if x.dim() > 2 else x

    def _forward_layers(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """Forward through all layers."""
        activations: list[Tensor] = [x]
        h = x

        for i, layer in enumerate(self._layers):
            h = layer(h)
            if i < len(self._layers) - 1:
                h = self._activation(h)
            activations.append(h)

        return activations[-1], activations

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """Standard forward (for inference)."""
        if not self._layers:
            raise RuntimeError(
                "FFKernelBackend is not bound to a system; "
                "call bind_system(system) first"
            )
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)
        return self._forward_layers(x)

    def update_weights(self, gradients: dict[str, Tensor], lr: float) -> None:
        """Apply weight updates."""
        with torch.no_grad():
            for name, grad in gradients.items():
                if "weight" in name:
                    layer_idx = int(name.split(".")[1])
                    param = self._layers[layer_idx].weight
                    param.add_(
                        lr
                        * heavy_ball(self._velocity, name, param, grad, self._momentum)
                    )
                elif "bias" in name:
                    layer_idx = int(name.split(".")[1])
                    bias = self._layers[layer_idx].bias
                    if bias is not None:
                        bias.add_(
                            lr
                            * heavy_ball(
                                self._velocity, name, bias, grad, self._momentum
                            )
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


class PEPITAKernelBackend:
    """PEPITA kernel backend.

    Error-modulated forward-forward with fixed feedback matrix.
    """

    name = AlgorithmFamily.PEPITA
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = False
    requires_settle = False
    memory_complexity = "O(1)"
    available = True
    complexity_verified = (
        False  # bound step retains the autograd graph; depth ladder pending
    )
    locality_level = LocalityLevel.FORWARD_ONLY
    supports_momentum = True

    def __init__(self) -> None:
        self._config: KernelConfig | None = None
        self._layers: list[LinearView] = []
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._activation: torch.nn.Module = torch.nn.ReLU()
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._lr: float = 0.01
        self._grad_clip: float = 0.0
        self._reference_aligned: bool = False
        self._reference_feedback: Tensor | None = None
        self._gamma: float = 0.05
        self._credit_grad_clip: float = 1.0

    def initialize(self, config: KernelConfig) -> None:
        """Initialize backend with configuration."""
        self._config = config
        is_cuda = config.hardware in {HardwareTarget.CUDA, HardwareTarget.TRITON}
        self._device = torch.device("cuda" if is_cuda else "cpu")
        self._dtype = config.dtype

        self._activation = get_activation(_cfg_str(config, "activation", "relu"))
        self._momentum = _cfg_float(config, "momentum", 0.0)
        self._velocity = {}
        self._lr = _cfg_float(config, "learning_rate", 0.01)
        self._grad_clip = _cfg_float(config, "grad_clip", 0.0)
        self._reference_aligned = False
        self._reference_feedback = None

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry (its only layer source)."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self._layers = layers
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Clone the bound credit's fixed feedback matrix and scale.

        ``PepitaCredit`` steps on one fixed B (cached on the credit, or
        supplied in its config): ``delta = one_hot - softmax(logits1)``,
        ``x_tilde = x + gamma * delta @ B``, exact autograd grads of the
        second-pass loss. Cloning B at bind makes the kernel reproduce
        that step; anything else stays unaligned and the parity gate
        keeps the reference rung.
        """
        credit = getattr(system, "credit", None)
        credit_cfg = getattr(credit, "config", None)
        if str(getattr(credit_cfg, "credit_type", "")) != "pepita":
            return
        if type(getattr(system, "substrate", None)).__name__ != "DigitalSubstrate":
            return
        params = getattr(system.geometry, "params", None)
        if params is None or len(params) != 2 * len(self._layers):
            return
        in_dim = self._layers[0].weight.shape[1]
        out_dim = self._layers[-1].weight.shape[0]
        b = getattr(credit_cfg, "feedback_matrix", None)
        if b is None:
            modulate = getattr(credit, "_modulated_input", None)
            if not callable(modulate):
                return
            weight = self._layers[0].weight
            modulate(
                torch.zeros(1, in_dim, device=weight.device, dtype=weight.dtype),
                torch.zeros(1, out_dim, device=weight.device, dtype=weight.dtype),
            )
            b = getattr(credit, "_feedback_matrix", None)
        if b is None or b.shape != (out_dim, in_dim):
            return
        weight = self._layers[0].weight
        self._reference_feedback = (
            b.detach().clone().to(device=weight.device, dtype=weight.dtype)
        )
        self._gamma = float(getattr(credit_cfg, "feedback_scale", 0.05))
        self._credit_grad_clip = float(getattr(credit_cfg, "grad_clip", 1.0))
        self._reference_aligned = True

    def _extract_layers(self, geometry) -> list[LinearView]:
        return linear_views(geometry)

    def _train_step_reference(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """One step of the bound credit's modulated second pass."""
        weight_grads, bias_grads, logits1, loss2 = self._reference_gradients(x, y)
        with torch.no_grad():
            for i, layer in enumerate(self._layers):
                w_name = f"layers.{i}.weight"
                layer.weight.sub_(
                    self._lr
                    * heavy_ball(
                        self._velocity,
                        w_name,
                        layer.weight,
                        weight_grads[w_name],
                        self._momentum,
                    )
                )
                if layer.bias is not None:
                    b_name = f"layers.{i}.bias"
                    layer.bias.sub_(
                        self._lr
                        * heavy_ball(
                            self._velocity,
                            b_name,
                            layer.bias,
                            bias_grads[b_name],
                            self._momentum,
                        )
                    )
            acc = (logits1.argmax(-1) == y.to(self._device)).float().mean().item()
        return {"loss": loss2.item(), "accuracy": acc}

    def _reference_gradients(
        self, x: Tensor, y: Tensor
    ) -> tuple[dict[str, Tensor], dict[str, Tensor], Tensor, Tensor]:
        """Second-pass grads: per-param credit clip, then global clip (weights)."""
        x = self._flatten(x)
        y = y.to(device=self._device)
        with torch.no_grad():
            logits1 = self._forward_layers(x)[0]
            float_target = y.is_floating_point() and y.shape == logits1.shape
            if float_target:
                delta = y - logits1
            else:
                delta = self._target(y, logits1) - torch.softmax(logits1, dim=-1)
        if self._reference_feedback is None:
            raise RuntimeError("bound PEPITA step without a cloned feedback matrix")
        x_tilde = x + self._gamma * fa_feedback_projection_triton(
            delta, self._reference_feedback
        )
        logits2 = self._forward_layers(x_tilde)[0]
        if float_target:
            loss2 = torch.nn.functional.mse_loss(logits2, y)
        else:
            loss2 = torch.nn.functional.cross_entropy(logits2, y)
        params = [layer.weight for layer in self._layers] + [
            layer.bias for layer in self._layers if layer.bias is not None
        ]
        grads = torch.autograd.grad(loss2, params, allow_unused=True)
        weight_grads: dict[str, Tensor] = {}
        bias_grads: dict[str, Tensor] = {}
        for i, layer in enumerate(self._layers):
            grad = grads[i]
            weight_grads[f"layers.{i}.weight"] = (
                grad if grad is not None else torch.zeros_like(layer.weight)
            )
        offset = len(self._layers)
        bias_index = 0
        for i, layer in enumerate(self._layers):
            if layer.bias is None:
                continue
            grad = grads[offset + bias_index]
            bias_index += 1
            bias_grads[f"layers.{i}.bias"] = (
                grad if grad is not None else torch.zeros_like(layer.bias)
            )
        weight_grads = {
            name: self._clip_per_param(grad) for name, grad in weight_grads.items()
        }
        return (
            clip_global_norm(weight_grads, self._grad_clip),
            bias_grads,
            logits1,
            loss2,
        )

    def _clip_per_param(self, grad: Tensor) -> Tensor:
        """``PepitaCredit._clip_grads`` per-parameter clip (weights only)."""
        if self._credit_grad_clip <= 0:
            return grad
        norm = grad.norm()
        if norm > self._credit_grad_clip:
            return grad * (self._credit_grad_clip / (norm + 1e-8))
        return grad

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step of the bound modulated second pass."""
        if not self._reference_aligned:
            raise RuntimeError(
                "PEPITAKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        return self._train_step_reference(x, y)

    def _flatten(self, x: Tensor) -> Tensor:
        x = x.to(device=self._device, dtype=self._dtype)
        return x.view(x.size(0), -1) if x.dim() > 2 else x

    def _target(self, y: Tensor, output: Tensor) -> Tensor:
        if y.dim() != 1:
            return y
        one_hot = torch.nn.functional.one_hot(y, num_classes=output.shape[1])
        return one_hot.to(device=output.device, dtype=output.dtype)

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """Plain feedforward pass over the bound stack (parity surface)."""
        if not self._layers:
            raise RuntimeError(
                "PEPITAKernelBackend is not bound to a system; "
                "call bind_system(system) first"
            )
        return self._forward_layers(self._flatten(x))

    def _forward_layers(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        activations: list[Tensor] = [x]
        h = x

        for i, layer in enumerate(self._layers):
            h = layer(h)
            if i < len(self._layers) - 1:
                h = self._activation(h)
            activations.append(h)

        return activations[-1], activations

    def update_weights(self, gradients: dict[str, Tensor], lr: float) -> None:
        with torch.no_grad():
            for name, grad in gradients.items():
                if "weight" in name:
                    layer_idx = int(name.split(".")[1])
                    param = self._layers[layer_idx].weight
                    param.add_(
                        lr
                        * heavy_ball(self._velocity, name, param, grad, self._momentum)
                    )
                elif "bias" in name:
                    layer_idx = int(name.split(".")[1])
                    bias = self._layers[layer_idx].bias
                    if bias is not None:
                        bias.add_(
                            lr
                            * heavy_ball(
                                self._velocity, name, bias, grad, self._momentum
                            )
                        )

    def get_memory_stats(self) -> dict[str, float | None]:
        total_params = sum(
            p.numel() for layer in self._layers for p in layer.parameters()
        )
        fb_mb = 0.0
        if self._reference_feedback is not None:
            fb_mb = self._reference_feedback.numel() * 4 / 1e6
        return {
            "params_mb": total_params * 4 / 1e6,
            "feedback_mb": fb_mb,
            "activations_mb": None,
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        return None


# Register backends for all HardwareTargets


# Triton kernels for fused FF/PEPITA operations
try:  # ruff: ignore[too-many-statements, too-many-statements-in-try-clause]
    import triton
    import triton.language as tl

    @triton.jit
    def _ff_goodness_kernel(
        pos_acts_ptr,
        neg_acts_ptr,
        goodness_ptr,
        threshold,
        B,
        D,
        BLOCK_B: tl.constexpr,
        BLOCK_D: tl.constexpr,
    ):
        """Compute FF goodness: ||pos||^2 - ||neg||^2 - threshold"""
        pid_b = tl.program_id(0)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)

        mask_b = offs_b < B

        pos_norm = tl.zeros((BLOCK_B,), dtype=tl.float32)
        neg_norm = tl.zeros((BLOCK_B,), dtype=tl.float32)

        for i in range(D):
            offs_i = i
            if offs_i < D:
                pos = tl.load(
                    pos_acts_ptr + offs_b * D + offs_i, mask=mask_b, other=0.0
                )
                neg = tl.load(
                    neg_acts_ptr + offs_b * D + offs_i, mask=mask_b, other=0.0
                )
                pos_norm += pos * pos
                neg_norm += neg * neg

        goodness = pos_norm - neg_norm - threshold

        tl.store(goodness_ptr + offs_b, goodness, mask=mask_b)

    HAS_TRITON_FF = True
except ImportError:
    HAS_TRITON_FF = False


class _FfGoodnessFn(torch.autograd.Function):
    """Goodness kernel with its analytic backward.

    Forward launches ``_ff_goodness_kernel`` (per-sample sums of squares);
    backward is the exact derivative of that expression.
    """

    @staticmethod
    def forward(ctx, pos, neg):  # type: ignore[no-untyped-def]
        pos_c = pos.contiguous()
        neg_c = neg.contiguous()
        out = torch.empty(pos.shape[0], device=pos.device, dtype=pos.dtype)
        BLOCK_B = 32
        _ff_goodness_kernel[(pos.shape[0] + BLOCK_B - 1) // BLOCK_B,](
            pos_c,
            neg_c,
            out,
            0.0,
            pos.shape[0],
            pos.shape[1],
            BLOCK_B=BLOCK_B,  # type: ignore[arg-type]
            BLOCK_D=16,  # type: ignore[arg-type]
        )
        ctx.save_for_backward(pos.detach(), neg.detach())
        return out

    @staticmethod
    def backward(ctx, grad_out):  # type: ignore[no-untyped-def]
        pos, neg = ctx.saved_tensors
        upstream = grad_out.unsqueeze(1)
        return 2.0 * pos * upstream, -2.0 * neg * upstream


def ff_goodness_triton(pos: Tensor, neg: Tensor) -> Tensor:
    """Per-sample ``‖pos‖² − ‖neg‖²`` goodness (differentiable).

    Args:
        pos: ``[B, D]`` positive-phase activations.
        neg: ``[B, D]`` negative-phase activations.

    Returns:
        ``[B]`` per-sample goodness values.
    """
    if not HAS_TRITON_FF or not pos.is_cuda or not neg.is_cuda:
        return pos.pow(2).sum(dim=1) - neg.pow(2).sum(dim=1)
    return _FfGoodnessFn.apply(pos, neg)


__all__ = [
    "HAS_TRITON_FF",
    "FFKernelBackend",
    "PEPITAKernelBackend",
    "ff_goodness_triton",
]
