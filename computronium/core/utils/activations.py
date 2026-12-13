"""Canonical activation and spectral-norm utilities.

Single source of truth for activation lookup, approximate spectral norm
(power iteration), and the NumPy/CuPy array-library helpers that several
``acceleration`` modules previously duplicated.

Centralising these utilities removes ad-hoc ``match`` blocks and inline
power-iteration code that had drifted out of sync between
``core/model.py``, ``equitile/core/model.py`` and ``acceleration``.
"""

from __future__ import annotations

import math
from typing import Literal, Protocol, cast

import numpy as np
import torch
from stability.spectral_norm import spectral_norm_power_iteration
from torch import nn

from computronium.core.logging import get_logger

logger = get_logger()

__all__ = [
    "ActivationName",
    "ArrayNamespace",
    "apply_activation_derivative",
    "approx_spectral_norm",
    "cross_entropy",
    "get_activation",
    "get_backend",
    "softmax",
    "spectral_normalize",
    "tanh_deriv",
    "to_numpy",
]

type ActivationName = Literal["silu", "relu", "tanh", "gelu", "mish"]

_ACTIVATIONS: dict[str, type[nn.Module]] = {
    "silu": nn.SiLU,
    "swish": nn.SiLU,
    "relu": nn.ReLU,
    "tanh": nn.Tanh,
    "gelu": nn.GELU,
    "mish": nn.Mish,
}


def get_activation(
    name: str,
    default: str | type[nn.Module] = nn.ReLU,
) -> nn.Module:
    """Return an instantiated activation module by name.

    Lookup is case-insensitive. Unknown names fall back to ``default``:
    either an activation name string (e.g. ``"relu"``, ``"gelu"``) or an
    ``nn.Module`` class. This lets call-sites preserve their original
    default-activation policy (``core`` historically defaulted to ``ReLU``,
    ``equitile`` to ``GELU``) while sharing one implementation.

    Args:
        name: Activation name (e.g. ``"silu"``, ``"gelu"``).
        default: Fallback activation name or ``nn.Module`` class.

    Returns:
        A new instance of the requested activation module.
    """
    cls = _ACTIVATIONS.get(name.lower())
    if cls is None:
        if isinstance(default, str):
            cls = _ACTIVATIONS.get(default.lower(), nn.ReLU)
        else:
            cls = default
    return cls()


def apply_activation_derivative(
    grad_h: torch.Tensor,
    pre_activation: torch.Tensor,
    activation: nn.Module,
) -> torch.Tensor:
    """Multiply ``grad_h`` by f'(x), the derivative at the **pre**-activation.

    ``pre_activation`` must be the layer's input to the activation module, not
    its output: every branch below is a function of x, and the SiLU and GELU
    branches have no closed form in terms of f(x).

    Args:
        grad_h: The gradient flowing into the activation.
        pre_activation: The activation module's input.
        activation: The activation module.

    Returns:
        The gradient scaled by the activation's derivative.
    """
    x = pre_activation
    if isinstance(activation, nn.SiLU):
        sig = torch.sigmoid(x)
        return grad_h * sig * (1 + x * (1 - sig))
    if isinstance(activation, nn.ReLU):
        return grad_h * (x > 0).to(grad_h.dtype)
    if isinstance(activation, nn.Tanh):
        return grad_h * (1 - torch.tanh(x) ** 2)
    if isinstance(activation, nn.GELU):
        cdf = 0.5 * (1 + torch.erf(x / math.sqrt(2)))
        pdf = torch.exp(-(x**2) / 2) / math.sqrt(2 * math.pi)
        return grad_h * (cdf + x * pdf)
    return grad_h * (x > 0).to(grad_h.dtype)


def approx_spectral_norm(weight: torch.Tensor, n_iter: int = 10) -> float:
    """Approximate the largest singular value of ``weight`` via power iteration.

    Faster than a full SVD and sufficiently accurate for Lipschitz audits.
    Returns ``0.0`` for scalar/0-D tensors (which have no spectral norm).

    Args:
        weight: Weight tensor; the matrix is formed by flattening all but
            the leading dimension.
        n_iter: Number of power-iteration steps.

    Returns:
        Estimated spectral norm (largest singular value) as a Python float.
    """
    if weight.dim() < 2:
        return 0.0

    w_mat = weight.view(weight.size(0), -1)

    sigma, _u, _v = spectral_norm_power_iteration(w_mat, num_iters=n_iter)
    return sigma.item()


# ─── NumPy/CuPy array-library helpers ────────────────────────────────────
#
# These are the canonical implementations previously duplicated in
# ``acceleration/kernels.py``. Importing
# ``backends`` lazily-locally would create a cycle so the cupy availability
# flag is read inside each function.


class _RandomNamespace(Protocol):
    """The ``random`` submodule surface shared by ``numpy`` and ``cupy``."""

    def rand(self, *shape: int) -> np.ndarray: ...
    def randn(self, *shape: int) -> np.ndarray: ...


class _LinearAlgebraNamespace(Protocol):
    """The ``linalg`` submodule surface shared by ``numpy`` and ``cupy``."""

    def norm(self, x: np.ndarray, /) -> np.float64: ...


class ArrayNamespace(Protocol):
    """The NumPy-compatible module surface shared by ``numpy`` and ``cupy``.

    Both modules satisfy this structurally; CuPy adds device methods the paths
    here never call. Arrays are typed ``np.ndarray`` throughout because every
    call site treats them identically, whichever module produced them.
    """

    ndarray: type[np.ndarray]
    float32: type[np.float32]

    @property
    def random(self) -> _RandomNamespace: ...
    @property
    def linalg(self) -> _LinearAlgebraNamespace: ...

    def abs(self, x: np.ndarray, /) -> np.ndarray: ...
    def arange(self, stop: int, /) -> np.ndarray: ...
    def argmax(self, x: np.ndarray, /, *, axis: int) -> np.ndarray: ...
    def asarray(self, obj: object, /) -> np.ndarray: ...
    def clip(self, x: np.ndarray, lo: float, hi: float, /) -> np.ndarray: ...
    def exp(self, x: np.ndarray, /) -> np.ndarray: ...
    def log(self, x: np.ndarray, /) -> np.ndarray: ...
    def max(
        self, x: np.ndarray, /, *, axis: int | None = None, keepdims: bool = False
    ) -> np.ndarray: ...
    def mean(
        self, x: np.ndarray, /, *, axis: int | None = None, keepdims: bool = False
    ) -> np.ndarray: ...
    def sqrt(self, x: np.ndarray | float, /) -> np.ndarray: ...
    def std(
        self, x: np.ndarray, /, *, axis: int | None = None, keepdims: bool = False
    ) -> np.ndarray: ...
    def sum(
        self, x: np.ndarray, /, *, axis: int | None = None, keepdims: bool = False
    ) -> np.ndarray: ...
    def tanh(self, x: np.ndarray, /) -> np.ndarray: ...
    def zeros(
        self,
        shape: int | tuple[int, ...],
        /,
        dtype: np.dtype[np.float32] | type[np.float32] | None = None,
    ) -> np.ndarray: ...
    def zeros_like(self, x: np.ndarray, /) -> np.ndarray: ...


def _has_cupy() -> bool:
    from computronium.acceleration.backends import HAS_CUPY

    return HAS_CUPY


def get_backend(use_gpu: bool) -> ArrayNamespace:
    """Return the appropriate array library (CuPy when GPU+CUDA, else NumPy)."""
    if use_gpu and _has_cupy():
        import cupy as cp

        return cast("ArrayNamespace", cp)
    return np


def to_numpy(arr: object) -> np.ndarray:
    """Convert a NumPy or CuPy array to ``np.ndarray`` (no-op for NumPy)."""
    if _has_cupy():
        try:
            import cupy as cp

            if type(arr).__module__.startswith("cupy"):
                return cp.asnumpy(arr)
        except ImportError:
            pass
    return cast("np.ndarray", arr)


def softmax(x: np.ndarray, xp: ArrayNamespace | None = None) -> np.ndarray:
    """Numerically stable softmax along the last axis."""
    if xp is None:
        xp = np
    x_max = xp.max(x, axis=-1, keepdims=True)
    exp_x = xp.exp(x - x_max)
    return exp_x / xp.sum(exp_x, axis=-1, keepdims=True)


def cross_entropy(
    logits: np.ndarray, targets: np.ndarray, xp: ArrayNamespace | None = None
) -> float:
    """Mean cross-entropy loss from logits and integer targets."""
    if xp is None:
        xp = np
    batch_size = logits.shape[0]
    probs = softmax(logits, xp)
    probs = xp.clip(probs, 1e-10, 1.0)
    log_probs = xp.log(probs)
    loss = -xp.sum(log_probs[xp.arange(batch_size), targets]) / batch_size
    return float(loss)


def tanh_deriv(x: np.ndarray, xp: ArrayNamespace | None = None) -> np.ndarray:
    """Derivative of tanh: ``1 - tanh(x)^2``."""
    if xp is None:
        xp = np
    return 1 - xp.tanh(x) ** 2


def spectral_normalize(
    w_matrix: np.ndarray,
    num_iters: int = 5,
    u: np.ndarray | None = None,
    xp: ArrayNamespace | None = None,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Power-iteration spectral normalization of weight matrix ``W``.

    Normalizes ``W`` by its largest singular value (≈1 operator norm), which
    keeps the Lipschitz constant of the layer below 1.

    Args:
        w_matrix: Weight matrix ``[out_dim, in_dim]``.
        num_iters: Power-iteration steps (one is typically enough).
        u: Optional warm-start left singular vector.
        xp: Array module (``np`` or ``cp``); defaults to NumPy.

    Returns:
        ``(W_normalized, u_new, sigma)`` where ``sigma`` is the estimated
        spectral norm.
    """
    if xp is None:
        xp = np
    out_dim, _in_dim = w_matrix.shape

    if u is None:
        u = xp.random.randn(out_dim).astype(w_matrix.dtype)
    u = u / xp.linalg.norm(u)  # ruff: ignore[non-augmented-assignment]

    for _ in range(num_iters):
        v = w_matrix.T @ u
        v = v / (xp.linalg.norm(v) + 1e-12)  # ruff: ignore[non-augmented-assignment]
        u = w_matrix @ v
        u = u / (xp.linalg.norm(u) + 1e-12)  # ruff: ignore[non-augmented-assignment]

    sigma = float(u @ w_matrix @ v)
    w_normalized = w_matrix / (sigma + 1e-12)

    return w_normalized, u, sigma
