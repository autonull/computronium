"""Accelerated kernel for Target Propagation algorithm.

The kernel rung is the TP arm's bound backend attached to the
reference-built system, so one step trains the composed system itself
rather than a private layer stack.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.acceleration.backends import kernel_available
from computronium.acceleration.dispatch import finish_with_backend
from computronium.acceleration.tp_kernels import TRITON_IMPORTED_TP
from computronium.algorithms.tp.reference import build_system
from computronium.algorithms.tp.spec import SPEC
from computronium.harness import seeded_rng

if TYPE_CHECKING:
    from computronium.algorithms.tp.cases import Case

KERNEL_TECHNOLOGY = "triton"


def is_available() -> bool:
    """Check if Triton kernel is available."""
    return kernel_available(KERNEL_TECHNOLOGY) and TRITON_IMPORTED_TP


def step(case: Case) -> dict[str, float]:
    """Execute one accelerated step, bound to the case's own system."""
    if not is_available():
        from .reference import step as reference_step

        return reference_step(case)

    with seeded_rng(case.config.get("seed", 0)):
        system = build_system(case)
        finish_with_backend(system, SPEC, "kernel")
        return system.train_step(case.state, case.target)
