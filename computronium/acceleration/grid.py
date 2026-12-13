"""One grid convention for every tiled triton kernel (TODO36 §9.3.1).

**Why this module exists.** Binding ``tl.program_id(0)`` to a kernel's *input*
axis while the store walks its *output* axis is the single most common defect in
this tree: six of the eleven defects §4.5 found, across FF, PC, Hebbian and
PEPITA. Nothing about it is loud — no error, no partial result, correct shapes
and dtypes — and when the offending dimension is a multiple of its block it is
invisible even to a parity test. The convention was therefore written into six
docstrings, which is documentation, not prevention.

Here it is *code*. A 2-D kernel takes its tile from `tile_2d` and writes through
`store_2d`, so ``program_id`` is read in exactly one place and the store address
is computed in exactly one place. A kernel that wants the transposed grid cannot
express it; it would have to pass its arguments in the wrong roles, and the
launch site in the same commit has to agree with it.

**The convention.** For an output of shape ``[n_rows, n_cols]``,
``program_id(0)`` walks the rows and ``program_id(1)`` the columns — row-major
over the output's own layout. Launch sites use `grid_2d`, which returns exactly
that tuple, so a kernel and its launcher cannot disagree about which axis is
which.

Non-tiled kernels (per-sample reductions, single-axis sweeps) do not use this
module: there is no second axis to confuse.
"""

from __future__ import annotations

import torch
import triton
import triton.language as tl
from torch import Tensor

__all__ = [
    "batched_outer_kernel",
    "cdiv",
    "grid_2d",
    "launch_batched_outer",
    "store_2d",
    "tile_2d",
]


def cdiv(n: int, block: int) -> int:
    """Ceiling division, the block-count half of every launch."""
    return -(-n // block)


def grid_2d(
    n_rows: int, n_cols: int, block_rows: int, block_cols: int
) -> tuple[int, int]:
    """Launch grid for a ``[n_rows, n_cols]`` output, row-major.

    Pass the same four extents to `tile_2d` inside the kernel; that pairing is
    the whole contract.
    """
    return (cdiv(n_rows, block_rows), cdiv(n_cols, block_cols))


@triton.jit
def tile_2d(
    n_rows: int,
    n_cols: int,
    BLOCK_ROWS: tl.constexpr,  # ruff: ignore[invalid-argument-name]
    BLOCK_COLS: tl.constexpr,  # ruff: ignore[invalid-argument-name]
):
    """The row-major ``[n_rows, n_cols]`` tile for this program.

    Returns ``(offs_row, offs_col, mask_row, mask_col)``. The only place in the
    tree that reads ``tl.program_id`` for a 2-D output.
    """
    pid_row = tl.program_id(0)
    pid_col = tl.program_id(1)
    offs_row = pid_row * BLOCK_ROWS + tl.arange(0, BLOCK_ROWS)
    offs_col = pid_col * BLOCK_COLS + tl.arange(0, BLOCK_COLS)
    return offs_row, offs_col, offs_row < n_rows, offs_col < n_cols


@triton.jit
def store_2d(
    out_ptr,
    value,
    n_cols,
    offs_row,
    offs_col,
    mask_row,
    mask_col,
):
    """Store a row-major ``[n_rows, n_cols]`` tile.

    The address expression lives here so that a load and a store of the same
    tile cannot disagree about its orientation, which is the defect class this
    module exists to delete.
    """
    tl.store(
        out_ptr + offs_row[:, None] * n_cols + offs_col[None, :],
        value,
        mask=mask_row[:, None] & mask_col[None, :],
    )


@triton.jit
def batched_outer_kernel(
    pre_ptr,
    post_ptr,
    grad_ptr,
    B,
    D_in,
    D_out,
    BLOCK_IN: tl.constexpr,
    BLOCK_OUT: tl.constexpr,
):
    """Fused batched outer product for weight gradients.

    grad = sum_b outer(post_b, pre_b) / B, written row-major over the
    output ``[D_out, D_in]`` through the shared tile/store convention.
    """
    offs_out, offs_in, mask_out, mask_in = tile_2d(D_out, D_in, BLOCK_OUT, BLOCK_IN)

    acc = tl.zeros((BLOCK_OUT, BLOCK_IN), dtype=tl.float32)

    for b in range(B):
        pre = tl.load(
            pre_ptr + b * D_in + offs_in[None, :],
            mask=mask_in[None, :],
            other=0.0,
        )
        post = tl.load(
            post_ptr + b * D_out + offs_out[:, None],
            mask=mask_out[:, None],
            other=0.0,
        )
        acc += post * pre

    acc /= B
    store_2d(grad_ptr, acc, D_in, offs_out, offs_in, mask_out, mask_in)


def launch_batched_outer(pre: Tensor, post: Tensor) -> Tensor:
    """Launch `batched_outer_kernel` over a batch outer product.

    The caller has already established that Triton is importable and the
    inputs are CUDA tensors (the eager fallback lives there); this helper
    owns only the launch geometry shared by the FA and TP rungs.
    """
    pre = pre.contiguous()
    post = post.contiguous()
    B, D_in = pre.shape
    D_out = post.shape[1]
    if post.shape[0] != B:
        raise ValueError(f"post-activation must have B={B} rows, got {post.shape[0]}")

    out = torch.empty(D_out, D_in, device=pre.device, dtype=pre.dtype)
    batched_outer_kernel[grid_2d(D_out, D_in, 64, 64)](
        pre,
        post,
        out,
        B,
        D_in,
        D_out,
        BLOCK_IN=64,  # type: ignore[arg-type]
        BLOCK_OUT=64,  # type: ignore[arg-type]
    )
    return out
