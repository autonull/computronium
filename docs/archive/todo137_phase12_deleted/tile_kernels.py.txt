"""Tile substrate kernels.

Tile-parallel triton kernels and tensor launchers extending
``core/tile/kernels.py``. There is no tile backend class: composed tile
cells train through the bound TileMesh backend
(``acceleration.bound_backends``), and this module is the tile family's
compile surface.
"""

from __future__ import annotations

import torch
from torch import Tensor

# ──────────────────────────────────────────────
# Triton Kernels for Tile Substrate
# ──────────────────────────────────────────────

try:  # ruff: ignore[too-many-statements-in-try-clause]
    import triton
    import triton.language as tl

    from computronium.acceleration import grid

    # ── Fused Tile Activity Update ─────────────────────────────────────────
    # Computes: activity = clamp(activity - step_size * importance * (error + lambda*activity + sum(feedback)))
    @triton.jit
    def _tile_activity_update_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        activity_ptr,
        error_ptr,
        feedback_ptr,  # [num_feedback, B, N] flattened
        feedback_strides,  # [num_feedback, 3] = [stride_b, stride_n, stride_f]
        num_feedback,
        out_ptr,
        step_size,
        importance,
        lambda_error,
        clamp_min,
        clamp_max,
        clamp,
        B,
        N,
        BLOCK_B: tl.constexpr,  # type: ignore[attr-defined]
        BLOCK_N: tl.constexpr,  # type: ignore[attr-defined]
    ):
        """Fused tile activity update for EP/PC/SNN algorithms."""
        pid_b = tl.program_id(0)
        pid_n = tl.program_id(1)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)
        offs_n = pid_n * BLOCK_N + tl.arange(0, BLOCK_N)

        mask_b = offs_b < B
        mask_n = offs_n < N

        # Load activity and error
        activity = tl.load(
            activity_ptr + offs_b[:, None] * N + offs_n[None, :],
            mask=mask_b[:, None] & mask_n[None, :],
            other=0.0,
        )
        error = tl.load(
            error_ptr + offs_b[:, None] * N + offs_n[None, :],
            mask=mask_b[:, None] & mask_n[None, :],
            other=0.0,
        )

        # Accumulate feedback from all sources
        grad = error + lambda_error * activity
        for f in range(num_feedback):
            fb = tl.load(
                feedback_ptr
                + f * feedback_strides[0]
                + offs_b[:, None] * feedback_strides[1]
                + offs_n[None, :] * feedback_strides[2],
                mask=mask_b[:, None] & mask_n[None, :],
                other=0.0,
            )
            grad = grad + fb  # ruff: ignore[non-augmented-assignment]

        delta = step_size * importance * grad
        new_activity = activity - delta

        if clamp:
            new_activity = tl.maximum(new_activity, clamp_min)
            new_activity = tl.minimum(new_activity, clamp_max)

        tl.store(
            out_ptr + offs_b[:, None] * N + offs_n[None, :],
            new_activity,
            mask=mask_b[:, None] & mask_n[None, :],
        )

    # ── Fused Tile Prediction ──────────────────────────────────────────────
    # Computes: prediction = sum(inputs) + bias  # ruff: ignore[commented-out-code]
    @triton.jit
    def _tile_prediction_kernel(
        input_ptrs,  # [num_inputs] array of pointers
        input_strides,  # [num_inputs, 2] = [stride_b, stride_n]
        num_inputs,
        bias_ptr,
        out_ptr,
        B,
        N,
        BLOCK_B: tl.constexpr,  # type: ignore[attr-defined]
        BLOCK_N: tl.constexpr,  # type: ignore[attr-defined]
    ):
        """Fused tile prediction: sum of weighted inputs + bias."""
        pid_b = tl.program_id(0)
        pid_n = tl.program_id(1)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)
        offs_n = pid_n * BLOCK_N + tl.arange(0, BLOCK_N)

        mask_b = offs_b < B
        mask_n = offs_n < N

        acc = tl.zeros((BLOCK_B, BLOCK_N), dtype=tl.float32)

        for i in range(num_inputs):
            inp = tl.load(
                input_ptrs[i] + offs_b[:, None] * input_strides[i, 1] + offs_n[None, :],
                mask=mask_b[:, None] & mask_n[None, :],
                other=0.0,
            )
            acc += inp

        if bias_ptr != 0:
            bias = tl.load(bias_ptr + offs_n, mask=mask_n, other=0.0)
            acc += bias[None, :]

        tl.store(
            out_ptr + offs_b[:, None] * N + offs_n[None, :],
            acc,
            mask=mask_b[:, None] & mask_n[None, :],
        )

    # ── Fused Contrastive Hebbian Update ───────────────────────────────────
    # Computes: delta = lr/beta * (src_free.T @ dst_free - src_nudged.T @ dst_nudged) / B  # ruff: ignore[commented-out-code]
    @triton.jit
    def _tile_contrastive_update_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        src_free_ptr,
        dst_free_ptr,
        src_nudged_ptr,
        dst_nudged_ptr,
        delta_ptr,
        lr,
        beta,
        B,
        D_in,
        D_out,
        BLOCK_IN: tl.constexpr,  # type: ignore[attr-defined]
        BLOCK_OUT: tl.constexpr,  # type: ignore[attr-defined]
    ):
        """Fused contrastive Hebbian weight update per tile."""
        offs_out, offs_in, mask_out, mask_in = grid.tile_2d(
            D_out, D_in, BLOCK_OUT, BLOCK_IN
        )

        acc_free = tl.zeros((BLOCK_OUT, BLOCK_IN), dtype=tl.float32)
        acc_nudged = tl.zeros((BLOCK_OUT, BLOCK_IN), dtype=tl.float32)

        for b in range(B):
            # Free phase
            pre_f = tl.load(
                src_free_ptr + b * D_in + offs_in[None, :],
                mask=mask_in[None, :],
                other=0.0,
            )
            post_f = tl.load(
                dst_free_ptr + b * D_out + offs_out[:, None],
                mask=mask_out[:, None],
                other=0.0,
            )
            acc_free += post_f * pre_f

            # Nudged phase
            pre_n = tl.load(
                src_nudged_ptr + b * D_in + offs_in[None, :],
                mask=mask_in[None, :],
                other=0.0,
            )
            post_n = tl.load(
                dst_nudged_ptr + b * D_out + offs_out[:, None],
                mask=mask_out[:, None],
                other=0.0,
            )
            acc_nudged += post_n * pre_n

        acc_free = acc_free / B  # ruff: ignore[non-augmented-assignment]
        acc_nudged = acc_nudged / B  # ruff: ignore[non-augmented-assignment]

        delta = (lr / beta) * (acc_free - acc_nudged)

        grid.store_2d(delta_ptr, delta, D_in, offs_out, offs_in, mask_out, mask_in)

    # ── Fused Hebbian Update ───────────────────────────────────────────────
    # Computes: delta = importance * (src.T @ dst) / B  # ruff: ignore[commented-out-code]
    @triton.jit
    def _tile_hebbian_update_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        src_ptr,
        dst_ptr,
        weight_ptr,
        delta_ptr,
        importance,
        B,
        D_in,
        D_out,
        BLOCK_IN: tl.constexpr,
        BLOCK_OUT: tl.constexpr,
    ):
        """Fused Hebbian weight update per tile."""
        offs_out, offs_in, mask_out, mask_in = grid.tile_2d(
            D_out, D_in, BLOCK_OUT, BLOCK_IN
        )

        acc = tl.zeros((BLOCK_OUT, BLOCK_IN), dtype=tl.float32)

        for b in range(B):
            pre = tl.load(
                src_ptr + b * D_in + offs_in[None, :],
                mask=mask_in[None, :],
                other=0.0,
            )
            post = tl.load(
                dst_ptr + b * D_out + offs_out[:, None],
                mask=mask_out[:, None],
                other=0.0,
            )
            acc += post * pre

        acc = acc / B  # ruff: ignore[non-augmented-assignment]
        delta = importance * acc

        # Oja's subtraction term if weight provided
        if weight_ptr != 0:
            post_sq = tl.zeros((BLOCK_OUT, 1), dtype=tl.float32)
            for b in range(B):
                post = tl.load(
                    dst_ptr + b * D_out + offs_out[:, None],
                    mask=mask_out[:, None],
                    other=0.0,
                )
                post_sq += post * post
            post_sq = post_sq / B  # ruff: ignore[non-augmented-assignment]
            weight = grid.load_2d(
                weight_ptr, D_in, offs_out, offs_in, mask_out, mask_in
            )
            delta = delta - post_sq * weight  # ruff: ignore[non-augmented-assignment]

        grid.store_2d(delta_ptr, delta, D_in, offs_out, offs_in, mask_out, mask_in)

    # ── Tile Routing Kernels (MoT) ─────────────────────────────────────────

    @triton.jit
    def _tile_topk_routing_kernel(
        logits_ptr,
        topk_indices_ptr,
        topk_values_ptr,
        B,
        N,
        K,
        BLOCK_B: tl.constexpr,  # type: ignore[attr-defined]
    ):
        """Top-K tile routing: select top K tiles per sample."""
        pid_b = tl.program_id(0)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)
        mask_b = offs_b < B

        for b_idx in range(BLOCK_B):
            b = pid_b * BLOCK_B + b_idx
            if not mask_b[b_idx]:
                continue

            # Load logits for this sample
            logits = tl.load(
                logits_ptr + b * N + tl.arange(0, N),
                mask=tl.arange(0, N) < N,
                other=-float("inf"),
            )

            # Simple top-k via selection (for small K, N)
            # In practice, use a more efficient algorithm
            for k in range(K):
                max_val = -float("inf")
                max_idx = 0
                for n in range(N):
                    if logits[n] > max_val:
                        max_val = logits[n]
                        max_idx = n
                topk_indices_ptr[b * K + k] = max_idx
                topk_values_ptr[b * K + k] = max_val
                logits[max_idx] = -float("inf")

    @triton.jit
    def _tile_random_routing_kernel(
        logits_ptr,
        topk_indices_ptr,
        topk_values_ptr,
        B,
        N,
        K,
        seed,
        BLOCK_B: tl.constexpr,  # type: ignore[attr-defined]
    ):
        """Random tile routing: sample K tiles per sample."""
        pid_b = tl.program_id(0)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)
        mask_b = offs_b < B

        for b_idx in range(BLOCK_B):
            b = pid_b * BLOCK_B + b_idx
            if not mask_b[b_idx]:
                continue

            # Use deterministic random based on seed + batch index
            rng_state = seed + b * 12345 + 67890
            for k in range(K):
                rng_state = rng_state * 1664525 + 1013904223
                idx = rng_state % N
                topk_indices_ptr[b * K + k] = idx
                # Value from logits
                val = tl.load(logits_ptr + b * N + idx)
                topk_values_ptr[b * K + k] = val

    @triton.jit
    def _tile_learned_routing_kernel(  # ruff: ignore[too-many-arguments, too-many-positional-arguments]
        logits_ptr,
        router_weights_ptr,
        router_bias_ptr,
        topk_indices_ptr,
        topk_values_ptr,
        B,
        N,
        K,
        router_dim,
        BLOCK_B: tl.constexpr,  # type: ignore[attr-defined]
    ):
        """Learned tile routing: small MLP router."""
        pid_b = tl.program_id(0)

        offs_b = pid_b * BLOCK_B + tl.arange(0, BLOCK_B)
        mask_b = offs_b < B

        for b_idx in range(BLOCK_B):
            b = pid_b * BLOCK_B + b_idx
            if not mask_b[b_idx]:
                continue

            # Load logits
            logits = tl.load(
                logits_ptr + b * N + tl.arange(0, N),
                mask=tl.arange(0, N) < N,
                other=0.0,
            )

            # Router: logits -> router_weights -> router_bias -> softmax
            # Simplified: use logits directly with learned temperature
            # Full MLP would require more shared memory
            temp = tl.load(router_weights_ptr) if router_weights_ptr != 0 else 1.0
            logits = logits * temp  # ruff: ignore[non-augmented-assignment]

            if router_bias_ptr != 0:
                bias = tl.load(
                    router_bias_ptr + tl.arange(0, N),
                    mask=tl.arange(0, N) < N,
                    other=0.0,
                )
                logits = logits + bias  # ruff: ignore[non-augmented-assignment]

            # Softmax
            max_logit = tl.max(logits, axis=0)
            exp_logits = tl.exp(logits - max_logit)
            sum_exp = tl.sum(exp_logits, axis=0)
            probs = exp_logits / sum_exp

            # Top-k from probs
            for k in range(K):
                max_val = -float("inf")
                max_idx = 0
                for n in range(N):
                    if probs[n] > max_val:
                        max_val = probs[n]
                        max_idx = n
                topk_indices_ptr[b * K + k] = max_idx
                topk_values_ptr[b * K + k] = max_val
                probs[max_idx] = -float("inf")

    TRITON_IMPORTED_TILE = True

except ImportError:
    TRITON_IMPORTED_TILE = False


# =========================================================================
# Standalone tensor launchers (for direct kernel access without backend)
# =========================================================================


def tile_activity_update(
    activity: Tensor,
    error: Tensor,
    feedback: list[Tensor] | None,
    step_size: float,
    importance: float,
    lambda_error: float,
    clamp_min: float,
    clamp_max: float,
    clamp: bool,
) -> Tensor:
    """Launch fused tile activity update kernel.

    Computes: activity = clamp(activity - step_size * importance * (error + lambda_error * activity + sum(feedback)))

    Args:
        activity: Tile activities [B, N]
        error: Error signals [B, N]
        feedback: List of feedback tensors [B, N] from other tiles
        step_size: Step size for update
        importance: Importance weighting
        lambda_error: Leak/decay coefficient
        clamp_min: Minimum clamp value
        clamp_max: Maximum clamp value
        clamp: Whether to apply clamping

    Returns:
        Updated activity [B, N]
    """
    if not TRITON_IMPORTED_TILE or activity.device.type != "cuda":
        # PyTorch fallback
        from computronium.core.tile.kernels import compute_activity_update

        return compute_activity_update(
            activity=activity,
            error=error,
            fwd_feedback=feedback or [],
            importance=importance,
            step_size=step_size,
            lambda_error=lambda_error,
            clamp_min=clamp_min,
            clamp_max=clamp_max,
            clamp=clamp,
        )

    B, N = activity.shape

    if feedback:
        num_fb = len(feedback)
        fb_stack = torch.stack(feedback, dim=0)  # [num_fb, B, N]
        fb_ptr = fb_stack.data_ptr()
        fb_strides = torch.tensor(
            [fb_stack.stride(0), fb_stack.stride(1), fb_stack.stride(2)],
            device="cpu",
            dtype=torch.int64,
        )
    else:
        num_fb = 0
        fb_ptr = 0
        fb_strides = torch.zeros(3, dtype=torch.int64)

    out = torch.empty_like(activity)
    BLOCK_B = 16
    BLOCK_N = 32
    grid = ((B + BLOCK_B - 1) // BLOCK_B, (N + BLOCK_N - 1) // BLOCK_N)

    _tile_activity_update_kernel[grid](
        activity.data_ptr(),
        error.data_ptr(),
        fb_ptr,
        fb_strides.data_ptr() if num_fb > 0 else 0,
        num_fb,
        out.data_ptr(),
        step_size,
        importance,
        lambda_error,
        clamp_min,
        clamp_max,
        clamp,
        B,
        N,
        BLOCK_B=BLOCK_B,  # type: ignore[arg-type]
        BLOCK_N=BLOCK_N,  # type: ignore[arg-type]
    )
    return out


def tile_prediction(
    inputs: list[Tensor],
    bias: Tensor | None,
) -> Tensor:
    """Launch fused tile prediction kernel.

    Computes: prediction = sum(inputs) + bias

    Args:
        inputs: List of input tensors [B, N]
        bias: Optional bias tensor [N]

    Returns:
        Prediction tensor [B, N]
    """
    if not inputs:
        if bias is not None:
            return bias.unsqueeze(0)
        return torch.empty(0, device="cpu")

    # inputs is non-empty here
    if not TRITON_IMPORTED_TILE or inputs[0].device.type != "cuda":
        # PyTorch fallback
        out = inputs[0]
        for inp in inputs[1:]:
            out += inp
        if bias is not None:
            out += bias
        return out

    B, N = inputs[0].shape
    num_inputs = len(inputs)

    input_ptrs = [inp.data_ptr() for inp in inputs]
    input_strides = torch.tensor(
        [[inp.stride(0), inp.stride(1)] for inp in inputs],
        device="cpu",
        dtype=torch.int64,
    )
    bias_ptr = bias.data_ptr() if bias is not None else 0

    out = torch.empty_like(inputs[0])
    BLOCK_B = 16
    BLOCK_N = 32
    grid = ((B + BLOCK_B - 1) // BLOCK_B, (N + BLOCK_N - 1) // BLOCK_N)

    _tile_prediction_kernel[grid](
        input_ptrs,
        input_strides.data_ptr(),
        num_inputs,
        bias_ptr,
        out.data_ptr(),
        B,
        N,
        BLOCK_B=BLOCK_B,  # type: ignore[arg-type]
        BLOCK_N=BLOCK_N,  # type: ignore[arg-type]
    )
    return out


def tile_contrastive_update(
    src_free: Tensor,
    dst_free: Tensor,
    src_nudged: Tensor,
    dst_nudged: Tensor,
    lr: float,
    beta: float,
) -> Tensor:
    """Launch fused contrastive Hebbian update kernel.

    Computes: delta = lr/beta * (src_free.T @ dst_free - src_nudged.T @ dst_nudged) / B

    Args:
        src_free: Free pre-synaptic activations [B, D_in]
        dst_free: Free post-synaptic activations [B, D_out]
        src_nudged: Nudged pre-synaptic activations [B, D_in]
        dst_nudged: Nudged post-synaptic activations [B, D_out]
        lr: Learning rate
        beta: Nudge strength

    Returns:
        Weight delta [D_out, D_in]
    """
    if not TRITON_IMPORTED_TILE or src_free.device.type != "cuda":
        # PyTorch fallback
        B = src_free.shape[0]
        free = (dst_free.T @ src_free) / B
        nudged = (dst_nudged.T @ src_nudged) / B
        return lr * (nudged - free) / beta

    B, D_in = src_free.shape
    D_out = dst_free.shape[1]

    delta = torch.empty(D_out, D_in, device=src_free.device, dtype=src_free.dtype)
    BLOCK_IN = 16
    BLOCK_OUT = 16
    grid = ((D_out + BLOCK_OUT - 1) // BLOCK_OUT, (D_in + BLOCK_IN - 1) // BLOCK_IN)

    _tile_contrastive_update_kernel[grid](
        src_free.data_ptr(),
        dst_free.data_ptr(),
        src_nudged.data_ptr(),
        dst_nudged.data_ptr(),
        delta.data_ptr(),
        B,
        D_in,
        D_out,
        lr,
        beta,
        BLOCK_IN=BLOCK_IN,  # type: ignore[arg-type]
        BLOCK_OUT=BLOCK_OUT,  # type: ignore[arg-type]
    )
    return delta


__all__ = [
    "TRITON_IMPORTED_TILE",
    "tile_activity_update",
    "tile_contrastive_update",
    "tile_prediction",
]
