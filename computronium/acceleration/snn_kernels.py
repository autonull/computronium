"""Spiking STDP Kernel Backend.

LIF dynamics + 3-factor STDP kernels for neuromorphic acceleration.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch
from torch import Tensor

from computronium.acceleration.contrastive_primitives import (
    contrastive_delta,
    lif_step,
    stdp_update,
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
        self._tau_mem: float = 20.0
        self._tau_syn: float = 5.0
        self._threshold: float = 1.0
        self._refractory: float = 2.0
        self._dt: float = 1.0
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._spike_grad: str = "surrogate"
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
        self._tau_mem = float(extra.get("tau_mem", 20.0))  # type: ignore[arg-type]
        self._tau_syn = float(extra.get("tau_syn", 5.0))  # type: ignore[arg-type]
        self._threshold = float(extra.get("spike_threshold", 1.0))  # type: ignore[arg-type]
        self._refractory = float(extra.get("refractory_period", 2.0))  # type: ignore[arg-type]
        self._dt = float(extra.get("dt", 1.0))  # type: ignore[arg-type]
        self._spike_grad = str(extra.get("spike_grad", "surrogate"))  # type: ignore[arg-type]
        self._momentum = float(extra.get("momentum", 0.0) or 0.0)  # type: ignore[arg-type]
        self._velocity = {}
        self._grad_clip = float(extra.get("grad_clip", 0.0) or 0.0)  # type: ignore[arg-type]
        self._lr = float(extra.get("learning_rate", 0.01) or 0.01)  # type: ignore[arg-type]
        self._reference_aligned = False

    def set_model_ref(self, layers: list[LinearView]) -> None:
        self._layers = layers

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry."""
        layers = self._extract_layers(system.geometry)
        if layers:
            self.set_model_ref(layers)
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Adopt the bound spike-integration + temporal-trace semantics.

        The composed system's settle integrates each layer's constant
        membrane current (LIF, reset on spike) and its credit is the
        timing-asymmetric STDP over the per-layer spike rasters — the
        input layer's pre-synaptic rasters Bernoulli rate-encoded from
        ``sigmoid(x)``. When the bound system declares exactly that
        over a plain feedforward digital stack (no homeostatic term),
        the kernel mirrors it step for step; anything else keeps the
        legacy simulation path and the parity gate decides.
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
                v += self._settle_step_size * (-v + current)
                spikes = v > self._threshold
                layer_rasters.append(spikes.float())
                v = torch.where(spikes, torch.zeros_like(v), v)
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
        when reference-aligned, legacy spike-rate readout otherwise."""
        if self._reference_aligned:
            acts, _rasters = self._settle_spikes(x)
            return acts[-1], acts
        spike_trains, _traces, _telemetry = self.simulate(x)
        return spike_trains[-1].mean(dim=-1), spike_trains

    def _extract_layers(self, geometry) -> list[LinearView]:
        return linear_views(geometry)

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using SNN STDP."""
        if self._reference_aligned:
            return self._train_step_reference(x, y)
        # Run simulation with neuromodulator
        neuromodulator = (
            torch.nn.functional
            .one_hot(y, num_classes=self._layers[-1].out_features)
            .float()
            .to(device=self._device, dtype=self._dtype)
        )
        spike_trains, _voltage_traces, _telemetry = self.simulate(x, y, neuromodulator)
        # STDP reads a pre/post spike-train pair, not the whole layer list:
        # passing the list as ``post_spikes`` raised inside einsum, so the
        # rung never reported a step.
        gradients: dict[str, Tensor] = {}
        for i in range(len(self._layers)):
            modulator = neuromodulator if i == len(self._layers) - 1 else None
            gradients.update(
                self.stdp_update(spike_trains[i], spike_trains[i + 1], modulator, i)
            )
        # Apply updates
        self.update_weights(gradients, 1.0)
        # The telemetry dict a settle reports may carry no task metric; the
        # rung's own spike rate is the readout, so the loss comes from it.
        with torch.no_grad():
            logits = spike_trains[-1].mean(dim=-1)
            loss = torch.nn.functional.cross_entropy(logits, y).item()
            acc = (logits.argmax(-1) == y).float().mean().item()
        return {"loss": loss, "accuracy": acc}

    def simulate(  # ruff: ignore[too-many-locals]
        self,
        x: Tensor,
        y: Tensor | None = None,
        neuromodulator: Tensor | None = None,
    ) -> tuple[list[Tensor], list[Tensor], dict[str, float]]:
        """Run SNN simulation for num_steps.

        Args:
            x: Input [B, D_in] (spike rates or continuous)
            y: Target labels [B]
            neuromodulator: 3rd factor signal [B, D_out] (for supervised STDP)

        Returns:
            (spike_trains, voltage_traces, telemetry)
            spike_trains: List of [B, N, T] per layer
            voltage_traces: List of [B, N, T] per layer
        """
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)

        batch_size = x.shape[0]
        num_layers = len(self._layers)

        # Initialize state variables per layer
        v_list = []  # Membrane potential [B, N]
        i_syn_list = []  # Synaptic current [B, N]
        spike_trains = []  # List of [B, N, T]
        voltage_traces = []

        # Layer 0: input encoding (Poisson or rate)
        # For simplicity, treat input as spike rate
        v = torch.zeros(
            batch_size,
            self._layers[0].in_features,
            device=self._device,
            dtype=self._dtype,
        )
        i_syn = torch.zeros_like(v)
        v_list.append(v)
        i_syn_list.append(i_syn)

        # Hidden/output layers
        for layer in self._layers:
            v = torch.zeros(
                batch_size, layer.out_features, device=self._device, dtype=self._dtype
            )
            i_syn = torch.zeros_like(v)
            v_list.append(v)
            i_syn_list.append(i_syn)

        # Storage (per-layer width: layer 0 is the input layer, layers 1..N
        # use each Linear layer's out_features).
        widths = [v_list[0].shape[1]] + [layer.out_features for layer in self._layers]
        for width in widths:
            spike_trains.append(
                torch.zeros(
                    batch_size,
                    width,
                    self._num_steps,
                    device=self._device,
                    dtype=self._dtype,
                )
            )
            voltage_traces.append(
                torch.zeros(
                    batch_size,
                    width,
                    self._num_steps,
                    device=self._device,
                    dtype=self._dtype,
                )
            )

        # Refractory state
        refractory_count = [torch.zeros_like(v) for v in v_list]

        # Simulation loop
        for t in range(self._num_steps):
            # Input layer: generate spikes from input rate
            input_spikes = (
                torch.bernoulli(x * self._dt) if x.max() <= 1.0 else (x > 0).float()
            )
            spike_trains[0][:, :, t] = input_spikes

            # Current injection to first layer
            i_syn_list[1] += input_spikes @ self._layers[0].weight.data.T * self._dt
            if self._layers[0].bias is not None:
                i_syn_list[1] += self._layers[0].bias.data * self._dt

            # Process each layer
            for layer_idx in range(1, num_layers + 1):
                v = v_list[layer_idx]
                i_syn = i_syn_list[layer_idx]

                # Refractory handling
                v = torch.where(refractory_count[layer_idx] > 0, torch.zeros_like(v), v)

                # LIF step
                v_new, i_syn_new, spikes = lif_step(
                    v, i_syn, self._tau_mem, self._tau_syn, self._threshold, self._dt
                )

                # Update refractory
                refractory_count[layer_idx] = torch.where(
                    spikes > 0,
                    torch.full_like(
                        refractory_count[layer_idx], self._refractory / self._dt
                    ),
                    torch.clamp(refractory_count[layer_idx] - 1, min=0),
                )

                # Store
                spike_trains[layer_idx][:, :, t] = spikes
                voltage_traces[layer_idx][:, :, t] = v_new

                v_list[layer_idx] = v_new
                i_syn_list[layer_idx] = i_syn_new

                # Propagate to next layer
                if layer_idx < num_layers:
                    i_syn_list[layer_idx + 1] += (
                        spikes @ self._layers[layer_idx].weight.data.T * self._dt
                    )
                    bias = self._layers[layer_idx].bias
                    if bias is not None:
                        i_syn_list[layer_idx + 1] += bias.data * self._dt

        telemetry = {
            "num_steps": self._num_steps,
            "mean_firing_rate": sum(s.mean().item() for s in spike_trains)
            / len(spike_trains),
            "total_spikes": sum(s.sum().item() for s in spike_trains),
        }
        self._last_settle_telemetry = telemetry

        return spike_trains, voltage_traces, telemetry

    def stdp_update(
        self,
        pre_spikes: Tensor,
        post_spikes: Tensor,
        modulator: Tensor | None = None,
        layer_idx: int = 0,
    ) -> dict[str, Tensor]:
        """Compute STDP weight update for one layer.

        Args:
            pre_spikes: Pre-synaptic spikes [B, N_pre, T]
            post_spikes: Post-synaptic spikes [B, N_post, T]
            modulator: Optional 3rd factor [B, N_post] (broadcast over time)
            layer_idx: Layer index

        Returns:
            Weight delta dict
        """
        # STDP correlation
        delta = stdp_update(
            pre_spikes,
            post_spikes,
            tau_plus=20.0,
            tau_minus=20.0,
            A_plus=0.01,
            A_minus=0.01,
        )

        # Apply 3-factor modulation if provided
        if modulator is not None:
            # Modulator per post-synaptic neuron, broadcast to pre
            mod_expanded = modulator.mean(dim=0).unsqueeze(1)  # [N_post, 1]
            delta = delta * mod_expanded  # ruff: ignore[non-augmented-assignment]

        return {f"layers.{layer_idx}.weight": delta}

    def backward_contrastive(
        self,
        free_spikes: list[Tensor],
        nudged_spikes: list[Tensor],
        beta: float,
    ) -> dict[str, Tensor]:
        """Contrastive STDP: free vs nudged phase spike trains.

        Args:
            free_spikes: List of spike trains from free phase
            nudged_spikes: List of spike trains from nudged phase (with target)
            beta: Nudge strength

        Returns:
            Contrastive weight deltas
        """
        weight_deltas: dict[str, Tensor] = {}

        for i in range(len(self._layers)):
            pre_free = free_spikes[i]
            post_free = free_spikes[i + 1]
            pre_nudged = nudged_spikes[i]
            post_nudged = nudged_spikes[i + 1]

            # STDP on free phase
            free_delta = stdp_update(pre_free, post_free)

            # STDP on nudged phase
            nudged_delta = stdp_update(pre_nudged, post_nudged)

            # Contrastive delta
            delta = contrastive_delta(free_delta, nudged_delta, beta)
            weight_deltas[f"layers.{i}.weight"] = delta

        return weight_deltas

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

    from computronium.acceleration import grid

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
    ):
        """Fused LIF neuron step."""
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

        # dI/dt = -I/tau_syn
        i_syn_new = i_syn * (1.0 - dt / tau_syn)

        # Spike generation
        spikes = (v_new > threshold).to(tl.float32)

        # Reset membrane potential after spike
        v_new = tl.where(spikes > 0, 0.0, v_new)

        # Add spikes to synaptic current
        i_syn_new = i_syn_new + spikes  # ruff: ignore[non-augmented-assignment]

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

    @triton.jit
    def _stdp_phase_delta(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        pre_ptr,
        post_ptr,
        B,
        N_pre,
        N_post,
        T,
        A_plus,
        A_minus,
        offs_pre,
        offs_post,
        mask_pre,
        mask_post,
        offs_t,
        mask_t,
        BLOCK_PRE: tl.constexpr,
        BLOCK_POST: tl.constexpr,
        BLOCK_T: tl.constexpr,
    ):
        """One phase's spike-timing correlation, as a ``[BLOCK_POST, BLOCK_PRE]`` tile.

        The time axis is a tile rather than a loop: each operand is loaded once
        as ``[N, BLOCK_T]`` and the correlation is a reduction over that axis.

        A loop over ``t`` with a ``[BLOCK_POST, 1]`` by ``[1, BLOCK_PRE]``
        broadcast is the obvious formulation and it is **wrong on triton 3.8**:
        the compiled kernel leaks values across both tile axes, so an
        all-but-one-silent train produces a non-zero block where the reference
        produces one element. Broadcasting the two operands to explicit 2-D tiles
        is exact, and it is also the faster form because the dynamic inner loop
        is gone.
        """
        acc = tl.zeros((BLOCK_POST, BLOCK_PRE), dtype=tl.float32)
        mask_post_t = mask_post[:, None] & mask_t[None, :]
        mask_pre_t = mask_pre[:, None] & mask_t[None, :]
        for b in range(B):
            pre_row = pre_ptr + b * N_pre * T + offs_pre[:, None] * T
            post_row = post_ptr + b * N_post * T + offs_post[:, None] * T
            # LTP: post fires at t+1, pre at t.  LTD: post at t, pre at t+1.
            ltp = tl.sum(
                tl.load(post_row + (offs_t + 1)[None, :], mask=mask_post_t, other=0.0)[
                    :, None, :
                ]
                * tl.load(pre_row + offs_t[None, :], mask=mask_pre_t, other=0.0)[
                    None, :, :
                ],
                axis=2,
            )
            ltd = tl.sum(
                tl.load(post_row + offs_t[None, :], mask=mask_post_t, other=0.0)[
                    :, None, :
                ]
                * tl.load(pre_row + (offs_t + 1)[None, :], mask=mask_pre_t, other=0.0)[
                    None, :, :
                ],
                axis=2,
            )
            acc += A_plus * ltp - A_minus * ltd  # ruff: ignore[non-augmented-assignment]
        return acc

    @triton.jit
    def _stdp_update_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        pre_spikes_ptr,
        post_spikes_ptr,
        delta_ptr,
        B,
        N_pre,
        N_post,
        T,
        A_plus,
        A_minus,
        BLOCK_PRE: tl.constexpr,
        BLOCK_POST: tl.constexpr,
        BLOCK_T: tl.constexpr,
    ):
        """Spike-timing correlation: dW = A_plus * ltp - A_minus * ltd.

        Equal to `contrastive_primitives.stdp_update`, which is the specification
        (TODO36 §4.5). Two things this kernel got wrong for its whole life, both
        recorded here because the fixed form is the one that looks obvious:

        * it read **no batch** — the loads address ``offs * T + t`` with no batch
          stride, so one sample's correlation was returned for the whole batch;
        * its two branches loaded **each other's** time step, so ``A_plus`` and
          ``A_minus`` landed on the wrong terms and every weight delta had the
          sign of a depression rather than a potentiation.

        There is no ``tl.dot`` here and there never should have been: the
        correlation is a rank-1 product accumulated over time, and ``tl.dot``
        refuses a contraction of length 1 — which is why this kernel did not
        compile until its specification existed.

        Launch with ``grid = (cdiv(N_pre, BLOCK_PRE), cdiv(N_post, BLOCK_POST))``:
        the grid is row-major over ``delta``'s own ``[N_post, N_pre]`` layout.
        """
        offs_post, offs_pre, mask_post, mask_pre = grid.tile_2d(
            N_post, N_pre, BLOCK_POST, BLOCK_PRE
        )
        offs_t = tl.arange(0, BLOCK_T)

        delta = _stdp_phase_delta(
            pre_spikes_ptr,
            post_spikes_ptr,
            B,
            N_pre,
            N_post,
            T,
            A_plus,
            A_minus,
            offs_pre,
            offs_post,
            offs_pre < N_pre,
            offs_post < N_post,
            offs_t,
            offs_t < T - 1,
            BLOCK_PRE,
            BLOCK_POST,
            BLOCK_T,
        )

        grid.store_2d(delta_ptr, delta, N_pre, offs_post, offs_pre, mask_post, mask_pre)

    @triton.jit
    def _contrastive_stdp_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        pre_free_ptr,
        post_free_ptr,
        pre_nudged_ptr,
        post_nudged_ptr,
        delta_ptr,
        B,
        N_pre,
        N_post,
        T,
        A_plus,
        A_minus,
        beta,
        BLOCK_PRE: tl.constexpr,
        BLOCK_POST: tl.constexpr,
        BLOCK_T: tl.constexpr,
    ):
        """Contrastive STDP: dW = (stdp(nudged) - stdp(free)) / beta.

        The same composition as `contrastive_hebbian_update` — a phase term,
        differenced, divided by the nudge strength — with a spike-timing
        correlation as the phase term instead of a batched outer product
        (TODO36 §4.5).

        ``A_plus``/``A_minus`` were not parameters of this kernel and it summed
        both orderings into one unsigned term. A contrastive rule whose phase term
        is not the rule it contrasts is a different rule, so the amplitudes are
        here and the two orderings keep their signs.

        Launch with ``grid = (cdiv(N_pre, BLOCK_PRE), cdiv(N_post, BLOCK_POST))``:
        the grid is row-major over ``delta``'s own ``[N_post, N_pre]`` layout.
        """
        offs_post, offs_pre, mask_post, mask_pre = grid.tile_2d(
            N_post, N_pre, BLOCK_POST, BLOCK_PRE
        )
        offs_t = tl.arange(0, BLOCK_T)
        mask_t = offs_t < T - 1

        free = _stdp_phase_delta(
            pre_free_ptr,
            post_free_ptr,
            B,
            N_pre,
            N_post,
            T,
            A_plus,
            A_minus,
            offs_pre,
            offs_post,
            mask_pre,
            mask_post,
            offs_t,
            mask_t,
            BLOCK_PRE,
            BLOCK_POST,
            BLOCK_T,
        )
        nudged = _stdp_phase_delta(
            pre_nudged_ptr,
            post_nudged_ptr,
            B,
            N_pre,
            N_post,
            T,
            A_plus,
            A_minus,
            offs_pre,
            offs_post,
            mask_pre,
            mask_post,
            offs_t,
            mask_t,
            BLOCK_PRE,
            BLOCK_POST,
            BLOCK_T,
        )

        grid.store_2d(
            delta_ptr,
            (nudged - free) / beta,
            N_pre,
            offs_post,
            offs_pre,
            mask_post,
            mask_pre,
        )

    HAS_TRITON_SNN = True
except ImportError:
    HAS_TRITON_SNN = False


__all__ = ["HAS_TRITON_SNN", "SNNKernelBackend"]
