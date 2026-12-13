"""EqProp KernelBackend Adapter.

Thin adapter wrapping the existing EqPropKernel for the KernelRegistry,
enabling unified benchmark/export/dispatch for EQPROP.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np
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
from computronium.acceleration.kernels import EqPropKernel
from computronium.core.utils.activations import get_activation

if TYPE_CHECKING:
    from computronium.acceleration.kernels import EqPropKernel as EqPropKernelType
    from computronium.core.utils.activations import ArrayNamespace
    from computronium.ontology import System


class EqPropKernelBackend:
    """Thin adapter wrapping EqPropKernel for KernelRegistry."""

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
        self._kernel: EqPropKernelType | None = None
        self._config: KernelConfig | None = None
        self._layers: list[LinearView] = []
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._beta: float = 0.5
        self._lr: float = 0.01
        self._settle_steps: int = 30
        self._gamma: float = 1.0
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

        def _flag(key: str, default: bool) -> bool:
            value = extra.get(key, default)
            return value if isinstance(value, bool) else default

        input_dim_raw = extra.get("input_dim", 784)
        input_dim = (
            math.prod(input_dim_raw)  # spatial format like (C, H, W)
            if isinstance(input_dim_raw, tuple)
            else int(input_dim_raw)
            if isinstance(input_dim_raw, int)
            else 784
        )
        hidden_dim = int(_num("hidden_dim", 256))
        output_dim = int(_num("output_dim", 10))
        architecture_raw = extra.get("architecture", "layered")
        architecture = (
            architecture_raw if isinstance(architecture_raw, str) else "layered"
        )
        use_spectral_norm = _flag("use_spectral_norm", True)
        adaptive_epsilon = _flag("adaptive_epsilon", True)
        epsilon = _num("epsilon", 1e-3)
        gamma = _num("gamma", 1.0)
        beta = _num("beta", 0.5)
        lr = _num("lr", _num("learning_rate", 0.01))
        max_steps = int(_num("max_steps", config.settle_steps))

        self._beta = beta
        self._lr = lr
        self._settle_steps = max_steps
        self._gamma = gamma
        self._momentum = _num("momentum", 0.0)
        self._velocity = {}
        self._grad_clip = _num("grad_clip", 0.0)
        self._reference_aligned = False

        self._kernel = EqPropKernel(
            input_dim=input_dim,
            hidden_dim=hidden_dim,
            output_dim=output_dim,
            gamma=gamma,
            beta=beta,
            max_steps=max_steps,
            epsilon=epsilon,
            lr=lr,
            use_spectral_norm=use_spectral_norm,
            use_gpu=is_cuda,
            adaptive_epsilon=adaptive_epsilon,
            architecture=architecture,
        )

    def set_model_ref(
        self,
        layers: list[LinearView],
        activation: torch.nn.Module | None = None,
    ) -> None:
        """Bind the kernel to model's layer stack for weight sync.

        This allows the kernel to use the model's actual weights instead of
        its own initialized weights. We sync the kernel's weights from the
        model's layers on initialization and back after training.
        """
        self._layers = layers
        if layers:
            self._device = layers[0].weight.device
            self._dtype = layers[0].weight.dtype

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry.

        Extracts the linear layers from the system's geometry and calls
        ``set_model_ref`` with them.
        """
        # Try to get layers from geometry
        layers = self._extract_layers(system.geometry)
        if layers:
            self.set_model_ref(layers)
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
        normalization, non-digital substrate) keeps the legacy Adam path
        and the parity gate decides.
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
        if self._reference_aligned:
            return self._train_step_reference(x, y)
        return self.contrastive_step(x, y)

    def _sync_weights_to_kernel(self) -> None:
        """Sync PyTorch layer weights to EqPropKernel's internal weights."""
        if self._kernel is None or not self._layers:
            return

        kernel = self._kernel
        xp: ArrayNamespace = kernel.xp

        if kernel.architecture == "layered" and len(self._layers) >= 2:
            self._sync_layer_to_kernel(self._layers[0], "embed", xp, kernel)
            self._sync_layer_to_kernel(self._layers[-1], "head", xp, kernel)
        elif kernel.architecture == "rnn" and len(self._layers) >= 3:
            self._sync_layer_to_kernel(self._layers[0], "W_in", xp, kernel)
            self._sync_layer_to_kernel(self._layers[1], "W_rec", xp, kernel)
            self._sync_layer_to_kernel(self._layers[-1], "W_out", xp, kernel)

    def _sync_layer_to_kernel(
        self, layer: LinearView, key: str, xp: ArrayNamespace, kernel: EqPropKernel
    ) -> None:
        """Sync a single layer's weight and bias to kernel."""
        kernel.weights[key] = xp.asarray(layer.weight.detach().cpu().numpy())
        if layer.bias is not None:
            kernel.biases[key] = xp.asarray(layer.bias.detach().cpu().numpy())

    def _sync_layer_from_kernel(self, layer, key: str, to_torch, kernel) -> None:
        """Write one kernel layer back into the system's layer, in place.

        The mirror of :meth:`_sync_layer_to_kernel`, and the reason the kernel
        rung moves the composed system's parameters at all: ``layer`` is a view
        over ``geometry.params``, so copying into it is the update.
        """
        with torch.no_grad():
            layer.weight.copy_(to_torch(kernel.weights[key]))
            if layer.bias is not None:
                layer.bias.copy_(to_torch(kernel.biases[key]))

    def _sync_weights_from_kernel(self) -> None:
        """Sync EqPropKernel's weights back to PyTorch layers."""
        if self._kernel is None or not self._layers:
            return

        kernel = self._kernel

        def to_torch(arr):
            if hasattr(arr, "get"):  # CuPy array
                arr = arr.get()
            elif hasattr(arr, "__array__"):
                arr = np.asarray(arr)
            return torch.from_numpy(arr).to(device=self._device, dtype=self._dtype)

        if kernel.architecture == "layered" and len(self._layers) >= 2:
            self._sync_layer_from_kernel(self._layers[0], "embed", to_torch, kernel)
            self._sync_layer_from_kernel(self._layers[-1], "head", to_torch, kernel)
        elif kernel.architecture == "rnn" and len(self._layers) >= 3:
            self._sync_layer_from_kernel(self._layers[0], "W_in", to_torch, kernel)
            self._sync_layer_from_kernel(self._layers[1], "W_rec", to_torch, kernel)
            self._sync_layer_from_kernel(self._layers[-1], "W_out", to_torch, kernel)

    def _numpy_to_tensor(self, arr, device=None, dtype=None):
        """Convert numpy/CuPy array to torch tensor."""
        device = device or self._device
        dtype = dtype or self._dtype
        if hasattr(arr, "get"):  # CuPy array
            arr = arr.get()
        elif hasattr(arr, "__array__"):
            arr = np.asarray(arr)
        return torch.from_numpy(arr).to(device=device, dtype=dtype)

    def _extract_activation(self, act_log, key):
        """Extract and convert activation from act_log."""
        if not act_log or key not in act_log[-1]:
            return None
        return self._numpy_to_tensor(act_log[-1][key])

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """Forward pass returning output and activations (for uniform interface).

        Runs free phase equilibrium and returns logits + intermediate activations.
        """
        if self._reference_aligned:
            acts = self._settle_acts(x, None)
            return acts[-1], acts
        if self._kernel is None:
            raise RuntimeError("Backend not initialized")

        # Sync weights from model to kernel before forward
        self._sync_weights_to_kernel()

        kernel = self._kernel
        xp: ArrayNamespace = kernel.xp

        # Prepare input
        x_np = x.detach().cpu().numpy()
        if kernel.use_gpu:
            x_np = xp.asarray(x_np)

        # Run free phase equilibrium
        h_free, act_log, info = kernel.solve_equilibrium(x_np)
        logits_np = kernel.compute_output(h_free)

        # Convert logits to torch
        logits = self._numpy_to_tensor(logits_np)

        # Build activations list for compatibility
        activations = [x]
        if (h := self._extract_activation(act_log, "h")) is not None:
            activations.append(h)
        if (h_next := self._extract_activation(act_log, "h_next")) is not None:
            activations.append(h_next)
        activations.append(logits)

        # Record telemetry
        self._last_settle_telemetry = {
            "free_steps": info.get("steps", 0),
            "converged": info.get("converged", False),
        }

        return logits, activations

    def backward(self, activations: list[Tensor], error: Tensor) -> dict[str, Tensor]:
        """Not used for EqProp - uses contrastive_step instead."""
        # EqProp uses contrastive Hebbian updates, not standard backward
        # This is a placeholder for the uniform interface
        return {}

    def contrastive_step(self, x: Tensor, target: Tensor) -> dict[str, float]:
        """Run full EqProp training step: free phase + nudged phase + weight update."""
        if self._kernel is None:
            raise RuntimeError("Backend not initialized")

        # Sync weights from model to kernel
        self._sync_weights_to_kernel()

        kernel = self._kernel
        xp: ArrayNamespace = kernel.xp

        # Prepare inputs
        x_np = x.detach().cpu().numpy()
        y_np = target.detach().cpu().numpy()
        if kernel.use_gpu:
            x_np = xp.asarray(x_np)
            y_np = xp.asarray(y_np)

        # Run full training step (free + nudged + update)
        metrics = kernel.train_step(x_np, y_np)

        # Sync weights back to model
        self._sync_weights_from_kernel()

        # Record telemetry
        self._last_settle_telemetry = {
            "free_steps": metrics.get("free_steps", 0),
            "nudged_steps": metrics.get("nudged_steps", 0),
            "converged": True,
        }

        return {
            "loss": metrics.get("loss", 0.0),
            # The kernel's ``accuracy`` is measured on the free-phase logits,
            # so it is the pipeline's ``free_accuracy``; a backend that omits
            # this key makes the trainer's ``train_acc`` a fabricated 0.0.
            "free_accuracy": metrics.get("accuracy", 0.0),
        }

    def predict(self, x: Tensor) -> Tensor:
        """Inference: run free phase equilibrium and return logits."""
        if self._kernel is None:
            raise RuntimeError("Backend not initialized")

        self._sync_weights_to_kernel()

        kernel = self._kernel
        xp: ArrayNamespace = kernel.xp

        x_np = x.detach().cpu().numpy()
        if kernel.use_gpu:
            x_np = xp.asarray(x_np)

        h_star, _, _ = kernel.solve_equilibrium(x_np)
        logits_np = kernel.compute_output(h_star)

        if hasattr(logits_np, "get"):
            logits_np = logits_np.get()  # type: ignore[union-attr] # cupy -> numpy
        elif hasattr(logits_np, "__array__"):
            logits_np = np.asarray(logits_np)
        logits = torch.from_numpy(logits_np).to(device=self._device, dtype=self._dtype)

        return logits

    def update_weights(self, gradients: dict[str, Tensor], lr: float) -> None:
        """Not used for EqProp - weights updated in contrastive_step."""

    def get_memory_stats(self) -> dict[str, float | None]:
        """Return memory usage stats."""
        if self._kernel is None:
            return {"params_mb": 0.0, "activations_mb": None}

        kernel = self._kernel
        total_params = sum(w.size for w in kernel.weights.values())
        total_params += sum(b.size for b in kernel.biases.values())

        return {
            "params_mb": total_params * 4 / 1e6,
            "activations_mb": None,
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        """Return settling dynamics telemetry."""
        return self._last_settle_telemetry


# Register the backend for all HardwareTargets


__all__ = ["EqPropKernelBackend"]
