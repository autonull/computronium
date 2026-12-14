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

import importlib

import pytest
import torch

from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelConfig,
)

_BACKEND_MODULES = (
    "computronium.acceleration.backprop_kernels",
    "computronium.acceleration.bound_backends",
    "computronium.acceleration.eqprop_kernel_backend",
    "computronium.acceleration.fa_kernels",
    "computronium.acceleration.ff_kernels",
    "computronium.acceleration.hebbian_kernels",
    "computronium.acceleration.mep_kernels",
    "computronium.acceleration.pc_kernels",
    "computronium.acceleration.snn_kernels",
    "computronium.acceleration.tp_kernels",
)


def _all_backend_classes() -> list[tuple[str, type]]:
    """Every ``*KernelBackend`` class defined in the backend modules.

    Selection is the coordinate match (TODO138 deleted the write-only
    ``KernelRegistry``); this census enumerates the classes where they
    are defined instead of a registration table nobody read.
    """
    classes: dict[str, type] = {}
    for module_name in _BACKEND_MODULES:
        module = importlib.import_module(module_name)
        for name in dir(module):
            cls = getattr(module, name)
            if (
                isinstance(cls, type)
                and name.endswith("KernelBackend")
                and cls.__module__ == module_name
            ):
                classes[name] = cls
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
