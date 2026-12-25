"""Declared capability flags for the continual-learning hooks."""

from __future__ import annotations

from computronium.core.continual.buffers import ReplayBuffer
from computronium.core.continual.losses import LwFLoss

CONTINUAL_CAPABILITIES: frozenset[str] = (
    LwFLoss.CAPABILITY_FLAGS | ReplayBuffer.CAPABILITY_FLAGS
)

__all__ = ["CONTINUAL_CAPABILITIES"]
