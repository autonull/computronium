"""Accelerated kernel for Direct Feedback Alignment algorithm.

DFA's composed coordinate is the ``random_projections`` credit — the FA
arm — so the kernel rung is that arm's bound backend attached to the
reference-built system. There is no standalone DFA backend.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.acceleration.availability import triton_rung_available
from computronium.acceleration.dispatch import finish_with_backend
from computronium.algorithms.dfa.reference import build_system
from computronium.algorithms.dfa.spec import SPEC
from computronium.harness import seeded_rng

if TYPE_CHECKING:
    from computronium.algorithms.dfa.cases import Case

KERNEL_TECHNOLOGY = "triton"


def is_available() -> bool:
    """Whether the FA family's triton rung compiles here."""
    return triton_rung_available("fa")


def step(case: Case) -> dict[str, float]:
    """Execute one accelerated step, bound to the case's own system."""
    if not is_available():
        from .reference import step as reference_step

        return reference_step(case)

    with seeded_rng(case.config.get("seed", 0)):
        system = build_system(case)
        finish_with_backend(system, SPEC, "kernel")
        return system.train_step(case.state, case.target)
