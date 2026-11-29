"""
Elastic Weight Consolidation (EWC) utilities.

Canonical EWC utilities moved from zoo/optimizers/ewc.py to core/ per REFACTOR4.

The preferred API is the ``EWCMixin`` class which provides composition-based
EWC state management. Module-level functions are retained for backward
compatibility but delegate to the mixin when available.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.core.ewc_mixin import (
    EWCMixin,
)
from computronium.core.ewc_mixin import (
    compute_ewc_loss as _compute_ewc_loss,
)
from computronium.core.ewc_mixin import (
    register_ewc as _register_ewc,
)
from computronium.core.ewc_mixin import (
    update_fisher as _update_fisher,
)

if TYPE_CHECKING:
    import torch
    from torch import nn

    from computronium.core.ewc_mixin import _DataLoader

__all__ = [
    "EWCMixin",
    "compute_ewc_loss",
    "register_ewc",
    "update_fisher",
]


def register_ewc(model: nn.Module) -> None:
    """Register EWC buffers on a model."""
    _register_ewc(model)


def update_fisher(
    model: nn.Module,
    dataloader: _DataLoader,
    task_id: int,
    loss_fn=None,
) -> None:
    """Compute Fisher information for a task and store in model's EWC buffers.

    Args:
        model: The model being trained (must have EWC buffers registered).
        dataloader: DataLoader for the task data.
        task_id: Unique identifier for this task.
        loss_fn: Loss function (default: cross_entropy).
    """
    _update_fisher(model, dataloader, task_id, loss_fn)


def compute_ewc_loss(
    model: nn.Module, task_id: int, ewc_lambda: float = 0.1
) -> torch.Tensor:
    """Compute EWC regularization loss for a task."""
    return _compute_ewc_loss(model, task_id, ewc_lambda)
