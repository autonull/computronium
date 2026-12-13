"""Locks for kernel-backend binding honesty (TODO137).

The remaining lock is the bound-only contract: layers come only
from ``bind_system``. (Earlier legs tested surfaces deleted as
zero-reader: the §9.2 stub lock with the contrastive kernels in
Phase 10, ``get_memory_stats`` in Phase 23, and the protocol
capability declarations — ``available``, ``complexity_verified``,
``supported_dtypes``, ``requires_settle``, ``locality_level``, …
— in Phase 25, when the audit showed no production reader for any
of them; ``supports_momentum`` stays, read by the attach gate.)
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
