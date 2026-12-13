"""Accelerated kernel for DiffusionEqprop algorithm.

Uses torch_compile for acceleration where available.
"""

from typing import Any

KERNEL_TECHNOLOGY = "torch_compile"


def step(case: Any) -> Any:
    """Execute one accelerated training step using the opaque case object.

    No fused kernel step exists for this family: the harness kernel rung
    delegates to the reference step (the bound backend arm attaches via
    ``finish_with_backend`` in the factories, gated there).
    """
    from .reference import step as reference_step

    return reference_step(case)
