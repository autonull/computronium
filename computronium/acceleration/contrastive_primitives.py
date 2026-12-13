"""Shared Contrastive Primitives for Kernel Backends.

Common operations used across bio-plausible algorithm kernels:
- Batched outer products
- Contrastive Hebbian deltas
- Spectral normalization
- STDP update
"""

from __future__ import annotations

import torch
from stability.spectral_norm import spectral_normalized_weight
from torch import Tensor


def batched_outer_product(src: Tensor, dst: Tensor) -> Tensor:
    """Batched outer product: (B, D_in) x (B, D_out) -> (D_out, D_in).

    Computes sum over batch: dst.T @ src / B
    """
    return (dst.T @ src) / src.shape[0]


def contrastive_delta(free: Tensor, nudged: Tensor, beta: float) -> Tensor:
    """Contrastive Hebbian update: (nudged - free) / beta.

    Args:
        free: Activations from free phase
        nudged: Activations from nudged/clamped phase
        beta: Nudge strength (non-zero)

    Returns:
        Weight delta for contrastive update
    """
    return (nudged - free) / beta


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


def contrastive_hebbian_update(
    src_free: Tensor,
    dst_free: Tensor,
    src_nudged: Tensor,
    dst_nudged: Tensor,
    lr: float,
    beta: float,
) -> Tensor:
    """Full contrastive Hebbian weight update.

    Delta W = lr * (dst_nudged.T @ src_nudged - dst_free.T @ src_free) / (beta * B)

    Args:
        src_free: Pre-synaptic free activations [B, D_in]
        dst_free: Post-synaptic free activations [B, D_out]
        src_nudged: Pre-synaptic nudged activations [B, D_in]
        dst_nudged: Post-synaptic nudged activations [B, D_out]
        lr: Learning rate
        beta: Nudge strength

    Returns:
        Weight delta [D_out, D_in]
    """
    free_update = batched_outer_product(src_free, dst_free)
    nudged_update = batched_outer_product(src_nudged, dst_nudged)
    return lr * contrastive_delta(free_update, nudged_update, beta)


def stdp_update(
    pre_spikes: Tensor,
    post_spikes: Tensor,
    tau_plus: float = 20.0,
    tau_minus: float = 20.0,
    A_plus: float = 0.01,
    A_minus: float = 0.01,
) -> Tensor:
    """STDP weight update from spike timing.

    Args:
        pre_spikes: Pre-synaptic spikes [B, N_pre, T]
        post_spikes: Post-synaptic spikes [B, N_post, T]
        tau_plus: LTP time constant
        tau_minus: LTD time constant
        A_plus: LTP amplitude
        A_minus: LTD amplitude

    Returns:
        Weight delta [N_post, N_pre]
    """
    # Correlation-based approximation over (batch, time):
    # LTP: post at t+1 with pre at t -> [N_post, N_pre]
    ltp = torch.einsum("bit,bjt->ij", post_spikes[:, :, 1:], pre_spikes[:, :, :-1])
    # LTD: post at t with pre at t+1 -> [N_post, N_pre]
    ltd = torch.einsum("bit,bjt->ij", post_spikes[:, :, :-1], pre_spikes[:, :, 1:])

    return A_plus * ltp - A_minus * ltd


__all__ = [
    "batched_outer_product",
    "contrastive_delta",
    "contrastive_hebbian_update",
    "spectral_norm_power_iteration",
    "stdp_update",
]
