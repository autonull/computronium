"""The plain Hebbian-update specification (TODO36 §4.5, TODO137 P12).

``_hebbian_update_kernel`` computes ``dW = lr * batchmean(post ⊗ pre)`` —
the correlation the bound temporal-trace credit combines with gains
``a_plus``/``a_minus``. The Oja and three-factor variants that once shared
this kernel had no bound-step counterpart (the bound credit rejects
homeostatic scaling and has no modulator) and were deleted with their
kernels; only the plain outer product is wired.

Shapes are deliberately not multiples of ``BLOCK`` (48 and 32 against 16):
a transposed grid leaves a region unwritten, silently, at clean multiples.
"""

from __future__ import annotations

import pytest
import torch

B, D_IN, D_OUT, BLOCK = 8, 48, 32, 16
LR = 0.01


def hebbian_delta_ref(pre: torch.Tensor, post: torch.Tensor, lr: float) -> torch.Tensor:
    """The expression ``_hebbian_update_kernel`` is meant to equal."""
    return lr * (post.T @ pre) / post.shape[0]


def _loop_reference(post: torch.Tensor, pre: torch.Tensor, lr: float) -> torch.Tensor:
    """The hebbian expression written out sample by sample, as its anchor."""
    delta = torch.zeros(D_OUT, D_IN, dtype=torch.float64)
    for b in range(pre.shape[0]):
        delta += torch.outer(post[b].double(), pre[b].double())
    delta /= pre.shape[0]
    return (lr * delta).float()


@pytest.fixture
def hebbian_inputs() -> tuple[torch.Tensor, torch.Tensor]:
    """``(pre, post)``."""
    generator = torch.Generator().manual_seed(11)
    pre = torch.randn(B, D_IN, generator=generator)
    post = torch.randn(B, D_OUT, generator=generator)
    return pre, post


def test_the_reference_matches_an_explicit_loop(hebbian_inputs) -> None:
    """The specification is anchored to a loop, not to a kernel."""
    pre, post = hebbian_inputs
    assert torch.allclose(
        hebbian_delta_ref(pre, post, LR),
        _loop_reference(post, pre, LR),
        atol=1e-6,
    )


def _grid():
    from computronium.acceleration.grid import grid_2d

    return grid_2d(D_OUT, D_IN, BLOCK, BLOCK)


def _run_hebbian(pre, post, lr) -> torch.Tensor:
    from computronium.acceleration.hebbian_kernels import _hebbian_update_kernel

    delta = torch.empty(D_OUT, D_IN, device=pre.device, dtype=torch.float32)
    _hebbian_update_kernel[_grid()](
        pre,
        post,
        delta,
        B,
        D_IN,
        D_OUT,
        lr,
        BLOCK_IN=BLOCK,
        BLOCK_OUT=BLOCK,
    )
    return delta


@pytest.mark.skipif(
    not torch.cuda.is_available(), reason="a triton kernel needs a device tensor"
)
def test_the_hebbian_kernel_equals_its_specification(hebbian_inputs) -> None:
    """§4.5's done-when, for the plain rung."""
    from computronium.acceleration.parity import assert_parity
    from computronium.acceleration.registry import get

    pre, post = (t.cuda() for t in hebbian_inputs)
    assert_parity(
        _run_hebbian(pre, post, LR),
        hebbian_delta_ref(pre, post, LR),
        get("algorithm.hebbian").parity,
    )


def test_hebbian_wrapper_matches_torch_on_cpu_and_cuda(hebbian_inputs) -> None:
    """The wired wrapper dispatches CPU (torch) and CUDA (kernel) identically."""
    from computronium.acceleration.hebbian_kernels import hebbian_update_triton

    pre, post = hebbian_inputs
    torch.testing.assert_close(
        hebbian_update_triton(pre, post, LR), hebbian_delta_ref(pre, post, LR)
    )
    if not torch.cuda.is_available():
        pytest.skip("cuda leg not run")
    pre_c, post_c = pre.cuda(), post.cuda()
    torch.testing.assert_close(
        hebbian_update_triton(pre_c, post_c, LR),
        hebbian_delta_ref(pre_c, post_c, LR),
        atol=1e-5,
        rtol=1e-4,
    )
