"""Shared Contrastive Primitives for Kernel Backends.

Common operations used across bio-plausible algorithm kernels:
- Batched outer products
- Spectral normalization
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from stability.spectral_norm import spectral_normalized_weight

if TYPE_CHECKING:
    from torch import Tensor


def batched_outer_product(src: Tensor, dst: Tensor) -> Tensor:
    """Batched outer product: (B, D_in) x (B, D_out) -> (D_out, D_in).

    Computes sum over batch: dst.T @ src / B
    """
    return (dst.T @ src) / src.shape[0]


def spectral_norm_power_iteration(
    W: Tensor,
    u: Tensor | None = None,
    num_iters: int = 1,
) -> tuple[Tensor, Tensor, float]:
    """Power iteration spectral normalization.

    Args:
        W: Weight matrix [out_dim, in_dim]
        u: Previous u vector for warm start [out_dim]
        num_iters: Number of power iterations

    Returns:
        (W_normalized, u_new, sigma)
    """
    W_normalized, u, sigma = spectral_normalized_weight(W, u=u, num_iters=num_iters)
    return W_normalized, u, sigma.item()


__all__ = [
    "batched_outer_product",
    "spectral_norm_power_iteration",
]
