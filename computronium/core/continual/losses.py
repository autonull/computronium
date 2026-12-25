"""Continual learning losses: LwF and Synaptic Intelligence."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Protocol

if TYPE_CHECKING:
    from collections.abc import Iterator

import torch
import torch.nn.functional as F  # ruff: ignore[lowercase-imported-as-non-lowercase]
from torch import Tensor, nn

from computronium.core.continual.constants import CL_CLASSES_PER_TASK


class ParameterSource(Protocol):
    """The model surface Synaptic Intelligence reads."""

    def named_parameters(
        self, prefix: str = "", recurse: bool = True, remove_duplicate: bool = True
    ) -> Iterator[tuple[str, Tensor]]:
        """Every named parameter."""
        ...

    def parameters(self, recurse: bool = True) -> Iterator[Tensor]:
        """Every parameter value."""
        ...


class LwFLoss(nn.Module):
    """LwF loss: distillation from previous model + current task CE."""

    CAPABILITY_FLAGS: ClassVar[frozenset[str]] = frozenset({"lwf_distillation"})

    def __init__(self, temperature: float = 2.0, lambda_lwf: float = 1.0):
        super().__init__()
        self.temperature = temperature
        self.lambda_lwf = lambda_lwf
        self.prev_model: nn.Module | None = None

    def set_prev_model(self, model: nn.Module) -> None:
        """Set the previous model for distillation."""
        self.prev_model = model
        for p in self.prev_model.parameters():
            p.requires_grad_(False)
        self.prev_model.eval()

    def forward(
        self,
        logits: Tensor,
        targets: Tensor,
        task_id: int,
        prev_logits: Tensor | None = None,
    ) -> Tensor:
        """Compute loss: CE on current task classes + distillation from previous model.

        Args:
            logits: Full 10-class logits [batch, 10]
            targets: Target labels (0 or 1 for current task)
            task_id: Current task ID
            prev_logits: Previous model's full 10-class logits [batch, 10]
        """
        # Current task classes
        task_start = task_id * CL_CLASSES_PER_TASK
        task_end = task_start + CL_CLASSES_PER_TASK
        task_logits = logits[:, task_start:task_end]
        # Map targets 0/1 to 0/1 for the task's 2 classes
        task_targets = targets % CL_CLASSES_PER_TASK
        ce_loss = F.cross_entropy(task_logits, task_targets)

        if self.prev_model is None or task_id == 0 or prev_logits is None:
            return ce_loss

        # Distillation loss on old task logits
        distill = self.distill_only(logits, task_id, prev_logits)
        if distill is None:
            return ce_loss
        return ce_loss + distill

    def distill_only(
        self, logits: Tensor, task_id: int, prev_logits: Tensor
    ) -> Tensor | None:
        """Return only the LwF distillation term (CE is handled by the caller).

        Returns None when there is no prior model / no old classes to distill.
        """
        if self.prev_model is None or task_id == 0 or prev_logits is None:
            return None
        num_old_classes = task_id * CL_CLASSES_PER_TASK
        if num_old_classes <= 0:
            return None
        soft_targets = F.softmax(
            prev_logits[:, :num_old_classes] / self.temperature, dim=1
        )
        soft_logits = F.log_softmax(
            logits[:, :num_old_classes] / self.temperature, dim=1
        )
        distill = F.kl_div(soft_logits, soft_targets, reduction="batchmean") * (
            self.temperature**2
        )
        return self.lambda_lwf * distill


class SynapticIntelligence:
    """Synaptic Intelligence: importance-weighted parameter regularization.

    Computes per-parameter importance (omega) online during training,
    then regularizes changes to important parameters.
    Works with pseudo-gradients from local credit assignment.
    """

    def __init__(
        self,
        model: ParameterSource,
        xi: float = 0.1,
        epsilon: float = 1e-3,
        *,
        rho: float = 1.0,
        omega_cap: float | None = None,
    ):
        self.model = model
        self.xi = xi
        self.epsilon = epsilon
        self.rho = rho
        self.omega_cap = omega_cap
        self.omega: dict[int, Tensor] = {}  # Parameter importance
        self.prev_params: dict[int, Tensor] = {}  # Parameters at task boundary
        self.W: dict[int, Tensor] = {}  # Accumulated parameter-specific contribution
        self._pseudo_grads_accum: dict[int, Tensor] = {}  # Accumulated pseudo-grads

    def start_task(self) -> None:
        """Call at the start of each new task."""
        # Store current parameters as reference for this task
        for _name, param in self.model.named_parameters():
            pid = id(param)
            self.prev_params[pid] = param.data.clone()
            if pid not in self.W:
                self.W[pid] = torch.zeros_like(param.data)
            if pid not in self._pseudo_grads_accum:
                self._pseudo_grads_accum[pid] = torch.zeros_like(param.data)

    def accumulate_pseudo_grads(self, pseudo_grads: list[Tensor], geometry) -> None:
        """Accumulate pseudo-gradients for importance computation.

        Matches pseudo-gradients to parameters by learnable-weight order.
        """
        from computronium.ontology import _learnable_weight_names

        param_dict = dict(self.model.named_parameters())
        param_names = _learnable_weight_names(param_dict)
        for name, grad in zip(param_names, pseudo_grads, strict=True):
            pid = id(param_dict[name])
            self._pseudo_grads_accum[pid] += grad.detach()

    def update_importance(self) -> None:
        """Update parameter importance (omega) at task boundary."""
        for _name, param in self.model.named_parameters():
            pid = id(param)
            if pid in self.prev_params:
                # Delta from task start
                delta = param.data - self.prev_params[pid]
                # Accumulate contribution: path integral of pseudo-gradients * delta
                if pid in self._pseudo_grads_accum:
                    self.W[pid] += -self._pseudo_grads_accum[pid] * delta
                # Adaptive damping prevents a division by ~0 when a parameter
                # barely moves; the finite clamp keeps Omega representable.
                damping = self.epsilon + self.rho * float(delta.pow(2).mean().item())
                bound = (
                    self.omega_cap
                    if self.omega_cap is not None
                    else 1.0 / max(self.xi, 1e-6)
                )
                cap = min(
                    bound,
                    (torch.finfo(self.W[pid].dtype).max ** 0.5)
                    / max(1.0, abs(self.xi)),
                )
                self.omega[pid] = (
                    (self.W[pid] / (delta**2 + damping)).clamp(0.0, cap).nan_to_num(0.0)
                )
                # Reset for next task
                self.W[pid].zero_()
                self._pseudo_grads_accum[pid].zero_()

    def regularization_loss(self) -> Tensor:
        """Compute SI regularization loss."""
        if not self.omega:
            return torch.tensor(0.0, device=next(self.model.parameters()).device)

        loss = torch.tensor(0.0, device=next(self.model.parameters()).device)
        for _name, param in self.model.named_parameters():
            pid = id(param)
            if pid in self.omega and pid in self.prev_params:
                loss += (self.omega[pid] * (param - self.prev_params[pid]) ** 2).sum()
        return self.xi * loss

    def penalty_gradients(self) -> dict[int, Tensor]:
        """Gradient of the regularization loss per parameter id.

        The lifted update rule adds this to the task gradient; the formula
        stays here (the source of truth), not in the rule.
        """
        return {
            id(param): 2
            * self.xi
            * self.omega[id(param)]
            * (param.data - self.prev_params[id(param)])
            for _name, param in self.model.named_parameters()
            if id(param) in self.omega and id(param) in self.prev_params
        }

    def state_bytes(self) -> int:
        """Bytes of importance, anchor, path-integral and accumulator state."""
        return sum(
            t.numel() * t.element_size()
            for state in (
                self.omega,
                self.prev_params,
                self.W,
                self._pseudo_grads_accum,
            )
            for t in state.values()
        )


__all__ = ["LwFLoss", "ParameterSource", "SynapticIntelligence"]
