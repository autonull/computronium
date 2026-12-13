"""Backend availability flags for the acceleration layer.

Single source for the two import-time probes every kernel module
gates on: ``TRITON_IMPORTED`` and ``HAS_CUPY``. The dispatcher /
profiler / benchmark machinery that used to live here had zero
consumers and was deleted in TODO137 P18 — backend selection is
spec-declared (`acceleration/dispatch.py`), never probed at runtime.
"""

__all__ = [
    "HAS_CUPY",
    "TRITON_IMPORTED",
]

# Triton availability
TRITON_IMPORTED = False
try:
    import triton
    import triton.language as tl
    from triton.language.extra import libdevice

    if hasattr(libdevice, "tanh"):
        TRITON_IMPORTED = True
except ImportError:
    triton = None
    tl = None

HAS_CUPY = False
try:  # ruff: ignore[too-many-statements-in-try-clause]
    import cupy as cp

    if hasattr(cp, "cuda") and cp.cuda.is_available():
        with cp.cuda.Device(0):
            _ = cp.array([1.0])
            _ = cp.random.rand(1)
        HAS_CUPY = True
    else:
        cp = None
except ImportError, RuntimeError, ValueError, TypeError:
    cp = None
    HAS_CUPY = False
