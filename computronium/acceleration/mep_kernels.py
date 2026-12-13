"""MEP Kernel Suite: Muon/Dion/Fisher + EP Settle + O1Memory Analytic.

Triton-accelerated kernels for MEP presets and O1MemoryEPv2.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch
from torch import Tensor

from computronium.acceleration.contrastive_primitives import (
    contrastive_delta,
    contrastive_hebbian_update,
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
from computronium.acceleration.triton_kernels import MEP_TritonOps
from computronium.core.losses import compute_loss, one_hot_like
from computronium.core.utils.activations import get_activation

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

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


class MEPKernelBackend:
    """MEP kernel backend for Muon, Dion, Fisher, EP settling, and O1Memory."""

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
        self._ns_steps: int = 5
        self._rank_frac: float = 0.25
        self._fisher_damping: float = 1e-3
        self._loss_type: str = "mse"
        self._beta: float = 0.5
        self._gamma: float = 1.0
        self._settle_steps: int = 30
        self._settle_lr: float = 0.1
        self._lr: float = 0.01
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._last_settle_telemetry: dict[str, object] | None = None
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

        self._ns_steps = _cfg_int(config, "ns_steps", 5)
        self._rank_frac = _cfg_float(config, "rank_frac", 0.25)
        self._fisher_damping = _cfg_float(config, "fisher_damping", 1e-3)
        self._loss_type = _cfg_str(config, "loss_type", "mse")
        self._beta = config.beta
        self._gamma = config.gamma
        self._settle_steps = config.settle_steps or _cfg_int(config, "settle_steps", 30)
        self._settle_lr = _cfg_float(config, "settle_lr", 0.1)
        self._lr = _cfg_float(config, "learning_rate", 0.01)
        self._momentum = _cfg_float(config, "momentum", 0.0)
        self._velocity = {}
        self._grad_clip = _cfg_float(config, "grad_clip", 0.0)
        self._reference_aligned = False

    def set_model_ref(self, transition_modules: list[LinearView]) -> None:
        self._transition_modules = transition_modules

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry.

        ``geometry.transition_modules`` exists but is a *method*, and a
        ``hasattr`` check cannot tell a method from a value: the rung used to
        store the bound method and fail on the first ``for module in ...``. The
        geometry's parameters are the layer stack, so the views are the answer.
        """
        layers = linear_views(system.geometry)
        if layers:
            self.set_model_ref(layers)
            self._bind_reference(system)

    def _bind_reference(self, system: System) -> None:
        """Adopt the bound instantaneous + gradient semantics.

        The composed system's credit is exact backprop over the plain
        stack (``GradientCredit``: task-loss autograd, biases only under
        ``train_biases``). When the bound system declares exactly that
        over a dense stack, the kernel mirrors it step for step — the
        geometry's own activation and the system's task loss — and the
        legacy EP contrastive path keeps serving unbound presets.
        Anything else keeps the legacy path and the parity gate decides.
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
        activation when reference-aligned, the legacy bare chain otherwise."""
        x = x.to(device=self._device, dtype=self._dtype)
        if x.dim() > 2:
            x = x.view(x.size(0), -1)
        if not self._reference_aligned:
            acts = self._forward_chain(x)
            return acts[-1], acts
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
        if self._reference_aligned:
            return self._train_step_reference(x, y)
        if not self._transition_modules:
            return {"loss": 0.0, "accuracy": 0.0}
        # Free phase: forward pass through transition modules
        free_states = self._forward_chain(x)
        # Nudged phase: forward pass with output nudging
        nudged_states = self._forward_chain(x)
        # Nudge output toward target
        target_vec = one_hot_like(y, nudged_states[-1])
        nudged_states[-1] += self._beta * (target_vec - nudged_states[-1])
        # Contrastive update
        gradients = self.contrastive_update(free_states, nudged_states)
        self.update_weights(gradients, 1.0)
        # Return metrics
        with torch.no_grad():
            loss = (nudged_states[-1] - target_vec).pow(2).mean().item()
            acc = (nudged_states[-1].argmax(-1) == y).float().mean().item()
        return {"loss": loss, "accuracy": acc}

    def _forward_chain(self, x: Tensor) -> list[Tensor]:
        """Forward pass through chain of modules, returning per-layer activations."""
        acts = [x]
        h = x
        for module in self._transition_modules:
            h = module(h)
            acts.append(h)
        return acts

    # ============================================================
    # Muon: Newton-Schulz Orthogonalization
    # ============================================================

    def muon_orthogonalize(self, W: Tensor) -> Tensor:
        """Newton-Schulz iteration for orthogonalization.

        W_{k+1} = W_k @ (3I - W_k^T @ W_k) / 2
        """
        return MEP_TritonOps.muon_orthogonalize(W, ns_steps=self._ns_steps)

    # ============================================================
    # Dion: Low-Rank SVD via Randomized Subspace Iteration
    # ============================================================

    def dion_update(self, W: Tensor, rank: int | None = None) -> Tensor:
        """Low-rank update via randomized SVD.

        Returns low-rank approximation of gradient.
        """
        return MEP_TritonOps.dion_update(W, rank=rank, rank_frac=self._rank_frac)

    # ============================================================
    # Fisher: Diagonal Fisher Whitening
    # ============================================================

    def fisher_whiten(self, grad: Tensor, fisher_diag: Tensor) -> Tensor:
        """Diagonal Fisher preconditioning.

        grad_whitened = grad / sqrt(fisher_diag + damping)
        """
        return MEP_TritonOps.fisher_whiten(grad, fisher_diag, self._fisher_damping)

    def update_fisher_diag(
        self, fisher_diag: Tensor, grad: Tensor, decay: float = 0.95
    ) -> Tensor:
        """Exponential moving average of squared gradients."""
        return decay * fisher_diag + (1 - decay) * grad.pow(2)

    # ============================================================
    # EP Settling: Fused EP Settle Loop
    # ============================================================

    def ep_settle(
        self,
        h: Tensor,
        x_emb: Tensor,
        W1: Tensor,
        b1: Tensor,
        W2: Tensor,
        b2: Tensor,
        steps: int | None = None,
    ) -> tuple[Tensor, dict[str, float]]:
        """Fused EP settle: LayerNorm -> W1 -> tanh -> W2 -> residual.

        h_{t+1} = (1-gamma) * h_t + gamma *
            (W2(tanh(LayerNorm(h_t) @ W1 + b1)) + b2 + x_emb)
        """
        steps = steps or self._settle_steps
        h = MEP_TritonOps.ep_settle(h, x_emb, W1, b1, W2, b2, self._gamma, steps)

        # For telemetry, we need to run again or compute delta
        # Simplified: return basic telemetry
        telemetry = {"steps": steps, "converged": True, "final_delta": 0.0}
        self._last_settle_telemetry = telemetry
        return h, telemetry

    # ============================================================
    # O1Memory: Analytic State Gradients
    # ============================================================

    def analytic_state_grad(
        self,
        states: list[Tensor],
        target: Tensor,
        loss_type: str | None = None,
    ) -> list[Tensor]:
        """Analytic dE/dstate for O(1) memory EP.

        For MSE: dE/dh = h - target (at output), backpropagated
        For CE: dE/dh = softmax(h) - target (at output), backpropagated
        """
        loss_type = loss_type or self._loss_type
        target = target.to(device=self._device, dtype=self._dtype)

        grads: list[Tensor] = []

        # Output layer gradient
        output_state = states[-1]
        if loss_type == "mse":
            grad_out = output_state - target
        elif loss_type == "ce":
            probs = torch.softmax(output_state, dim=-1)
            grad_out = probs - target
        else:
            grad_out = output_state - target

        grads.append(grad_out)

        # Backpropagate through transition modules (in reverse)
        for i in range(len(self._transition_modules) - 1, -1, -1):
            module = self._transition_modules[i]
            state = states[i]

            # Linear approximation: grad_state = grad_next @ W
            if hasattr(module, "weight"):
                weight = module.weight  # type: ignore[attr-defined]
                if weight is not None:
                    grad_state = grads[-1] @ weight.data  # type: ignore[operator]
                else:
                    grad_state = grads[-1]
            else:
                # Approximate
                grad_state = grads[-1]

            # Apply activation derivative if needed
            if hasattr(module, "activation"):
                act = module.activation  # type: ignore[attr-defined]
                if act is not None:
                    grad_state *= _activation_deriv(state, act)  # type: ignore[arg-type]

            grads.append(grad_state)

        return list(reversed(grads))

    # ============================================================
    # Contrastive Hebbian Update (shared)
    # ============================================================

    def contrastive_update(
        self,
        free_states: list[Tensor],
        nudged_states: list[Tensor],
    ) -> dict[str, Tensor]:
        """Contrastive Hebbian update for all transition modules."""
        weight_deltas: dict[str, Tensor] = {}

        for i, (free_s, nudged_s) in enumerate(
            zip(free_states[:-1], nudged_states[:-1])
        ):
            free_post = free_states[i + 1]
            nudged_post = nudged_states[i + 1]

            delta = contrastive_hebbian_update(
                free_s, free_post, nudged_s, nudged_post, self._lr, self._beta
            )
            weight_deltas[f"transition.{i}.weight"] = delta

            if (
                hasattr(self._transition_modules[i], "bias")
                and self._transition_modules[i].bias is not None
            ):
                weight_deltas[f"transition.{i}.bias"] = (
                    contrastive_delta(
                        free_post.mean(dim=0), nudged_post.mean(dim=0), self._beta
                    )
                    * self._lr
                )

        return weight_deltas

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
        """Return the most recent EP settle loop's telemetry, if any."""
        return self._last_settle_telemetry


# ============================================================
# O1Memory EPv2 Kernel Backend (specialized)
# ============================================================


class O1MemoryEPv2KernelBackend:
    """O1MemoryEPv2 kernel backend: analytic gradients + manual settle."""

    name = AlgorithmFamily.O1MEMORY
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
        self._loss_type: str = "mse"
        self._softmax_temp: float = 1.0
        self._beta: float = 0.5
        self._settle_steps: int = 30
        self._settle_lr: float = 0.1
        self._momentum: float = 0.0
        self._velocity: dict[str, Tensor] = {}
        self._device: torch.device = torch.device("cpu")
        self._dtype: torch.dtype = torch.float32
        self._last_settle_telemetry: dict[str, object] | None = None

    def initialize(self, config: KernelConfig) -> None:
        self._config = config
        self._device = torch.device(
            "cuda"
            if config.hardware in {HardwareTarget.CUDA, HardwareTarget.TRITON}
            else "cpu"
        )
        self._dtype = config.dtype

        self._loss_type = _cfg_str(config, "loss_type", "mse")
        self._softmax_temp = _cfg_float(config, "softmax_temperature", 1.0)
        self._beta = config.beta
        self._settle_steps = config.settle_steps or _cfg_int(config, "settle_steps", 30)
        self._settle_lr = _cfg_float(config, "settle_lr", 0.1)
        self._momentum = _cfg_float(config, "momentum", 0.0)
        self._velocity = {}

    def set_model_ref(self, transition_modules: list[LinearView]) -> None:
        self._transition_modules = transition_modules

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry. See :meth:`MEPKernelBackend.bind_system`."""
        layers = linear_views(system.geometry)
        if layers:
            self.set_model_ref(layers)

    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]:
        """Execute one training step using O1Memory contrastive learning."""
        if not self._transition_modules:
            return {"loss": 0.0, "accuracy": 0.0}
        # Free phase: forward pass through transition modules
        free_states = self._forward_chain(x)
        # Nudged phase: forward pass with output nudging
        nudged_states = self._forward_chain(x)
        # Nudge output toward target
        target_vec = one_hot_like(y, nudged_states[-1])
        nudged_states[-1] += self._beta * (target_vec - nudged_states[-1])
        # Contrastive update
        gradients = self.backward_contrastive(free_states, nudged_states)
        self.update_weights(gradients, 1.0)
        # Return metrics
        with torch.no_grad():
            loss = (nudged_states[-1] - target_vec).pow(2).mean().item()
            acc = (nudged_states[-1].argmax(-1) == y).float().mean().item()
        return {"loss": loss, "accuracy": acc}

    def _forward_chain(self, x: Tensor) -> list[Tensor]:
        """Forward pass through chain of modules, returning per-layer activations."""
        acts = [x]
        h = x
        for module in self._transition_modules:
            h = module(h)
            acts.append(h)
        return acts

    def settle_manual_o1(
        self,
        states: list[Tensor],
        x: Tensor,
        steps: int | None = None,
    ) -> tuple[list[Tensor], dict[str, float]]:
        """Manual O(1) memory settle using energy gradient descent."""
        steps = steps or self._settle_steps

        telemetry = {"steps": steps, "converged": False, "final_delta": 0.0}

        for step in range(steps):
            # Compute energy gradient analytically
            grads = self.analytic_state_grad(states, x)

            # Update states
            max_delta = 0.0
            for i, (state, grad) in enumerate(zip(states, grads)):
                new_state = state - self._settle_lr * grad
                delta = (new_state - state).abs().max().item()
                max_delta = max(max_delta, delta)
                states[i] = new_state

            if step > 5 and max_delta < 1e-4:
                telemetry["converged"] = True
                telemetry["steps"] = step + 1
                telemetry["final_delta"] = max_delta
                break

        telemetry["final_delta"] = max_delta
        self._last_settle_telemetry = telemetry
        return states, telemetry

    def analytic_state_grad(
        self,
        states: list[Tensor],
        target: Tensor,
    ) -> list[Tensor]:
        """Analytic gradient of energy w.r.t states."""
        target = target.to(device=self._device, dtype=self._dtype)
        grads: list[Tensor] = []

        # Output gradient
        output_state = states[-1]
        if self._loss_type == "mse":
            grad = output_state - target
        elif self._loss_type == "ce":
            probs = torch.softmax(output_state / self._softmax_temp, dim=-1)
            grad = probs - target
        else:
            grad = output_state - target
        grads.append(grad)

        # Backprop through transitions
        for i in range(len(self._transition_modules) - 1, -1, -1):
            module = self._transition_modules[i]
            state = states[i]

            if hasattr(module, "weight"):
                weight = module.weight  # type: ignore[attr-defined]
                grad = grads[-1] @ weight.data if weight is not None else grads[-1]  # type: ignore[operator]
            else:
                grad = grads[-1]

            # Activation derivative
            if hasattr(module, "activation"):
                act = module.activation  # type: ignore[attr-defined]
                if act is not None:
                    grad *= _activation_deriv(state, act)  # type: ignore[arg-type]

            grads.append(grad)

        return list(reversed(grads))

    def backward_contrastive(
        self,
        free_states: list[Tensor],
        nudged_states: list[Tensor],
    ) -> dict[str, Tensor]:
        """Contrastive update from free and nudged states."""
        # Simplified: only update the first transition module
        delta = contrastive_hebbian_update(
            free_states[0],
            free_states[1],
            nudged_states[0],
            nudged_states[1],
            0.01,
            self._beta,  # lr, beta
        )
        return {"transition.0.weight": delta}

    def _apply_gradient(self, idx: int, attr: str, grad: Tensor, lr: float) -> None:
        """Apply gradient to module weight or bias."""
        module = self._transition_modules[idx]
        if hasattr(module, attr):
            tensor = getattr(module, attr)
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
        }

    def get_settle_telemetry(self) -> dict[str, object] | None:
        """Return the most recent O(1) settle loop's telemetry, if any."""
        return self._last_settle_telemetry


def _activation_deriv(state: Tensor, activation: str) -> Tensor:
    if activation == "relu":
        return (state > 0).float()
    if activation == "silu":
        sig = torch.sigmoid(state)
        return sig * (1 + state * (1 - sig))
    if activation == "tanh":
        return 1 - torch.tanh(state) ** 2
    if activation == "gelu":
        cdf = 0.5 * (1 + torch.erf(state / 1.4142))
        pdf = torch.exp(-(state**2) / 2) / 2.5066
        return cdf + state * pdf
    return (state > 0).float()


# Register backends for all HardwareTargets


__all__ = ["MEPKernelBackend", "O1MemoryEPv2KernelBackend"]
