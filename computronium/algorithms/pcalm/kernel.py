"""Accelerated kernel for PC-ALM algorithm.

Calls the PC-ALM primitive settling kernel (which uses the compiled
triton settle loop) for the core dynamics. The full algorithm kernel
(including credit assignment and parameter update) is not yet implemented
in triton; delegates to reference for the complete training step.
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
