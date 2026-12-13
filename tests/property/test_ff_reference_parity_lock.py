"""Lock: the bound FF kernel reproduces the reference goodness objective.

TODO38 step parity (FF/digits cell): the composed system's
``LocalGoodnessCredit`` (ff objective) under instantaneous dynamics steps
on ``sum(mean(free^2) - mean(nudged^2))`` where the nudged state
beta-nudges only the output, weight pseudo-gradients only. A bound
``FFKernelBackend`` adopts those semantics at ``bind_system`` and must
land on the same parameters step for step, momentum buffer included.
Expected values are manual objective arithmetic, not kernel calls.
"""

from __future__ import annotations

from types import SimpleNamespace

import torch
import torch.nn.functional

from computronium.acceleration.ff_kernels import FFKernelBackend
from computronium.acceleration.kernel_backend import HardwareTarget, KernelConfig

MOMENTUM = 0.9
LR = 0.1
BETA = 0.5


def _cell():
    torch.manual_seed(11)
    params = {
        "0.weight": torch.nn.Parameter(torch.randn(2, 3) * 0.5),
        "0.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
        "2.weight": torch.nn.Parameter(torch.randn(2, 2) * 0.5),
        "2.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
    }
    geometry = SimpleNamespace(params=params)
    system = SimpleNamespace(
        geometry=geometry,
        credit=SimpleNamespace(
            config=SimpleNamespace(local_objective="ff", readout_error=False)
        ),
        dynamics=SimpleNamespace(
            config=SimpleNamespace(beta=BETA, gain_control="none")
        ),
    )
    x = torch.randn(4, 3)
    y = torch.tensor([0, 1, 1, 0])
    return params, system, x, y


def _expected_step(params, buffers, x, y):
    """Manual goodness objective: returns (new params, new buffers)."""
    w0 = params["0.weight"].detach().clone().requires_grad_(True)
    w1 = params["2.weight"].detach().clone().requires_grad_(True)
    hidden = torch.nn.functional.relu(
        torch.nn.functional.linear(x, w0, params["0.bias"].detach())
    )
    logits = torch.nn.functional.linear(hidden, w1, params["2.bias"].detach())
    nudged = logits + BETA * (
        torch.nn.functional.one_hot(y, num_classes=2).float() - logits
    )
    total = (
        hidden.pow(2).mean()
        - hidden.pow(2).mean()
        + logits.pow(2).mean()
        - nudged.pow(2).mean()
    )
    grads = torch.autograd.grad(total, [w0, w1])
    updated = dict(params)
    new_buffers = {}
    for name, grad in zip(("0.weight", "2.weight"), grads, strict=True):
        buf = MOMENTUM * buffers.get(name, torch.zeros_like(grad)) + grad
        new_buffers[name] = buf
        updated[name] = params[name].detach() - LR * buf
    return updated, new_buffers


def test_bound_ff_kernel_reproduces_reference_goodness_objective() -> None:
    params, system, x, y = _cell()
    backend = FFKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=FFKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM, "learning_rate": LR, "grad_clip": 0.0},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    assert backend._reference_aligned

    biases0 = {n: p.detach().clone() for n, p in params.items() if "bias" in n}
    buffers = {}
    expected = params
    for _ in range(2):
        expected, buffers = _expected_step(expected, buffers, x, y)
        backend.train_step(x, y)
        for name in ("0.weight", "2.weight"):
            torch.testing.assert_close(params[name].detach(), expected[name])
    for name, before in biases0.items():
        torch.testing.assert_close(params[name].detach(), before)


def test_ff_goodness_wrapper_grad_matches_torch() -> None:
    """TODO137 P12: ff_goodness_triton is differentiable with exact grads."""
    import pytest

    from computronium.acceleration.ff_kernels import ff_goodness_triton

    devices = ["cpu"] + (["cuda"] if torch.cuda.is_available() else [])
    for device in devices:
        torch.manual_seed(5)
        pos0 = torch.randn(4, 6, device=device)
        neg0 = torch.randn(4, 6, device=device)
        upstream = torch.randn(4, device=device)

        def grads(fn):
            pos = pos0.clone().requires_grad_(True)
            neg = neg0.clone().requires_grad_(True)
            return torch.autograd.grad(fn(pos, neg), [pos, neg], upstream)

        expected = grads(lambda pos, neg: pos.pow(2).sum(1) - neg.pow(2).sum(1))
        actual = grads(ff_goodness_triton)
        for got, want in zip(actual, expected, strict=True):
            torch.testing.assert_close(got, want, atol=1e-5, rtol=1e-4)
    if not torch.cuda.is_available():
        pytest.skip("cuda leg not run")
