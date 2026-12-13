"""Safe Triton kernel launch utilities.

Provides exception handling for Triton kernel launches, catching:
- OutOfResources: GPU resource exhaustion (shared memory, registers, threads)
- CompilationError: Shape mismatches, invalid kernel configuration
- InterpreterError: Runtime interpreter failures
- TritonError: Base class for other Triton errors

On any Triton error, falls back to a provided torch implementation or re-raises.
"""

from __future__ import annotations

import logging
import warnings
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)

T = TypeVar("T")


def _get_triton_exceptions() -> tuple[
    type[BaseException], type[BaseException], type[BaseException], type[BaseException]
]:
    """Lazily import Triton exception classes."""
    try:
        import triton
    except ImportError, AttributeError:
        # Triton not available or version mismatch - return dummy classes
        class OutOfResourcesError(Exception):
            pass

        class CompilationErrorError(Exception):
            pass

        class InterpreterErrorError(Exception):
            pass

        class TritonErrorError(Exception):
            pass

        return (
            OutOfResourcesError,
            CompilationErrorError,
            InterpreterErrorError,
            TritonErrorError,
        )
    else:
        return (
            triton.OutOfResources,
            triton.CompilationError,
            triton.InterpreterError,
            triton.TritonError,
        )


OutOfResourcesError, CompilationErrorError, InterpreterErrorError, TritonErrorError = (
    _get_triton_exceptions()
)


def safe_triton_launch[T](
    kernel_fn: Callable[..., T],
    *args,
    grid: tuple[int, ...] | None = None,
    fallback_fn: Callable[..., T] | None = None,
    kernel_name: str = "unknown",
    **kwargs,
) -> T | None:
    """
    Launch a Triton kernel with proper exception handling.

    Catches:
    - OutOfResources: GPU resource exhaustion (shared memory, registers, threads)
    - CompilationError: Shape mismatches, invalid kernel configuration
    - InterpreterError: Runtime interpreter failures
    - TritonError: Base class for other Triton errors

    On any Triton error, falls back to the provided fallback_fn or re-raises.

    Args:
        kernel_fn: The compiled Triton kernel (JITFunction) to launch
        *args: Positional arguments for the kernel
        grid: Optional grid tuple for kernel launch (e.g., (grid_x, grid_y))
        fallback_fn: Optional fallback function (typically torch implementation)
        kernel_name: Name for logging
        **kwargs: Keyword arguments for the kernel (including block size constants)

    Returns:
        Result from kernel_fn or fallback_fn (typically None for in-place kernels)

    Raises:
        Exception: If no fallback_fn and kernel fails
    """
    try:
        if grid is not None:
            # Triton kernel launch with grid (subscript notation)
            kernel_fn[grid](*args, **kwargs)  # type: ignore[operator]
        else:
            # Regular function call
            kernel_fn(*args, **kwargs)
    except OutOfResourcesError as exc:
        msg = f"Triton kernel '{kernel_name}' out of resources: {exc}"
        logger.warning(msg)
        warnings.warn(msg, RuntimeWarning)
        if fallback_fn is not None:
            return fallback_fn(*args, **kwargs)
        raise
    except CompilationErrorError as exc:
        msg = f"Triton kernel '{kernel_name}' compilation error (likely shape mismatch): {exc}"
        logger.warning(msg)
        warnings.warn(msg, RuntimeWarning)
        if fallback_fn is not None:
            return fallback_fn(*args, **kwargs)
        raise
    except InterpreterErrorError as exc:
        msg = f"Triton kernel '{kernel_name}' interpreter error: {exc}"
        logger.warning(msg)
        warnings.warn(msg, RuntimeWarning)
        if fallback_fn is not None:
            return fallback_fn(*args, **kwargs)
        raise
    except TritonErrorError as exc:
        msg = f"Triton kernel '{kernel_name}' error: {exc}"
        logger.warning(msg)
        warnings.warn(msg, RuntimeWarning)
        if fallback_fn is not None:
            return fallback_fn(*args, **kwargs)
        raise
    return None  # In-place kernels typically return None


__all__ = ["safe_triton_launch"]
