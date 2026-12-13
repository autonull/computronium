"""Spiking STDP Kernel Backend.

LIF dynamics + 3-factor STDP kernels for neuromorphic acceleration.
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


class SNNKernelBackend:
    """Spiking STDP kernel backend.

    Implements:
    - LIF neuron dynamics
    - 3-factor STDP (pre * post * modulator)
    - Event-driven contrastive updates
    """

    name = AlgorithmFamily.SNN
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = False
    requires_settle = True  # Time-stepped simulation
    memory_complexity = "O(T)"  # T time steps
    available = True
    complexity_verified = (
        False  # declared class; measured ladder pending (docs/BENCHMARKS.md)
    )
    locality_level = LocalityLevel.LOCAL
    supports_momentum = True

    def __init__(self) -> None:
        self._config: KernelConfig | None = None
        self._layers: list[LinearView] = []
        self._num_steps: int = 100
        self._threshold: float = 1.0
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._grad_clip: float = 0.0
        self._lr: float = 0.01
        self._reference_aligned: bool = False
        self._settle_steps: int = 30
        self._settle_step_size: float = 0.1
        self._a_plus: float = 1.0
        self._a_minus: float = 0.5
        self._tau_pre: float = 0.9
        self._tau_post: float = 0.9
        self._credit_clip: float = 0.0
        self._last_settle_telemetry: dict[str, object] | None = None

    def initialize(self, config: KernelConfig) -> None:
        self._config = config
        self._device = torch.device(
            "cuda"
            if config.hardware in (HardwareTarget.CUDA, HardwareTarget.TRITON)  # ruff: ignore[literal-membership]
            else "cpu"
        )
        self._dtype = config.dtype

        extra = config.extra
        self._num_steps = int(extra.get("num_steps", 100))  # type: ignore[arg-type]
        self._threshold = float(extra.get("spike_threshold", 1.0))  # type: ignore[arg-type]
        self._momentum = float(extra.get("momentum", 0.0) or 0.0)  # type: ignore[arg-type]
        self._velocity = {}
        self._grad_clip = float(extra.get("grad_clip", 0.0) or 0.0)  # type: ignore[arg-type]
        self._lr = float(extra.get("learning_rate", 0.01) or 0.01)  # type: ignore[arg-type]
        self._reference_aligned = False

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry (its only layer source)."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self._layers = layers
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Adopt the bound spike-integration + temporal-trace semantics.

        The composed system's settle integrates each layer's constant
        membrane current (LIF, reset on spike) and its credit is the
        timing-asymmetric STDP over the per-layer spike rasters — the
        input layer's pre-synaptic rasters Bernoulli rate-encoded from
        ``sigmoid(x)``. When the bound system declares exactly that
        over a plain feedforward digital stack (no homeostatic term),
        the kernel mirrors it step for step; anything else stays
        unaligned and the parity gate keeps the reference rung.
        """
        credit_cfg = getattr(getattr(system, "credit", None), "config", None)
        dynamics_cfg = getattr(getattr(system, "dynamics", None), "config", None)
        if str(getattr(credit_cfg, "credit_type", "")) != "temporal_trace":
            return
        if str(getattr(dynamics_cfg, "dynamics_type", "")) != "spike_integration":
            return
        if getattr(credit_cfg, "homeostatic_scaling", False):
            return
        if not self._plain_stack_ok(system):
            return
        self._settle_steps = int(getattr(dynamics_cfg, "max_steps", self._settle_steps))
        self._settle_step_size = float(getattr(dynamics_cfg, "step_size", 0.1))
        self._threshold = float(getattr(dynamics_cfg, "threshold", 1.0))
        self._a_plus = float(getattr(credit_cfg, "a_plus", 1.0))
        self._a_minus = float(getattr(credit_cfg, "a_minus", 0.5))
        self._tau_pre = float(getattr(credit_cfg, "tau_pre", 0.9))
        self._tau_post = float(getattr(credit_cfg, "tau_post", 0.9))
        self._credit_clip = float(getattr(credit_cfg, "grad_clip", 0.0) or 0.0)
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

    def _settle_spikes(self, x: Tensor) -> tuple[list[Tensor], list[list[Tensor]]]:
        """Layerwise LIF settle mirroring the reference dynamics:
        constant per-layer current, membrane integration with reset,
        per-step spike rasters per layer."""
        h = x.to(device=self._device, dtype=self._dtype)
        if h.dim() > 2:
            h = h.view(h.size(0), -1)
        acts: list[Tensor] = [h]
        rasters: list[list[Tensor]] = []
        for layer in self._layers:
            current = h @ layer.weight.T
            if layer.bias is not None:
                current += layer.bias
            v = torch.zeros_like(current)
            layer_rasters: list[Tensor] = []
            for _ in range(self._settle_steps):
                v, spikes = lif_step_triton(
                    v, current, self._settle_step_size, self._threshold
                )
                layer_rasters.append(spikes)
            rasters.append(layer_rasters)
            acts.append(v)
            h = v
        self._last_settle_telemetry = {
            "steps": float(self._settle_steps),
            "spikes": float(sum(r.sum().item() for layer in rasters for r in layer)),
        }
        return acts, rasters

    def _timing_grads(
        self, acts: list[Tensor], rasters: list[list[Tensor]]
    ) -> dict[str, Tensor]:
        """Timing-asymmetric STDP pseudo-gradients per weight.

        Exponential eligibility traces over the rasters; the first
        layer's pre-synaptic rasters are Bernoulli(sigmoid(input))
        draws — the step's only RNG consumption, in raster order.
        """
        batch = acts[0].shape[0]
        gradients: dict[str, Tensor] = {}
        for idx, layer in enumerate(self._layers):
            post = rasters[idx]
            if idx == 0:
                probs = torch.sigmoid(acts[0])
                pre = [
                    (torch.rand_like(probs) < probs).float() for _ in range(len(post))
                ]
            else:
                pre = rasters[idx - 1]
            name = f"layers.{idx}.weight"
            if not pre or len(pre) != len(post) or not post:
                gradients[name] = torch.zeros_like(layer.weight)
                continue
            pre_trace = torch.zeros_like(pre[0])
            for spikes in pre:
                pre_trace = self._tau_pre * pre_trace + spikes
            post_trace = torch.zeros_like(post[0])
            for spikes in post:
                post_trace = self._tau_post * post_trace + spikes
            pot = self._a_plus * (post[-1].T @ pre_trace) / batch
            dep = self._a_minus * (post_trace.T @ pre[-1]) / batch
            grad = -(pot - dep)
            if self._credit_clip > 0 and (norm := grad.norm()) > self._credit_clip:
                grad *= self._credit_clip / (norm + 1e-8)
            gradients[name] = grad
        return gradients

    def _train_step_reference(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """One step of the bound timing-STDP credit: per-parameter credit
        clip inside the credit, global-norm update clip, heavy ball —
        weights only, mirroring the pipeline (``TemporalTraceCredit``
        declares no bias pseudo-gradients)."""
        with torch.no_grad():
            acts, rasters = self._settle_spikes(x)
            gradients = self._timing_grads(acts, rasters)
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
            target = y.argmax(-1) if y.dim() > 1 else y
            target_on = target.to(self._device)
            loss = torch.nn.functional.cross_entropy(acts[-1], target_on).item()
            acc = (acts[-1].argmax(-1) == target_on).float().mean().item()
        return {"loss": loss, "accuracy": acc, "free_accuracy": acc}

    def forward(self, x: Tensor) -> tuple[Tensor, list[Tensor]]:
        """The bound system's forward surface: settled membrane output
        when reference-aligned."""
        if not self._reference_aligned:
            raise RuntimeError(
                "SNNKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        acts, _rasters = self._settle_spikes(x)
        return acts[-1], acts

    def _extract_layers(self, geometry) -> list[LinearView]:
        return linear_views(geometry)

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using SNN STDP."""
        if not self._reference_aligned:
            raise RuntimeError(
                "SNNKernelBackend is not bound to an aligned system; "
                "call bind_system(system) first"
            )
        return self._train_step_reference(x, y)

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

    def get_memory_stats(self) -> dict[str, float | None]:
        total_params = sum(
            p.numel() for layer in self._layers for p in layer.parameters()
        )
        # Spike train memory: B * N * T * 1 byte (bool) per layer
        spike_mb = 0.0
        if self._config is not None:
            extra = self._config.extra
            batch_size = int(extra.get("batch_size", 64))  # type: ignore[arg-type]
            hidden_dim = int(extra.get("hidden_dim", 256))  # type: ignore[arg-type]
            spike_mb = (
                batch_size
                * hidden_dim
                * self._num_steps
                * (len(self._layers) + 1)
                / 1e6
            )

        return {
            "params_mb": total_params * 4 / 1e6,
            "spike_trains_mb": spike_mb,
            "activations_mb": None,
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        """Return the most recent SNN simulation's telemetry, if any."""
        return self._last_settle_telemetry


# Register backend for all HardwareTargets


# Triton kernels for fused SNN operations
try:  # ruff: ignore[too-many-statements, too-many-statements-in-try-clause]
    import triton
    import triton.language as tl

    @triton.jit
    def _lif_step_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        v_ptr,
        i_syn_ptr,
        spikes_ptr,
        tau_mem,
        tau_syn,
        threshold,
        dt,
        B,
        N,
        BLOCK_B: tl.constexpr,
        BLOCK_N: tl.constexpr,
        CONSTANT_CURRENT: tl.constexpr,
    ):
        """Fused LIF neuron step.

        With ``CONSTANT_CURRENT`` the synaptic input is held constant
        (the bound settle's regime): no decay, no spike back-action.
        """
        pid_b = tl.program_id(0)
        pid_n = tl.program_id(1)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)
        offs_n = pid_n * BLOCK_N + tl.arange(0, BLOCK_N)

        mask_b = offs_b < B
        mask_n = offs_n < N

        v = tl.load(
            v_ptr + offs_b[:, None] * N + offs_n[None, :],
            mask=mask_b[:, None] & mask_n[None, :],
            other=0.0,
        )
        i_syn = tl.load(
            i_syn_ptr + offs_b[:, None] * N + offs_n[None, :],
            mask=mask_b[:, None] & mask_n[None, :],
            other=0.0,
        )

        # dv/dt = -v/tau_mem + I_syn
        v_new = v + dt * (-v / tau_mem + i_syn)

        # Spike generation
        spikes = (v_new > threshold).to(tl.float32)

        # Reset membrane potential after spike
        v_new = tl.where(spikes > 0, 0.0, v_new)

        # Constant-current mode holds the synapse; otherwise it decays
        # (-I/tau_syn) with spike back-action.
        i_syn_new = i_syn if CONSTANT_CURRENT else i_syn * (1.0 - dt / tau_syn) + spikes

        tl.store(
            v_ptr + offs_b[:, None] * N + offs_n[None, :],
            v_new,
            mask=mask_b[:, None] & mask_n[None, :],
        )
        tl.store(
            i_syn_ptr + offs_b[:, None] * N + offs_n[None, :],
            i_syn_new,
            mask=mask_b[:, None] & mask_n[None, :],
        )
        tl.store(
            spikes_ptr + offs_b[:, None] * N + offs_n[None, :],
            spikes,
            mask=mask_b[:, None] & mask_n[None, :],
        )

    HAS_TRITON_SNN = True
except ImportError:
    HAS_TRITON_SNN = False


def lif_step_triton(
    v: Tensor, current: Tensor, step_size: float, threshold: float
) -> tuple[Tensor, Tensor]:
    """One constant-current LIF step: integrate, spike, reset.

    Args:
        v: ``[B, N]`` membrane potentials.
        current: ``[B, N]`` constant synaptic current for this step.
        step_size: Euler step (kernel ``dt`` with ``tau_mem=1``).
        threshold: spike threshold.

    Returns:
        ``(v_new, spikes)`` — reset membrane and float spike raster.
    """
    if not HAS_TRITON_SNN or not v.is_cuda:
        v_new = v + step_size * (-v + current)
        spikes = v_new > threshold
        return torch.where(spikes, torch.zeros_like(v_new), v_new), spikes.float()

    v_work = v.contiguous().clone()
    i_syn = current.contiguous().clone()
    spikes = torch.empty_like(v_work)
    BLOCK_B = BLOCK_N = 16
    B, N = v.shape
    grid = ((B + BLOCK_B - 1) // BLOCK_B, (N + BLOCK_N - 1) // BLOCK_N)
    _lif_step_kernel[grid](
        v_work,
        i_syn,
        spikes,
        1.0,
        1.0,
        threshold,
        step_size,
        B,
        N,
        BLOCK_B=BLOCK_B,  # type: ignore[arg-type]
        BLOCK_N=BLOCK_N,  # type: ignore[arg-type]
        CONSTANT_CURRENT=True,  # type: ignore[arg-type]
    )
    return v_work, spikes


__all__ = ["HAS_TRITON_SNN", "SNNKernelBackend", "lif_step_triton"]
