"""Predictive Coding Kernel Backend.

Graph-parallel inference + PCN loss kernels.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch
from torch import Tensor

from computronium.acceleration.contrastive_primitives import (
    batched_outer_product,
    contrastive_delta,
    predictive_coding_inference_step,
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
from computronium.core.losses import one_hot_like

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
        self._infer_steps: int = 10
        self._eta_infer: float = 0.1
        self._eta_weight: float = 0.01
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._activation: str = "tanh"
        self._mu: list[Tensor] | None = None  # State estimates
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

        self._infer_steps = int(_num("infer_steps", 10))
        self._eta_infer = _num("eta_infer", 0.1)
        self._eta_weight = _num("eta_weight", 0.01)
        self._momentum = _num("momentum", 0.0)
        self._velocity = {}
        self._activation = _text("activation", "tanh")
        self._lr = _num("learning_rate", 0.01)
        self._grad_clip = _num("grad_clip", 0.0)
        self._reference_aligned = False

    def set_model_ref(
        self,
        layers: list[LinearView],
        activation: str | None = None,
    ) -> None:
        self._layers = layers
        if activation is not None:
            self._activation = activation

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self.set_model_ref(layers)
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Adopt the bound predictive-settling + goodness semantics.

        The composed system's settle is the layered loop (top-down
        prediction, bottom-up correction, output beta-nudged after the
        loop) and its credit differentiates the layer-local goodness
        contrast over the settled acts. When the bound system declares
        exactly that over a plain dense stack, the kernel mirrors it step
        for step; anything else keeps the legacy PCN path and the parity
        gate decides.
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
            h = layer(h)
            if i < len(self._layers) - 1:
                h = _apply_activation(h, self._activation)
            acts.append(h)
        return acts

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """The bound system's forward surface: plain stack when unbound,
        the free-phase settle when reference-aligned (composed
        ``System.forward`` is ``run_forward`` — settle, then read out)."""
        if self._reference_aligned:
            acts = self._settle_acts(x, None)
            return acts[-1], acts
        acts = self._init_acts(x)
        return acts[-1], acts

    def _settle_acts(self, x: Tensor, target: Tensor | None) -> list[Tensor]:
        """Layered predictive settle, mirroring the reference dynamics:
        feedforward init, ``max_steps`` top-down/bottom-up iterations
        (weights only, input clamped), output beta-nudged after the loop.
        Differentiable wrt the layer weights (the goodness objective's
        autograd flows through the init pass and every iteration).
        """
        acts = self._init_acts(x)
        for _ in range(self._settle_steps):
            new_acts: list[Tensor] = [acts[0]]
            for i, layer in enumerate(self._layers):
                h_upper = acts[i + 1]
                error = acts[i] - h_upper @ layer.weight
                new_acts.append(
                    h_upper + self._settle_step_size * (error @ layer.weight.T)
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

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using PC contrastive learning."""
        if self._reference_aligned:
            return self._train_step_reference(x, y)
        # Free phase
        free_mu, _ = self.settle(x, y=None)
        # Nudged phase
        nudged_mu, telemetry = self.settle(x, y=y)
        # Compute weight updates
        gradients = self.backward(x, free_mu, nudged_mu)
        # Apply updates
        self.update_weights(gradients, self._eta_weight)
        # Return metrics
        with torch.no_grad():
            output = nudged_mu[-1]
            loss = telemetry.get("final_error", 0.0)
            acc = (
                (output.argmax(-1) == y).float().mean().item() if y is not None else 0.0
            )
        return {"loss": loss, "accuracy": acc}

    def init_states(self, x: Tensor) -> list[Tensor]:
        """Initialize state estimates (mu) for all layers."""
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)

        mu = [x]
        h = x

        for i, layer in enumerate(self._layers):
            h = layer(h)
            if i < len(self._layers) - 1:
                h = _apply_activation(h, self._activation)
            mu.append(h)

        self._mu = mu
        return mu

    def settle(
        self,
        x: Tensor,
        y: Tensor | None = None,
        steps: int | None = None,
    ) -> tuple[list[Tensor], dict[str, float]]:
        """Run inference to settle states (minimize prediction error).

        Args:
            x: Input
            y: Target (for clamped phase)
            steps: Number of inference steps

        Returns:
            (settled_states, telemetry)
        """
        if self._mu is None:
            self.init_states(x)
        mu = self._mu if self._mu is not None else []

        # Clamp output to target if provided
        if y is not None:
            mu[-1] = one_hot_like(y, mu[-1])

        infer_steps = steps or self._infer_steps
        W = [layer.weight.data for layer in self._layers]
        b = [
            layer.bias.data if layer.bias is not None else None
            for layer in self._layers
        ]

        telemetry = {"steps": infer_steps, "converged": False, "final_error": 0.0}
        prev_energy = float("inf")

        for step in range(infer_steps):
            mu = predictive_coding_inference_step(
                mu, x, W, b, self._eta_infer, activation=self._activation
            )
            self._mu = mu

            # Check convergence via energy
            if step % 5 == 0:
                energy = self.compute_energy(x)
                if step > 0 and abs(energy - prev_energy) < 1e-6:
                    telemetry["converged"] = True
                    telemetry["steps"] = step + 1
                    break

        telemetry["final_error"] = self.compute_energy(x)
        self._last_settle_telemetry = telemetry
        return mu, telemetry

    def compute_energy(self, x: Tensor) -> float:
        """Compute total prediction error (energy).

        Standard PCN energy: each non-input state is compared to its prediction
        from the layer below, ``E = sum_i 0.5 * ||mu_i - f(mu_{i-1} W_{i-1})||^2``.
        """
        if self._mu is None:
            return 0.0

        energy = 0.0
        mu = self._mu
        W = [layer.weight.data for layer in self._layers]

        for i in range(1, len(mu)):
            layer = self._layers[i - 1]
            pred = _apply_activation(mu[i - 1] @ W[i - 1].T, self._activation)
            if layer.bias is not None:
                pred += layer.bias.data
            energy += 0.5 * (mu[i] - pred).pow(2).sum().item()

        return energy

    def backward(
        self,
        x: Tensor,
        free_mu: list[Tensor],
        nudged_mu: list[Tensor],
    ) -> dict[str, Tensor]:
        """Compute weight updates from free and nudged phases.

        Contrastive update: each weight W_{l-1} is driven by the prediction
        error at layer l (``mu_l - f(mu_{l-1} W_{l-1} + b)``); the free and
        nudged errors are contrasted. Matches the inference primitive's
        convention (predict layer i from layer i-1 via ``W[i-1]``).

        Returns:
            Weight deltas for all layers
        """
        weight_deltas: dict[str, Tensor] = {}
        L = len(self._layers)

        for layer_idx in range(1, L + 1):
            layer = self._layers[layer_idx - 1]
            # Error at layer l predicts mu_l from mu_{l-1} via W[l-1].
            free_pre = free_mu[layer_idx - 1]
            free_pred = _apply_activation(
                free_pre @ layer.weight.data.T, self._activation
            )
            if layer.bias is not None:
                free_pred += layer.bias.data
            free_error = free_mu[layer_idx] - free_pred

            nudged_pre = nudged_mu[layer_idx - 1]
            nudged_pred = _apply_activation(
                nudged_pre @ layer.weight.data.T, self._activation
            )
            if layer.bias is not None:
                nudged_pred += layer.bias.data
            nudged_error = nudged_mu[layer_idx] - nudged_pred

            # Weight delta for W[l-1] [D_l, D_{l-1}]
            free_grad = batched_outer_product(free_pre, free_error)
            nudged_grad = batched_outer_product(nudged_pre, nudged_error)
            delta = self._eta_weight * contrastive_delta(
                free_grad, nudged_grad, beta=1.0
            )
            weight_deltas[f"layers.{layer_idx - 1}.weight"] = delta

            if layer.bias is not None:
                weight_deltas[f"layers.{layer_idx - 1}.bias"] = self._eta_weight * (
                    nudged_error.mean(dim=0) - free_error.mean(dim=0)
                )

        return weight_deltas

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
        mu_mb = 0.0
        if self._mu is not None:
            mu_mb = sum(m.numel() for m in self._mu) * 4 / 1e6
        return {
            "params_mb": total_params * 4 / 1e6,
            "states_mb": mu_mb,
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

    from computronium.acceleration import grid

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
        else:
            pred = tl.maximum(acc, 0.0)

        tl.store(
            pred_ptr + offs_b[:, None] * D_out + offs_d[None, :],
            pred,
            mask=mask_b[:, None] & mask_d[None, :],
        )

    @triton.jit
    def _pc_error_update_kernel(
        mu_ptr,
        pred_ptr,
        mu_new_ptr,
        eta_infer,
        activation_type,
        B,
        D,
        BLOCK_B: tl.constexpr,
        BLOCK_D: tl.constexpr,
    ):
        """PCN inference step: mu = mu - eta * (mu - pred) * act_deriv(mu)"""
        pid_b = tl.program_id(0)
        pid_d = tl.program_id(1)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)
        offs_d = pid_d * BLOCK_D + tl.arange(0, BLOCK_D)

        mask_b = offs_b < B
        mask_d = offs_d < D

        mu = tl.load(
            mu_ptr + offs_b[:, None] * D + offs_d[None, :],
            mask=mask_b[:, None] & mask_d[None, :],
            other=0.0,
        )
        pred = tl.load(
            pred_ptr + offs_b[:, None] * D + offs_d[None, :],
            mask=mask_b[:, None] & mask_d[None, :],
            other=0.0,
        )

        error = mu - pred

        # Activation derivative
        if activation_type == 0:  # ReLU
            deriv = (mu > 0).to(tl.float32)
        elif activation_type == 1:  # SiLU
            sig = tl.sigmoid(mu)
            deriv = sig * (1.0 + mu * (1.0 - sig))  # pyright: ignore[reportOperatorIssue] — Triton DSL
        elif activation_type == 2:  # Tanh
            deriv = 1.0 - libdevice.tanh(mu) * libdevice.tanh(mu)  # pyright: ignore[reportOperatorIssue] — Triton DSL
        elif activation_type == 3:  # GELU
            cdf = 0.5 * (1.0 + libdevice.erf(mu * 0.7071067811865475))  # pyright: ignore[reportOperatorIssue] — Triton DSL
            pdf = libdevice.exp(-mu * mu * 0.5) * 0.3989422804014327  # pyright: ignore[reportOperatorIssue] — Triton DSL
            deriv = cdf + mu * pdf  # pyright: ignore[reportOperatorIssue] — Triton DSL
        else:
            deriv = (mu > 0).to(tl.float32)

        mu_new = mu - eta_infer * error * deriv

        tl.store(
            mu_new_ptr + offs_b[:, None] * D + offs_d[None, :],
            mu_new,
            mask=mask_b[:, None] & mask_d[None, :],
        )

    @triton.jit
    def _pc_contrastive_update_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        pre_free_ptr,
        post_free_ptr,
        pre_nudged_ptr,
        post_nudged_ptr,
        delta_ptr,
        B,
        D_in,
        D_out,
        beta,
        lr,
        BLOCK_IN: tl.constexpr,
        BLOCK_OUT: tl.constexpr,
    ):
        """Contrastive weight update for PC: dW = lr * (nudged - free) / beta.

        Launch with ``grid = (cdiv(D_out, BLOCK_OUT), cdiv(D_in, BLOCK_IN))`` — the
        grid is row-major over ``delta``'s own ``[D_out, D_in]`` layout. The
        transposed order looks plausible and silently writes nothing when
        ``D_in`` is not a multiple of ``BLOCK_IN``.
        """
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

    HAS_TRITON_PC = True
except ImportError:
    HAS_TRITON_PC = False


__all__ = ["HAS_TRITON_PC", "PCKernelBackend"]
