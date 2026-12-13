"""Locks for the memory-truth pass (TODO93 §9.1).

A declared memory class is not a measurement, so a backend that has not
been measured must report ``None`` rather than a fabricated zero. This
lock fails on the pre-TODO93 code: every backend returned
``activations_mb: 0.0``. (The §9.2 stub lock tested the contrastive
kernels, deleted with that module in TODO137 Phase 10.)
"""

from __future__ import annotations

from pathlib import Path

import pytest
import torch

from computronium.acceleration.backprop_kernels import BackpropKernelBackend
from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelConfig,
    KernelRegistry,
)

_ACCELERATION = Path(__file__).resolve().parents[2] / "computronium" / "acceleration"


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


def test_no_backend_hands_back_a_fabricated_activation_measurement() -> None:
    """The static half of the lock: the zero literal is gone from the package.

    A per-instance check cannot reach every backend (several need a bound layer
    stack before their stats dict exists), so the source scan pins the pattern
    that was the defect: a hardcoded ``activations_mb: 0.0`` in any kernel.
    """
    offenders = [
        path.name
        for path in _ACCELERATION.glob("*.py")
        if '"activations_mb": 0.0' in path.read_text()
    ]
    assert not offenders, (
        "kernels report a fabricated activation measurement rather than "
        f"None: {offenders}"
    )


def test_an_unbound_reading_of_a_verified_backend_is_none() -> None:
    """The dynamic half: an unmeasured term travels as ``None``, not zero."""
    kernel = BackpropKernelBackend()
    kernel.initialize(
        KernelConfig(
            algorithm=AlgorithmFamily.BACKPROP,
            hardware=HardwareTarget.CPU,
            extra={"input_dim": 8, "output_dim": 3},
        )
    )
    kernel.set_model_ref([torch.nn.Linear(8, 6), torch.nn.Linear(6, 3)])
    stats = kernel.get_memory_stats()
    assert stats["activations_mb"] is None
    params_mb = stats["params_mb"]
    assert params_mb is not None and params_mb > 0.0
