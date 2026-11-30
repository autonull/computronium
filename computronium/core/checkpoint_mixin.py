"""Checkpoint mixin — unified save/load using core.checkpoint.Checkpoint.

Provides ``save_checkpoint`` and ``load_checkpoint`` methods that wrap the
canonical ``core.checkpoint`` helpers, eliminating the 6+ ad-hoc
implementations scattered across the codebase.
"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import TYPE_CHECKING, Self, cast

from computronium.core.checkpoint import (
    Checkpoint,
    load_checkpoint_into_model,
    save_checkpoint,
)
from computronium.core.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    import torch
    from torch import nn

logger = get_logger()


class CheckpointMixin:
    """Mixin providing standardized checkpoint save/load.

    Expected attributes on the host class:
        - ``config`` with optional ``to_dict()`` method or dataclass
        - ``_step_count: int`` (training step counter)
        - ``_epoch: int`` (current epoch, optional)
    """

    # Type annotations for expected host attributes (for pyright)
    _step_count: int
    _epoch: int

    def state_dict(self) -> dict[str, torch.Tensor]: ...  # pragma: no cover
    def parameters(self) -> Iterable[torch.Tensor]: ...  # pragma: no cover
    def load_state_dict(
        self, state_dict: dict[str, torch.Tensor], strict: bool = True
    ): ...  # pragma: no cover

    def save_checkpoint(
        self: Self,
        path: str | Path,
        metadata: dict | None = None,
        *,
        optimizer_state: dict | None = None,
        scheduler_state: dict | None = None,
    ) -> None:
        """Save model checkpoint to disk.

        Args:
            path: Destination path (typically ``.pt``).
            metadata: Optional extra metadata to store.
            optimizer_state: Optional optimizer state dict.
            scheduler_state: Optional scheduler state dict.
        """
        host = cast("nn.Module", self)
        config_dict: dict[str, object] = {}
        cfg = host.config
        if cfg is not None:
            if hasattr(cfg, "to_dict"):
                config_dict = cfg.to_dict()  # type: ignore[attr-defined]
            elif is_dataclass(cfg):
                config_dict = asdict(cfg)

        epoch = getattr(host, "_epoch", 0)
        global_step = getattr(host, "_step_count", 0)

        ckpt: Checkpoint = {
            "model_state_dict": host.state_dict(),
            "optimizer_state_dict": optimizer_state,
            "scheduler_state_dict": scheduler_state,
            "config": config_dict,
            "epoch": epoch,
            "global_step": global_step,
            "metadata": metadata or {},
        }

        save_checkpoint(path, ckpt)
        logger.info(
            "Checkpoint saved: %s (epoch %d, step %d)", path, epoch, global_step
        )

    def load_checkpoint(
        self: Self,
        path: str | Path,
        *,
        device: torch.device | str | None = None,
        strict: bool = True,
        load_optimizer: bool = True,
        load_scheduler: bool = True,
    ) -> Checkpoint:
        """Load model checkpoint from disk.

        Args:
            path: Checkpoint path.
            device: Target device (default: current model device).
            strict: Whether to enforce strict key matching.
            load_optimizer: Whether to return optimizer state in checkpoint.
            load_scheduler: Whether to return scheduler state in checkpoint.

        Returns:
            The full checkpoint dict (contains optimizer/scheduler states if present).
        """
        host = cast("nn.Module", self)
        if device is None:
            device = next(host.parameters()).device

        checkpoint = load_checkpoint_into_model(
            path, host, strict=strict, map_location=device
        )

        if hasattr(host, "_epoch"):
            setattr(host, "_epoch", checkpoint.get("epoch", 0))
        if hasattr(host, "_step_count"):
            setattr(host, "_step_count", checkpoint.get("global_step", 0))

        logger.info(
            "Checkpoint loaded: %s (epoch %d, step %d)",
            path,
            host._epoch,
            host._step_count,
        )
        return checkpoint
