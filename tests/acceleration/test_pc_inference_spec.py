"""The PC inference kernels' specification, written before the kernels (TODO36 §4.5).

`_pc_prediction_kernel` compiles as of §4.5 and had no torch reference and no
parity test — compiling is not being correct. This file writes the expression
down first and then holds the kernel to it, activation ``none`` (identity)
included: the bound PC settle launches predictions with ``act_type=4`` for
its linear maps. The references are anchored to plain torch, and the
activation table is spelled out rather than imported from the kernel, so a
change to the kernel cannot change the specification. (The error-update
kernel's classic inference equation has no bound-step counterpart — the
bound settle is a layered synchronous relaxation — and was deleted in
TODO137 P12.)
"""

from dataclasses import replace

import pytest
import torch
import triton

B, D_IN, D_OUT = 16, 32, 32

#: ``activation_type`` as the kernels encode it.
ACTIVATIONS = ("relu", "silu", "tanh", "gelu", "none")


def activation(value: torch.Tensor, kind: str) -> torch.Tensor:
    """The four activations the PC kernels dispatch on."""
    match kind:
        case "relu":
            return torch.relu(value)
        case "silu":
            return value * torch.sigmoid(value)
        case "tanh":
            return torch.tanh(value)
        case "gelu":
            return value * 0.5 * (1.0 + torch.erf(value * 0.7071067811865475))
        case "none":
            return value
    raise ValueError(f"unknown activation {kind!r}")


def pc_prediction(
    mu: torch.Tensor, weight: torch.Tensor, bias: torch.Tensor, kind: str
) -> torch.Tensor:
    """``pred = act(mu @ W.T + b)`` — the layer's prediction from its state."""
    return activation(mu @ weight.T + bias, kind)


@pytest.fixture
def layer() -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    generator = torch.Generator().manual_seed(11)
    return (
        torch.randn(B, D_IN, generator=generator),
        torch.randn(D_OUT, D_IN, generator=generator),
        torch.randn(D_OUT, generator=generator),
    )


def test_the_references_are_the_standard_equations(layer) -> None:
    """The specification, anchored: a prediction is a forward pass."""
    mu, weight, bias = layer
    pre = mu @ weight.T + bias
    for kind in ACTIVATIONS:
        assert torch.allclose(
            pc_prediction(mu, weight, bias, kind), activation(pre, kind)
        )


def _kernel(kernel_name: str):
    """The triton kernel under test, or a skip when triton is unavailable."""
    from computronium.acceleration import pc_kernels

    kernel = getattr(pc_kernels, kernel_name, False)
    if kernel is False:
        pytest.skip("triton is unavailable, so the PC kernels were never defined")
    return kernel


def _grid(rows: int, cols: int, block: int = 16) -> tuple[int, int]:
    return (triton.cdiv(rows, block), triton.cdiv(cols, block))


def _tolerance(spec_parity, kind: str):
    """The spec's tolerance, with one recorded per-family decision.

    ``max_rel_diff`` is not a meaningful gate for an activation whose output
    crosses zero: GELU's negative tail lands within 2.1e-6 of zero, and any
    relative measure of that element is noise (measured 0.48). ``max_abs_diff``
    (1e-4) and ``min_cosine`` (0.999) still apply and are the criteria that
    matter. Recorded here rather than loosened globally, per §4.4.
    """
    if kind != "gelu":
        return spec_parity
    return replace(spec_parity, max_rel_diff=float("inf"))


@pytest.mark.skipif(
    not torch.cuda.is_available(), reason="a triton kernel needs a device tensor"
)
@pytest.mark.parametrize("kind", ACTIVATIONS)
def test_pc_prediction_kernel_equals_its_specification(layer, kind: str) -> None:
    mu, weight, bias = layer
    mu, weight, bias = mu.cuda(), weight.cuda(), bias.cuda()
    pred = torch.zeros(B, D_OUT, device="cuda")
    _kernel("_pc_prediction_kernel")[_grid(B, D_OUT)](
        mu,
        weight,
        bias,
        pred,
        B,
        D_IN,
        D_OUT,
        ACTIVATIONS.index(kind),
        BLOCK_B=16,
        BLOCK_D=16,
    )
    from computronium.acceleration.parity import assert_parity
    from computronium.acceleration.registry import get

    assert_parity(
        pred,
        pc_prediction(mu, weight, bias, kind),
        _tolerance(get("algorithm.pc").parity, kind),
    )
