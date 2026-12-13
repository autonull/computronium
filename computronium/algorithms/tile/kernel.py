"""Accelerated kernel for TileNet algorithm.

The kernel rung is the tile_mesh arm's bound TileMesh backend attached
to the reference-built system; the tile family's triton kernels in
``acceleration.tile_kernels`` remain its compile surface.
"""

from typing import Any

from computronium.acceleration.availability import triton_rung_available
from computronium.acceleration.dispatch import finish_with_backend
from computronium.algorithms.tile.reference import build_system
from computronium.algorithms.tile.spec import SPEC
from computronium.harness import seeded_rng

KERNEL_TECHNOLOGY = "triton"


def is_available() -> bool:
    """Whether this rung can run here: the family's Triton kernels compile."""
    return triton_rung_available("tile")


def step(case: Any) -> Any:
    """Execute one accelerated step, bound to the case's own system."""
    if not is_available():
        from .reference import step as reference_step

        return reference_step(case)

    with seeded_rng(case.config.get("seed", 0)):
        system = build_system(case)
        finish_with_backend(system, SPEC, "kernel")
        return system.train_step(case.state, case.target)
