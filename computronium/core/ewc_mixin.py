"""EWC Mixin — composition-based Elastic Weight Consolidation state.

Replaces dynamic ``model._ewc_fisher`` / ``model._ewc_optimal_params`` attributes
with a proper mixin that can be composed onto any model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, cast

import torch
from torch import nn

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator


class _DataLoader(Protocol):
    def __iter__(self) -> Iterator[tuple[torch.Tensor, torch.Tensor]]: ...
    def __len__(self) -> int: ...


@dataclass
class EWCState:
    """Per-task EWC state."""

    fisher: dict[int, torch.Tensor]
    optimal_params: dict[int, torch.Tensor]


class EWCMixin:
    """Mixin providing Elastic Weight Consolidation (EWC) buffers.

    Usage:
        class MyModel(nn.Module, EWCMixin):
            def __init__(self, ...):
                nn.Module.__init__(self)
                EWCMixin.__init__(self)
                ...

        model = MyModel(...)
        register_ewc(model)  # or model.ewc_register()
        update_fisher(model, dataloader, task_id)
        loss = compute_ewc_loss(model, task_id)
    """

    # Type annotations for expected host attributes (for pyright)
    _ewc_fisher: dict[int, dict[int, torch.Tensor]]
    _ewc_optimal_params: dict[int, dict[int, torch.Tensor]]

    def __init__(self) -> None:
        self._ewc_fisher = {}
        self._ewc_optimal_params = {}

    def train(self, mode: bool = True): ...  # pragma: no cover
    def parameters(self) -> Iterable[torch.Tensor]: ...  # pragma: no cover
    def zero_grad(self, set_to_none: bool = True) -> None: ...  # pragma: no cover
    def __call__(
        self, x: torch.Tensor, *args, **kwargs
    ) -> torch.Tensor: ...  # pragma: no cover

    def ewc_register(self) -> None:
        """Register EWC buffers (idempotent)."""
        if not hasattr(self, "_ewc_fisher"):
            self._ewc_fisher = {}
        if not hasattr(self, "_ewc_optimal_params"):
            self._ewc_optimal_params = {}

    def ewc_update_fisher(
        self,
        dataloader: _DataLoader,
        task_id: int,
        loss_fn=None,
    ) -> None:
        """Compute Fisher information for a task and store in EWC buffers."""
        import torch.nn.functional as F  # ruff: ignore[lowercase-imported-as-non-lowercase]

        host = cast("nn.Module", self)
        host.train()
        fisher: dict[int, torch.Tensor] = {}
        for p in host.parameters():
            fisher[id(p)] = torch.zeros_like(p)

        for x, y in dataloader:
            host.zero_grad()
            output = host(x)
            loss_f = loss_fn or F.cross_entropy
            loss = loss_f(output, y)
            loss.backward()
            for p in host.parameters():
                if p.grad is not None:
                    fisher[id(p)] += p.grad.pow(2) / len(dataloader)

        self._ewc_fisher[task_id] = fisher
        self._ewc_optimal_params[task_id] = {
            id(p): p.data.clone() for p in host.parameters()
        }

    def ewc_compute_loss(self, task_id: int, ewc_lambda: float = 0.1) -> torch.Tensor:
        """Compute EWC regularization loss for a task."""
        host = cast("nn.Module", self)
        ewc_fisher = self._ewc_fisher.get(task_id)
        if ewc_fisher is None:
            return torch.tensor(0.0, device=next(host.parameters()).device)

        optimal = self._ewc_optimal_params.get(task_id, {})
        loss = torch.tensor(0.0, device=next(host.parameters()).device)

        for p in host.parameters():
            pid = id(p)
            if pid in ewc_fisher and pid in optimal:
                loss += ewc_lambda * (ewc_fisher[pid] * (p - optimal[pid]).pow(2)).sum()

        return loss

    def ewc_get_state(self, task_id: int) -> EWCState | None:
        """Get EWC state for a task."""
        fisher = self._ewc_fisher.get(task_id)
        if fisher is None:
            return None
        return EWCState(
            fisher=fisher,
            optimal_params=self._ewc_optimal_params.get(task_id, {}),
        )

    def ewc_clear(self) -> None:
        """Clear all EWC state."""
        self._ewc_fisher.clear()
        self._ewc_optimal_params.clear()


# Backward-compatible module-level functions (delegate to mixin methods)


def register_ewc(model: nn.Module) -> None:
    """Register EWC buffers on a model (backward compat)."""
    if isinstance(model, EWCMixin):
        model.ewc_register()
    else:
        # Fallback for models without the mixin
        model._ewc_fisher = {}  # type: ignore[attr-defined]
        model._ewc_optimal_params = {}  # type: ignore[attr-defined]


def update_fisher(
    model: nn.Module,
    dataloader: _DataLoader,
    task_id: int,
    loss_fn=None,
) -> None:
    """Compute Fisher information for a task (backward compat)."""
    if isinstance(model, EWCMixin):
        model.ewc_update_fisher(dataloader, task_id, loss_fn)
    else:
        # Fallback for models without the mixin
        import torch.nn.functional as F  # ruff: ignore[lowercase-imported-as-non-lowercase]

        model.train()
        fisher: dict[int, torch.Tensor] = {}
        for p in model.parameters():
            fisher[id(p)] = torch.zeros_like(p)

        for x, y in dataloader:
            model.zero_grad()
            output = model(x)
            loss_f = loss_fn or F.cross_entropy
            loss = loss_f(output, y)
            loss.backward()
            for p in model.parameters():
                if p.grad is not None:
                    fisher[id(p)] += p.grad.pow(2) / len(dataloader)

        if not hasattr(model, "_ewc_fisher"):
            model._ewc_fisher = {}  # type: ignore[attr-defined]
        if not hasattr(model, "_ewc_optimal_params"):
            model._ewc_optimal_params = {}  # type: ignore[attr-defined]

        model._ewc_fisher[task_id] = fisher  # type: ignore[attr-defined]
        model._ewc_optimal_params[task_id] = {  # type: ignore[attr-defined]
            id(p): p.data.clone() for p in model.parameters()
        }


def compute_ewc_loss(
    model: nn.Module, task_id: int, ewc_lambda: float = 0.1
) -> torch.Tensor:
    """Compute EWC regularization loss for a task (backward compat)."""
    if isinstance(model, EWCMixin):
        return model.ewc_compute_loss(task_id, ewc_lambda)

    ewc_fisher = getattr(model, "_ewc_fisher", None)
    if ewc_fisher is None or task_id not in ewc_fisher:
        return torch.tensor(0.0, device=next(model.parameters()).device)

    fisher = ewc_fisher[task_id]
    optimal = getattr(model, "_ewc_optimal_params", {})[task_id]
    loss = torch.tensor(0.0, device=next(model.parameters()).device)

    for p in model.parameters():
        pid = id(p)
        if pid in fisher and pid in optimal:
            loss += ewc_lambda * (fisher[pid] * (p - optimal[pid]).pow(2)).sum()

    return loss
