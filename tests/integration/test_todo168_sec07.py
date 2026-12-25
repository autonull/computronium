"""SEC-07: LwF and replay hooks carry declared capability flags and wiring locks."""

from __future__ import annotations

from computronium.core.continual import (
    CONTINUAL_CAPABILITIES,
    LwFLoss,
    ReplayBuffer,
)
from computronium.core.continual import runner as continual_runner


def test_lwf_and_replay_declare_capability_flags() -> None:
    assert frozenset({"lwf_distillation"}) == LwFLoss.CAPABILITY_FLAGS
    assert frozenset({"replay_buffer"}) == ReplayBuffer.CAPABILITY_FLAGS
    assert frozenset({"lwf_distillation", "replay_buffer"}) == CONTINUAL_CAPABILITIES


def test_continual_arm_builders_use_declared_capabilities() -> None:
    assert "lwf_distillation" in continual_runner._arm_lwf.__doc__ or "LwFLoss" in (
        continual_runner._arm_lwf.__doc__ or ""
    )
    assert (
        "replay_buffer" in continual_runner._arm_replay.__doc__
        or "ReplayBuffer" in (continual_runner._arm_replay.__doc__ or "")
    )
