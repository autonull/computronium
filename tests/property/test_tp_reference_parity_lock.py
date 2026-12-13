"""Lock: the bound TP kernel reproduces the reference settle + credit step.

TODO137 Phase 4 step parity (TP/digits cell): the composed system's
``PredictiveSettlingDynamics`` settles layerwise (feedforward init,
top-down prediction / bottom-up correction, output beta-nudged after the
loop) and its ``TargetInversionCredit`` (transpose box) propagates one-hot
targets through the weight transpose and scales the pseudo-gradients by
``feedback_scale`` — weights only, the credit declares no bias gradients.
A bound ``TPKernelBackend`` adopts those semantics at ``bind_system`` and
must land on the same parameters step for step, momentum included.
Expected values are manual settle + transpose-walk arithmetic, not kernel
calls.
"""

from __future__ import annotations

from types import SimpleNamespace

import torch
import torch.nn.functional

from computronium.acceleration.kernel_backend import HardwareTarget, KernelConfig
from computronium.acceleration.tp_kernels import TPKernelBackend

MOMENTUM = 0.9
LR = 0.1
BETA = 0.5
SETTLE_STEPS = 3
SETTLE_SR = 0.1
FEEDBACK_SCALE = 0.5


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
            config=SimpleNamespace(
                credit_type="target_inversion",
                feedback_scale=FEEDBACK_SCALE,
                learned_feedback=False,
                fixed_random_inverse=False,
                reconstruction_correction=False,
            )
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
    weights = [params["0.weight"].detach(), params["2.weight"].detach()]
    biases = [params["0.bias"].detach(), params["2.bias"].detach()]
    nudged_acts = _settle(weights, biases, x, y)
    targets: list[torch.Tensor | None] = [None] * len(nudged_acts)
    targets[-1] = torch.nn.functional.one_hot(y, num_classes=2).float()
    for layer in range(len(weights) - 1, -1, -1):
        nxt = targets[layer + 1]
        assert nxt is not None
        targets[layer] = nxt @ weights[layer]
    updated = dict(params)
    new_buffers = {}
    for i, name in enumerate(("0.weight", "2.weight")):
        tgt = targets[i + 1]
        assert tgt is not None
        grad = ((nudged_acts[i + 1] - tgt).T @ nudged_acts[i]) / x.shape[0]
        grad *= FEEDBACK_SCALE
        buf = MOMENTUM * buffers.get(name, torch.zeros_like(grad)) + grad
        new_buffers[name] = buf
        updated[name] = params[name].detach() - LR * buf
    return updated, new_buffers


def test_bound_tp_kernel_reproduces_reference_settle_step() -> None:
    params, system, x, y = _cell()
    backend = TPKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=TPKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM, "learning_rate": LR, "grad_clip": 0.0},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    assert backend._reference_aligned
    assert type(backend._activation).__name__ == "ReLU"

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


def test_bound_tp_step_calls_triton_wrappers(monkeypatch) -> None:
    """TODO137 P12: the bound TP step routes target propagation and
    pseudo-gradients through the standalone triton wrappers."""
    import computronium.acceleration.tp_kernels as tp_module

    _params, system, x, y = _cell()
    calls = {"transpose": 0, "outer": 0}
    real_transpose, real_outer = (
        tp_module.tp_transpose_feedback_triton,
        tp_module.tp_batched_outer_triton,
    )

    def counting_transpose(target, weight):
        calls["transpose"] += 1
        return real_transpose(target, weight)

    def counting_outer(pre, post):
        calls["outer"] += 1
        return real_outer(pre, post)

    monkeypatch.setattr(tp_module, "tp_transpose_feedback_triton", counting_transpose)
    monkeypatch.setattr(tp_module, "tp_batched_outer_triton", counting_outer)
    backend = TPKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=TPKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"learning_rate": LR, "momentum": MOMENTUM},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    backend.train_step(x, y)
    assert calls == {"transpose": 2, "outer": 2}


def test_tp_triton_wrappers_match_torch() -> None:
    """Dispatch parity for both TP wrappers, non-square shapes included.

    The transpose wrapper's fallback once computed ``target @ weight.T``
    (shape-invalid off-square); the CUDA kernel computes ``target @ W``.
    """
    import pytest

    from computronium.acceleration.tp_kernels import (
        tp_batched_outer_triton,
        tp_transpose_feedback_triton,
    )

    devices = ["cpu"] + (["cuda"] if torch.cuda.is_available() else [])
    for device in devices:
        torch.manual_seed(3)
        target = torch.randn(5, 7, device=device)
        weight = torch.randn(7, 3, device=device)
        torch.testing.assert_close(
            tp_transpose_feedback_triton(target, weight), target @ weight
        )
        pre = torch.randn(5, 4, device=device)
        post = torch.randn(5, 7, device=device)
        if device == "cuda":
            torch.testing.assert_close(
                tp_batched_outer_triton(pre, post),
                (post.T @ pre) / pre.shape[0],
                atol=1e-5,
                rtol=1e-4,
            )
        else:
            torch.testing.assert_close(
                tp_batched_outer_triton(pre, post), (post.T @ pre) / pre.shape[0]
            )
    if not torch.cuda.is_available():
        pytest.skip("cuda leg not run")
