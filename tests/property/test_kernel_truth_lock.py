"""Locks for kernel-backend truth declarations (TODO93, TODO137).

Capability flags are declarations every registered backend must make
explicitly. (The §9.2 stub lock tested the contrastive kernels,
deleted with that module in TODO137 Phase 10; the memory-stats legs
tested ``get_memory_stats``, deleted in TODO137 Phase 23 — no
production caller read the dict, so there is no measurement claim
left to lock.)
"""

from __future__ import annotations

import pytest
import torch

from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelConfig,
    KernelRegistry,
)


def _all_backend_classes() -> list[tuple[str, type]]:
    classes = {
        family.value: cls
        for family, by_hardware in KernelRegistry._backends.items()
        for cls in by_hardware.values()
    }
    return sorted(classes.items())


def _instantiate(cls: type) -> object:
    instance = cls()
    if hasattr(instance, "initialize"):
        instance.initialize(
            KernelConfig(
                algorithm=AlgorithmFamily.BACKPROP,
                hardware=HardwareTarget.CPU,
                extra={"input_dim": 8, "output_dim": 3},
            )
        )
    return instance


@pytest.mark.parametrize(("name", "cls"), _all_backend_classes())
def test_every_backend_declares_its_capabilities(name: str, cls: type) -> None:
    """``available`` and ``complexity_verified`` are declarations, not defaults."""
    assert hasattr(cls, "available"), f"{name} does not declare availability"
    assert hasattr(cls, "complexity_verified"), (
        f"{name} does not declare whether its memory class is measured"
    )
    if not cls.available:
        assert cls.unavailable_reason, f"{name} is unavailable without a reason"


@pytest.mark.parametrize(("name", "cls"), _all_backend_classes())
def test_no_backend_exposes_an_unbound_mode(name: str, cls: type) -> None:
    """TODO137 P11: layers come only from ``bind_system``; unbound refuses.

    ``set_model_ref`` (the private-stack injection seam) is gone from
    every registered backend, and an unbound ``train_step`` raises
    ``RuntimeError`` instead of training a stack the system never reads.
    """
    assert not hasattr(cls, "set_model_ref"), f"{name} still exposes set_model_ref"
    instance = _instantiate(cls)
    with pytest.raises(RuntimeError, match="not bound"):
        instance.train_step(torch.randn(2, 4), torch.randint(0, 2, (2,)))  # type: ignore[attr-defined]
