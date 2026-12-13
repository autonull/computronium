"""EqProp kernel backend (bound mirror).

Binds to a composed system's geometry and mirrors its energy-minimization
settle + thermodynamic-contrast step for the KernelRegistry.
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
from computronium.acceleration.triton_kernels import TritonEqPropOps
from computronium.core.utils.activations import get_activation

if TYPE_CHECKING:
    from computronium.ontology import System


class EqPropKernelBackend:
    """Bound EqProp mirror: substrate-kernel settle + contrast step."""

    name = AlgorithmFamily.EQPROP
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
        self._layers: list[LinearView] = []
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._lr: float = 0.01
        self._settle_steps: int = 30
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._grad_clip: float = 0.0
        self._reference_aligned: bool = False
        self._activation: torch.nn.Module = torch.nn.Identity()
        self._settle_step_size: float = 0.1
        self._nudge_beta: float = 0.5
        self._credit_beta: float = 0.5
        self._convergence_threshold: float = 1e-3
        self._convergence_start: int = 5
        self._compiled: bool = True
        self._compiled_chunk_size: int = 5
        self._residual: bool = False
        self._max_energy: float = 0.0
        self._last_settle_telemetry: dict[str, object] | None = None

    def initialize(self, config: KernelConfig) -> None:
        """Initialize backend with configuration."""
        self._config = config
        is_cuda = config.hardware in {HardwareTarget.CUDA, HardwareTarget.TRITON}
        self._device = torch.device("cuda" if is_cuda else "cpu")
        self._dtype = config.dtype

        extra = config.extra

        def _num(key: str, default: float) -> float:
            value = extra.get(key, default)
            return value if isinstance(value, (int, float)) else default

        self._lr = _num("lr", _num("learning_rate", 0.01))
        self._settle_steps = int(_num("max_steps", config.settle_steps))
        self._momentum = _num("momentum", 0.0)
        self._velocity = {}
        self._grad_clip = _num("grad_clip", 0.0)
        self._reference_aligned = False

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry (its only layer source)."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self._layers = layers
            self._device = layers[0].weight.device
            self._dtype = layers[0].weight.dtype
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Adopt the bound energy-minimization + thermodynamic-contrast semantics.

        The composed system's settle is the substrate kernel relaxation
        (bottom-up + top-down, per-step output nudge, chunked-compiled or
        eager convergence driver) and its credit is the contrastive
        Hebbian pseudo-gradient ``(free - nudged) / (beta * batch)``,
        weights only. When the bound system declares exactly that over a
        plain feedforward digital stack, the kernel mirrors it step for
        step; anything else (recurrent geometry, settle momentum, credit
        normalization, non-digital substrate) stays unaligned and the
        parity gate keeps the reference rung.
        """
        credit_cfg = getattr(getattr(system, "credit", None), "config", None)
        dynamics_cfg = getattr(getattr(system, "dynamics", None), "config", None)
        if str(getattr(credit_cfg, "credit_type", "")) != "thermodynamic_contrast":
            return
        if str(getattr(dynamics_cfg, "dynamics_type", "")) != "energy_minimization":
            return
        if str(getattr(credit_cfg, "credit_norm", "none")) not in {"none", ""}:
            return
        if float(getattr(dynamics_cfg, "momentum", 0.0) or 0.0) != 0.0:
            return
        if not self._plain_stack_ok(system):
            return
        for module in getattr(system.geometry, "_layers", []) or []:
            name = type(module).__name__.lower()
            if name in {"relu", "tanh", "silu", "gelu"}:
                self._activation = get_activation(name, default=torch.nn.Identity)
                break
        self._settle_steps = int(getattr(dynamics_cfg, "max_steps", self._settle_steps))
        self._settle_step_size = float(getattr(dynamics_cfg, "step_size", 0.1))
        self._nudge_beta = float(getattr(dynamics_cfg, "beta", 0.5))
        self._credit_beta = float(getattr(credit_cfg, "beta", 0.5))
        self._convergence_threshold = float(
            getattr(dynamics_cfg, "convergence_threshold", 1e-3)
        )
        self._convergence_start = int(getattr(dynamics_cfg, "convergence_start", 5))
        self._compiled = bool(getattr(dynamics_cfg, "compiled", True))
        self._compiled_chunk_size = int(
            getattr(dynamics_cfg, "compiled_chunk_size", 5) or 5
        )
        self._residual = bool(
            getattr(getattr(system.geometry, "config", None), "residual", False)
        )
        self._max_energy = float(getattr(dynamics_cfg, "max_energy", 0.0) or 0.0)
        self._reference_aligned = True

    def _plain_stack_ok(self, system: System) -> bool:
        """Whether the bound geometry is a plain feedforward digital stack."""
        topology = str(
            getattr(getattr(system.geometry, "config", None), "topology_type", "") or ""
        )
        if topology not in {"feedforward", ""}:
            return False
        if getattr(getattr(system.geometry, "config", None), "recurrent_weight", None):
            return False
        substrate = getattr(system, "substrate", None)
        if substrate is not None and type(substrate).__name__ != "DigitalSubstrate":
            return False
        params = getattr(system.geometry, "params", None)
        return params is not None and len(params) == 2 * len(self._layers)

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
                h = self._activation(h)
            acts.append(h)
        return acts

    def _settle_step(self, acts: list[Tensor], target: Tensor | None) -> list[Tensor]:
        """One substrate-kernel relaxation step (digital operator)."""
        from computronium.ontology._settle_kernel import _one_hot

        new_acts: list[Tensor] = [acts[0]]
        for i in range(len(acts) - 2):
            layer = self._layers[i]
            out = acts[i] @ layer.weight.T
            if layer.bias is not None:
                out += layer.bias
            total = out + acts[i + 2] @ self._layers[i + 1].weight
            if self._residual and i > 0 and acts[i].shape == acts[i + 1].shape:
                total += acts[i]
            if type(self._activation).__name__ == "Tanh" and acts[i + 1].is_cuda:
                new_acts.append(
                    TritonEqPropOps.step(
                        acts[i + 1], total, self._settle_step_size, None
                    )
                )
            else:
                target_h = self._activation(total)
                new_acts.append(
                    acts[i + 1] + self._settle_step_size * (target_h - acts[i + 1])
                )
        head = self._layers[-1]
        out = new_acts[-1] @ head.weight.T
        if head.bias is not None:
            out += head.bias
        if target is not None:
            out += self._nudge_beta * (_one_hot(target, out) - out)
        new_acts.append(out)
        return new_acts

    def _clamp_acts(self, acts: list[Tensor]) -> list[Tensor]:
        """Per-sample norm clamp at the dynamics ``max_energy`` budget."""
        max_layer_norm = (2.0 * self._max_energy / max(1, len(acts) - 1)) ** 0.5
        clamped = []
        for a in acts:
            norms = a.norm(dim=-1, keepdim=True)
            scale = (max_layer_norm / (norms + 1e-8)).clamp(max=1.0)
            clamped.append(a * scale)
        return clamped

    def _converged(self, acts: list[Tensor], previous_output: Tensor) -> bool:
        """Whether the latest step moved the output under the threshold."""
        return (
            torch.dist(acts[-1], previous_output, p=float("inf")).item()
            < self._convergence_threshold
        )

    def _settle_acts(self, x: Tensor, target: Tensor | None) -> list[Tensor]:
        """Energy settle mirroring the bound dynamics' driver.

        Compiled: fixed chunks, convergence checked at chunk boundaries
        on the chunk's last-step output delta. Eager: per-step check
        (first check at step index ``convergence_start``), energy clamp.
        """
        acts = self._init_acts(x)
        target_on = None if target is None else target.to(self._device)
        if self._compiled:
            executed = 0
            while executed < self._settle_steps:
                chunk = min(self._compiled_chunk_size, self._settle_steps - executed)
                previous_output = acts[-1]
                for _ in range(chunk):
                    previous_output = acts[-1]
                    acts = self._settle_step(acts, target_on)
                executed += chunk
                if executed >= self._convergence_start and self._converged(
                    acts, previous_output
                ):
                    break
            self._last_settle_telemetry = {
                "steps": executed,
                "converged": executed < self._settle_steps,
            }
            return acts
        executed = 0
        for step in range(self._settle_steps):
            previous_output = acts[-1]
            acts = self._settle_step(acts, target_on)
            if self._max_energy > 0:
                acts = self._clamp_acts(acts)
            executed = step + 1
            if step >= self._convergence_start and self._converged(
                acts, previous_output
            ):
                break
        self._last_settle_telemetry = {
            "steps": executed,
            "converged": executed < self._settle_steps,
        }
        return acts

    def _train_step_reference(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """One step of the bound contrastive credit over settled acts:
        ``(free - nudged) / beta / batch`` per weight, global-norm
        clipped, heavy-balled — weights only, mirroring the pipeline
        (``ThermodynamicContrast`` declares no bias pseudo-gradients)."""
        with torch.no_grad():
            free_acts = self._settle_acts(x, None)
            nudged_acts = self._settle_acts(x, y)
            batch = free_acts[0].shape[0]
            gradients = {
                f"layers.{i}.weight": (
                    free_acts[i].T @ free_acts[i + 1]
                    - nudged_acts[i].T @ nudged_acts[i + 1]
                )
                / self._credit_beta
                / batch
                for i in range(len(self._layers))
            }
            # The reference builds each pseudo-gradient transposed.
            gradients = {name: grad.T.contiguous() for name, grad in gradients.items()}
            clipped = clip_global_norm(gradients, self._grad_clip)
            for i, layer in enumerate(self._layers):
                name = f"layers.{i}.weight"
                layer.weight.sub_(
                    self._lr
                    * heavy_ball(
                        self._velocity,
                        name,
                        layer.weight,
                        clipped[name],
                        self._momentum,
                    )
                )
            metric_target = y.argmax(-1) if y.dim() > 1 else y
            loss = torch.nn.functional.cross_entropy(
                free_acts[-1], metric_target.to(self._device)
            ).item()
            acc = (
                (free_acts[-1].argmax(-1) == metric_target.to(self._device))
                .float()
                .mean()
                .item()
            )
        return {"loss": loss, "free_accuracy": acc}

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using the contrastive kernel."""
        if not self._reference_aligned:
            raise RuntimeError(
                "EqPropKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        return self._train_step_reference(x, y)

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """Forward pass returning output and activations (for uniform interface).

        Runs the free-phase settle and returns logits + intermediate acts.
        """
        if not self._reference_aligned:
            raise RuntimeError(
                "EqPropKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        acts = self._settle_acts(x, None)
        return acts[-1], acts

    def update_weights(self, gradients: dict[str, Tensor], lr: float) -> None:
        """Apply named gradients in place, heavy-ball when momentum is set."""
        with torch.no_grad():
            for name, grad in gradients.items():
                if "weight" in name:
                    param = self._layers[int(name.split(".")[1])].weight
                elif "bias" in name:
                    param = self._layers[int(name.split(".")[1])].bias
                    if param is None:
                        continue
                else:
                    continue
                param.sub_(
                    lr * heavy_ball(self._velocity, name, param, grad, self._momentum)
                )

    def get_memory_stats(self) -> dict[str, float | None]:
        """Return memory usage stats."""
        total_params = sum(
            p.numel() for layer in self._layers for p in layer.parameters()
        )
        return {
            "params_mb": total_params * 4 / 1e6,
            "activations_mb": None,
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        """Return settling dynamics telemetry."""
        return self._last_settle_telemetry


# Register the backend for all HardwareTargets


__all__ = ["EqPropKernelBackend"]
