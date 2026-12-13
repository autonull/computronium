"""MEP Kernel Suite: Muon/Dion/Fisher + EP Settle.

Triton-accelerated kernels for MEP presets.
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
from computronium.core.losses import compute_loss
from computronium.core.utils.activations import get_activation

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from computronium.ontology import System


def _cfg_float(config: KernelConfig, key: str, default: float) -> float:
    """Extract float from config.extra with default."""
    val = config.extra.get(key, default)
    return float(val)  # type: ignore[return-value]


class MEPKernelBackend:
    """MEP kernel backend: bound gradient/routing mirror (Muon NS5 via newton_schulz5)."""

    name = AlgorithmFamily.MEP
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = False
    requires_settle = True
    memory_complexity = "O(1)"
    available = True
    complexity_verified = (
        False  # declared class; measured ladder pending (docs/BENCHMARKS.md)
    )
    locality_level = LocalityLevel.EQUILIBRIUM
    supports_momentum = True

    def __init__(self) -> None:
        self._config: KernelConfig | None = None
        self._transition_modules: list[LinearView] = []
        self._lr: float = 0.01
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._activation: torch.nn.Module = torch.nn.Identity()
        self._grad_clip: float = 0.0
        self._nudge_beta: float = 0.0
        self._reference_aligned: bool = False
        self._train_biases: bool = False
        self._loss_fn: Callable[[Tensor, Tensor], Tensor] | None = None
        self._plasticity: object | None = None
        self._context: object | None = None

    def initialize(self, config: KernelConfig) -> None:
        self._config = config
        self._device = torch.device(
            "cuda"
            if config.hardware in {HardwareTarget.CUDA, HardwareTarget.TRITON}
            else "cpu"
        )
        self._dtype = config.dtype

        self._lr = _cfg_float(config, "learning_rate", 0.01)
        self._momentum = _cfg_float(config, "momentum", 0.0)
        self._velocity = {}
        self._grad_clip = _cfg_float(config, "grad_clip", 0.0)
        self._reference_aligned = False

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry.

        ``geometry.transition_modules`` exists but is a *method*, and a
        ``hasattr`` check cannot tell a method from a value: the rung used to
        store the bound method and fail on the first ``for module in ...``. The
        geometry's parameters are the layer stack, so the views are the answer.
        """
        layers = linear_views(system.geometry)
        if layers:
            self._transition_modules = layers
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Adopt the bound instantaneous + gradient semantics.

        The composed system's credit is exact backprop over the plain
        stack (``GradientCredit``: task-loss autograd, biases only under
        ``train_biases``). When the bound system declares exactly that
        over a dense stack, the kernel mirrors it step for step — the
        geometry's own activation and the system's task loss.
        Anything else stays unaligned and the parity gate keeps the
        reference rung.
        """
        credit_cfg = getattr(getattr(system, "credit", None), "config", None)
        dynamics_cfg = getattr(getattr(system, "dynamics", None), "config", None)
        if str(getattr(credit_cfg, "credit_type", "")) != "gradient":
            return
        if str(getattr(dynamics_cfg, "dynamics_type", "")) != "instantaneous":
            return
        topology = str(
            getattr(getattr(system.geometry, "config", None), "topology_type", "") or ""
        )
        if topology not in {"feedforward", ""}:
            return
        params = getattr(system.geometry, "params", None)
        if params is None or len(params) != 2 * len(self._transition_modules):
            return
        for module in getattr(system.geometry, "_layers", []) or []:
            name = type(module).__name__.lower()
            if name in {"relu", "tanh", "silu", "gelu"}:
                self._activation = get_activation(name, default=torch.nn.Identity)
                break
        self._train_biases = bool(getattr(credit_cfg, "train_biases", False))
        self._loss_fn = getattr(system, "loss_fn", None)
        self._nudge_beta = float(getattr(dynamics_cfg, "beta", 0.0))
        # The routing P-axis is constitutive for this coordinate (the
        # dispatch arm selects MEP only under routing plasticity): adopt
        # the bound law + context so the aligned step modulates exactly
        # as the composed pipeline does instead of dropping the axis.
        plasticity = getattr(system, "plasticity", None)
        if (
            type(plasticity).__name__ == "RoutingPlasticity"
            and getattr(system, "context", None) is not None
        ):
            self._plasticity = plasticity
            self._context = getattr(system, "context", None)
        self._reference_aligned = True

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """The bound stack's forward surface: plain chain with the bound
        activation."""
        if not self._reference_aligned:
            raise RuntimeError(
                "MEPKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)
        acts: list[Tensor] = [x]
        h = x
        for i, module in enumerate(self._transition_modules):
            h = module(h)
            if i < len(self._transition_modules) - 1:
                h = self._activation(h)
            acts.append(h)
        return acts[-1], acts

    def _apply_weight_grads(self, clipped: dict[str, Tensor]) -> None:
        """Heavy-ball weight steps at the configured learning rate."""
        for i, module in enumerate(self._transition_modules):
            name = f"transition.{i}.weight"
            module.weight.sub_(
                self._lr
                * heavy_ball(
                    self._velocity,
                    name,
                    module.weight,
                    clipped[name],
                    self._momentum,
                )
            )

    def _apply_bias_grads(
        self, biases: list[Tensor], grads: Sequence[Tensor | None], offset: int
    ) -> None:
        """Heavy-ball bias steps (unclipped, mirroring ``apply_pseudo_gradients``)."""
        for j, bias in enumerate(biases):
            grad = grads[offset + j]
            if grad is None:
                continue
            layer_idx = next(
                i for i, m in enumerate(self._transition_modules) if m.bias is bias
            )
            name = f"transition.{layer_idx}.bias"
            bias.sub_(
                self._lr * heavy_ball(self._velocity, name, bias, grad, self._momentum)
            )

    def _modulated_nudged_acts(
        self, acts: list[Tensor], output: Tensor, nudged: Tensor, x: Tensor
    ) -> list[Tensor]:
        """Pipeline order for the bound routing law: ψ steps once (FREE
        phase, reads the input activation), then the nudged acts are
        modulated. Routing modulation reads gate_logits only —
        deterministic in x."""
        from computronium.state import CompositeState

        plasticity = self._plasticity
        if plasticity is None:
            return [*acts[:-1], nudged]
        psi = plasticity.initial_psi(  # type: ignore[attr-defined]
            self._context, batch_size=x.shape[0]
        )
        z = CompositeState(
            activity={"x": acts[0], "y": output, "h": acts[-2]},
            plastic=psi,
            substrate={},
        )
        stepped = plasticity.step(psi, z, self._context)  # type: ignore[attr-defined]
        modulated = plasticity.modulate(  # type: ignore[attr-defined]
            [*acts[:-1], nudged], stepped, None
        )
        return modulated

    def _train_step_reference(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """One step of exact task-loss autograd over the bound stack:
        weight grads global-norm clipped, bias grads (``train_biases``
        only) unclipped, heavy ball throughout — the euclidean update's
        order over ``GradientCredit``'s pseudo-gradients, differentiated
        at the dynamics-nudged output (the pipeline's NUDGED phase)."""
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)
        y = y.to(device=self._device)
        output, acts = self.forward(x)
        from computronium.ontology._settle_kernel import nudged_output

        nudged = nudged_output(output, y, self._nudge_beta)
        loss_output = nudged
        if self._plasticity is not None:
            loss_output = self._modulated_nudged_acts(acts, output, nudged, x)[-1]
        loss = compute_loss(self._loss_fn, loss_output, y)
        weights = [m.weight for m in self._transition_modules]
        biases = [m.bias for m in self._transition_modules if m.bias is not None]
        targets: list[Tensor] = list(weights)
        if self._train_biases:
            targets.extend(biases)
        grads = torch.autograd.grad(loss, targets, allow_unused=True)
        weight_grads = {
            f"transition.{i}.weight": (
                grads[i] if grads[i] is not None else torch.zeros_like(w)
            )
            for i, w in enumerate(weights)
        }
        clipped = clip_global_norm(weight_grads, self._grad_clip)
        with torch.no_grad():
            self._apply_weight_grads(clipped)
            if self._train_biases:
                self._apply_bias_grads(biases, grads, len(weights))
            target = y.argmax(-1) if y.dim() > 1 else y
            acc = (output.argmax(-1) == target).float().mean().item()
        return {"loss": loss.item(), "accuracy": acc}

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using MEP contrastive learning."""
        if not self._reference_aligned:
            raise RuntimeError(
                "MEPKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        return self._train_step_reference(x, y)

    def _apply_gradient(self, idx: int, attr: str, grad: Tensor, lr: float) -> None:
        """Apply gradient to module weight or bias."""
        module = self._transition_modules[idx]
        if hasattr(module, attr):
            tensor = getattr(module, attr)  # type: ignore[attr-defined]
            if tensor is not None:
                name = f"transition.{idx}.{attr}"
                tensor.add_(
                    lr * heavy_ball(self._velocity, name, tensor, grad, self._momentum)
                )

    def update_weights(self, gradients: dict[str, Tensor], lr: float = 1.0) -> None:
        with torch.no_grad():
            for name, grad in gradients.items():
                if "weight" in name:
                    parts = name.split(".")
                    if parts[0] == "transition":
                        idx = int(parts[1])
                        self._apply_gradient(idx, "weight", grad, lr)
                elif "bias" in name:
                    parts = name.split(".")
                    if parts[0] == "transition":
                        idx = int(parts[1])
                        self._apply_gradient(idx, "bias", grad, lr)

    def get_memory_stats(self) -> dict[str, float | None]:
        total_params = sum(
            p.numel() for m in self._transition_modules for p in m.parameters()
        )
        return {
            "params_mb": total_params * 4 / 1e6,
            "states_mb": 0.0,
            "activations_mb": None,
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        """The bound MEP step is instantaneous autograd; no settle loop runs."""
        return None


# Register backends for all HardwareTargets


__all__ = ["MEPKernelBackend"]
