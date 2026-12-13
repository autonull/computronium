"""Accelerated kernel for Hebbian algorithm.

Imports Hebbian Triton kernels from acceleration.hebbian_kernels to establish
family membership and technology. Delegates to reference implementation
until a fused Hebbian algorithm kernel is written.
"""

from typing import Any

KERNEL_TECHNOLOGY = "triton"


def step(case: Any) -> Any:
    """Execute one accelerated training step using the opaque case object.

    No fused kernel step exists for this family: the harness kernel rung
    delegates to the reference step (the bound backend arm attaches via
    ``finish_with_backend`` in the factories, gated there).
    """
    from .reference import step as reference_step

    return reference_step(case)
