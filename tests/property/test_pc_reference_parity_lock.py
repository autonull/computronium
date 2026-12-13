"""Lock: the bound PC kernel reproduces the reference settle + goodness step.

TODO38 step parity (PC/digits cell): the composed system's
``PredictiveSettlingDynamics`` settles layerwise (feedforward init,
top-down prediction / bottom-up correction, output beta-nudged after the
loop) and its ``LocalGoodnessCredit`` (ff objective) differentiates the
layer-local goodness contrast over the settled acts, weights only. A
bound ``PCKernelBackend`` adopts those semantics at ``bind_system`` and
must land on the same parameters step for step, momentum included.
Expected values are manual settle + objective arithmetic, not kernel calls.
"""

from __future__ import annotations

from types import SimpleNamespace

import torch
import torch.nn.functional

from computronium.acceleration.kernel_backend import HardwareTarget, KernelConfig
from computronium.acceleration.pc_kernels import PCKernelBackend

MOMENTUM = 0.9
LR = 0.1
BETA = 0.5
SETTLE_STEPS = 3
SETTLE_SR = 0.1


def _cell():
    torch.manual_seed(13)
    params = {
        "0.weight": torch.nn.Parameter(torch.randn(2, 3) * 0.5),
        "0.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
        "2.weight": torch.nn.Parameter(torch.randn(2, 2) * 0.5),
        "2.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
    }
    geometry = SimpleNamespace(
        params=params,
        _layers=[
            torch.nn.Linear(3, 2, bias=False),
            torch.nn.ReLU(),
            torch.nn.Linear(2, 2, bias=False),
        ],
    )
    system = SimpleNamespace(
        geometry=geometry,
        credit=SimpleNamespace(
            config=SimpleNamespace(local_objective="ff", readout_error=False)
        ),
        dynamics=SimpleNamespace(
            config=SimpleNamespace(
                dynamics_type="predictive_settling",
                max_steps=SETTLE_STEPS,
                step_size=SETTLE_SR,
                beta=BETA,
            )
        ),
    )
    x = torch.randn(4, 3)
    y = torch.tensor([0, 1, 1, 0])
    return params, system, x, y


def _settle(weights, biases, x, target):
    acts = [x]
    h = x
    for i, (w, b) in enumerate(zip(weights, biases, strict=True)):
        h = torch.nn.functional.linear(h, w, b)
        if i < len(weights) - 1:
            h = torch.nn.functional.relu(h)
        acts.append(h)
    for _ in range(SETTLE_STEPS):
        new_acts = [acts[0]]
        for i, w in enumerate(weights):
            h_upper = acts[i + 1]
            error = acts[i] - h_upper @ w
            new_acts.append(h_upper + SETTLE_SR * (error @ w.T))
        acts = new_acts
    if target is not None:
        one_hot = torch.nn.functional.one_hot(target, num_classes=2).float()
        acts = [*acts[:-1], acts[-1] + BETA * (one_hot - acts[-1])]
    return acts


def _expected_step(params, buffers, x, y):
    weights = [
        params["0.weight"].detach().clone().requires_grad_(True),
        params["2.weight"].detach().clone().requires_grad_(True),
    ]
    biases = [params["0.bias"].detach(), params["2.bias"].detach()]
    free_acts = _settle(weights, biases, x, None)
    nudged_acts = _settle(weights, biases, x, y)
    total = torch.zeros(())
    for free_act, nudged_act in zip(free_acts[1:], nudged_acts[1:], strict=True):
        total = total + free_act.pow(2).mean() - nudged_act.pow(2).mean()
    grads = torch.autograd.grad(total, weights)
    updated = dict(params)
    new_buffers = {}
    for name, grad in zip(("0.weight", "2.weight"), grads, strict=True):
        buf = MOMENTUM * buffers.get(name, torch.zeros_like(grad)) + grad
        new_buffers[name] = buf
        updated[name] = params[name].detach() - LR * buf
    return updated, new_buffers


def test_bound_pc_kernel_reproduces_reference_settle_step() -> None:
    params, system, x, y = _cell()
    backend = PCKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=PCKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM, "learning_rate": LR, "grad_clip": 0.0},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    assert backend._reference_aligned
    assert backend._activation == "relu"

    settled = _settle(
        [params["0.weight"].detach(), params["2.weight"].detach()],
        [params["0.bias"].detach(), params["2.bias"].detach()],
        x,
        None,
    )
    logits, _acts = backend.forward(x)
    torch.testing.assert_close(logits, settled[-1])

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


def test_pc_prediction_wrapper_grad_matches_torch() -> None:
    """TODO137 P12: the wired prediction wrapper is differentiable.

    On CUDA the kernel path must produce the same input/weight/bias
    gradients as the torch expression (the bound settle differentiates
    through every prediction); on CPU it falls back to that expression.
    """
    import pytest

    from computronium.acceleration.pc_kernels import (
        _apply_activation,
        pc_prediction_triton,
    )

    devices = ["cpu"] + (["cuda"] if torch.cuda.is_available() else [])
    for device in devices:
        torch.manual_seed(5)
        mu0 = torch.randn(4, 3, device=device)
        w0 = torch.randn(2, 3, device=device) * 0.5
        b0 = torch.randn(2, device=device) * 0.1
        grad_out = torch.randn(4, 2, device=device)

        def grads(fn):
            mu = mu0.clone().requires_grad_(True)
            weight = w0.clone().requires_grad_(True)
            bias = b0.clone().requires_grad_(True)
            out = fn(mu, weight, bias)
            return torch.autograd.grad(out, [mu, weight, bias], grad_out)

        expected = grads(
            lambda mu, w, b: _apply_activation(
                torch.nn.functional.linear(mu, w, b), "relu"
            )
        )
        actual = grads(lambda mu, w, b: pc_prediction_triton(mu, w, b, "relu"))
        for got, want in zip(actual, expected, strict=True):
            torch.testing.assert_close(got, want, atol=1e-5, rtol=1e-4)
        # Identity activation (the settle's linear maps), no bias.
        out = pc_prediction_triton(mu0, w0, None, "none")
        torch.testing.assert_close(
            out, torch.nn.functional.linear(mu0, w0, None), atol=1e-5, rtol=1e-4
        )
    if not torch.cuda.is_available():
        pytest.skip("cuda leg not run")
