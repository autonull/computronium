"""Batched outer product shared by the contrastive kernel backends."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from torch import Tensor


def batched_outer_product(src: Tensor, dst: Tensor) -> Tensor:
    """Batched outer product: (B, D_in) x (B, D_out) -> (D_out, D_in).

    Computes sum over batch: dst.T @ src / B
    """
    return (dst.T @ src) / src.shape[0]


__all__ = ["batched_outer_product"]
