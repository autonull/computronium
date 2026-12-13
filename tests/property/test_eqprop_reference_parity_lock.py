"""Lock: the bound EqProp kernel reproduces the reference contrastive step.

TODO137 Phase 7 step parity (eqprop/digits cell): the composed system's
``EnergyMinimizationDynamics`` relaxes bottom-up + top-down with a
per-step output nudge (chunked-compiled or eager convergence driver),
and its ``ThermodynamicContrast`` credit differentiates the contrast
``(free - nudged) / beta / batch`` per weight — weights only, the credit
declares no bias gradients. A bound ``EqPropKernelBackend`` adopts
those semantics at ``bind_system`` (its legacy inner kernel is Adam
over a private tanh stack) and must land on the same parameters step
for step, momentum included.
Expected values are manual settle + contrast arithmetic, not kernel
calls.
"""

from __future__ import annotations

from types import SimpleNamespace

import torch
import torch.nn.functional

from computronium.acceleration.eqprop_kernel_backend import EqPropKernelBackend
from computronium.acceleration.kernel_backend import HardwareTarget, KernelConfig

MOMENTUM = 0.9
LR = 0.1
CREDIT_BETA = 0.5
NUDGE_BETA = 0.3
SETTLE_SR = 0.1
SETTLE_STEPS = 10
CHUNK = 5
START = 5
THRESHOLD = 1e9  # always converged at the first check the driver makes
GRAD_CLIP = 0.05


def _cell(*, compiled: bool):
    torch.manual_seed(13)
    params = {
        "0.weight": torch.nn.Parameter(torch.randn(2, 3) * 0.5),
        "0.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
        "2.weight": torch.nn.Parameter(torch.randn(2, 2) * 0.5),
        "2.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
    }
    geometry = SimpleNamespace(
        params=params,
        config=SimpleNamespace(topology_type="feedforward", recurrent_weight=None),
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
                credit_type="thermodynamic_contrast",
                beta=CREDIT_BETA,
                credit_norm="none",
            )
        ),
        dynamics=SimpleNamespace(
            config=SimpleNamespace(
                dynamics_type="energy_minimization",
                max_steps=SETTLE_STEPS,
                step_size=SETTLE_SR,
                beta=NUDGE_BETA,
                momentum=0.0,
                convergence_threshold=THRESHOLD,
                convergence_start=START,
                compiled=compiled,
                compiled_chunk_size=CHUNK,
                max_energy=0.0,
            )
        ),
    )
    x = torch.randn(4, 3)
    y = torch.tensor([0, 1, 1, 0])
    return params, system, x, y


def _relax(weights, biases, acts, target):
    new_acts = [acts[0]]
    for i in range(len(acts) - 2):
        out = torch.nn.functional.linear(acts[i], weights[i], biases[i])
        total = out + acts[i + 2] @ weights[i + 1]
        target_h = torch.nn.functional.relu(total)
        new_acts.append(acts[i + 1] + SETTLE_SR * (target_h - acts[i + 1]))
    out = torch.nn.functional.linear(new_acts[-1], weights[-1], biases[-1])
    if target is not None:
        one_hot = torch.nn.functional.one_hot(target, num_classes=2).float()
        out += NUDGE_BETA * (one_hot - out)
    new_acts.append(out)
    return new_acts


def _settle(weights, biases, x, target, *, compiled: bool):
    acts = [x]
    h = x
    for i, (w, b) in enumerate(zip(weights, biases, strict=True)):
        h = torch.nn.functional.linear(h, w, b)
        if i < len(weights) - 1:
            h = torch.nn.functional.relu(h)
        acts.append(h)
    if compiled:
        executed = 0
        while executed < SETTLE_STEPS:
            chunk = min(CHUNK, SETTLE_STEPS - executed)
            for _ in range(chunk):
                previous_output = acts[-1]
                acts = _relax(weights, biases, acts, target)
            executed += chunk
            if executed >= START and (
                torch.dist(acts[-1], previous_output, p=float("inf")).item() < THRESHOLD
            ):
                break
        return acts
    for step in range(SETTLE_STEPS):
        previous_output = acts[-1]
        acts = _relax(weights, biases, acts, target)
        if step >= START and (
            torch.dist(acts[-1], previous_output, p=float("inf")).item() < THRESHOLD
        ):
            break
    return acts


def _expected_step(params, buffers, x, y, *, compiled: bool):
    weights = [
        params["0.weight"].detach().clone(),
        params["2.weight"].detach().clone(),
    ]
    biases = [
        params["0.bias"].detach().clone(),
        params["2.bias"].detach().clone(),
    ]
    free_acts = _settle(weights, biases, x, None, compiled=compiled)
    nudged_acts = _settle(weights, biases, x, y, compiled=compiled)
    batch = x.shape[0]
    grads = [
        (
            (free_acts[i].T @ free_acts[i + 1] - nudged_acts[i].T @ nudged_acts[i + 1])
            / CREDIT_BETA
            / batch
        ).T
        for i in range(2)
    ]
    total = torch.linalg.vector_norm(torch.stack([g.norm() for g in grads]))
    if total > GRAD_CLIP:
        scale = GRAD_CLIP / (total + 1e-8)
        grads = [g * scale for g in grads]
    updated = dict(params)
    new_buffers = {}
    for idx, name in enumerate(("0.weight", "2.weight")):
        buf = MOMENTUM * buffers.get(name, torch.zeros_like(grads[idx])) + grads[idx]
        new_buffers[name] = buf
        updated[name] = params[name].detach() - LR * buf
    return updated, new_buffers


def _run_lock(*, compiled: bool) -> None:
    assert EqPropKernelBackend.supports_momentum is True
    params, system, x, y = _cell(compiled=compiled)
    backend = EqPropKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=EqPropKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM, "learning_rate": LR, "grad_clip": GRAD_CLIP},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    assert backend._reference_aligned
    biases0 = {n: p.detach().clone() for n, p in params.items() if "bias" in n}
    buffers = {}
    expected = params
    for _ in range(2):
        expected, buffers = _expected_step(expected, buffers, x, y, compiled=compiled)
        backend.train_step(x, y)
        for name in ("0.weight", "2.weight"):
            torch.testing.assert_close(params[name].detach(), expected[name])
    for name, before in biases0.items():
        torch.testing.assert_close(params[name].detach(), before)


def test_bound_eqprop_kernel_reproduces_reference_step_compiled_driver() -> None:
    """Chunked driver: stops after the first 5-step chunk at this threshold."""
    _run_lock(compiled=True)


def test_bound_eqprop_kernel_reproduces_reference_step_eager_driver() -> None:
    """Eager driver: stops after step index ``START`` (6 steps) at this threshold."""
    _run_lock(compiled=False)


def test_eqprop_settle_step_launches_tanh_kernel_on_cuda(monkeypatch) -> None:
    """TODO137 P12: hidden-layer settle steps with a tanh activation route
    through ``TritonEqPropOps.step``; other activations stay torch."""
    import pytest

    if not torch.cuda.is_available():
        pytest.skip("a triton kernel needs a device tensor")
    from computronium.acceleration.triton_kernels import TritonEqPropOps

    calls = 0
    real_step = TritonEqPropOps.step

    def counting(h, pre_act, alpha, bias=None):
        nonlocal calls
        calls += 1
        return real_step(h, pre_act, alpha, bias)

    monkeypatch.setattr(TritonEqPropOps, "step", staticmethod(counting))
    backend = EqPropKernelBackend()
    backend._layers = [  # type: ignore[assignment]  (stub views for the step)
        SimpleNamespace(
            weight=torch.randn(4, 3, device="cuda"), bias=torch.randn(4, device="cuda")
        ),
        SimpleNamespace(
            weight=torch.randn(2, 4, device="cuda"), bias=torch.randn(2, device="cuda")
        ),
    ]
    backend._activation = torch.nn.Tanh()
    backend._settle_step_size = 0.1
    backend._residual = False
    backend._nudge_beta = 0.5
    acts = [
        torch.randn(5, 3, device="cuda"),
        torch.randn(5, 4, device="cuda"),
        torch.randn(5, 2, device="cuda"),
    ]
    out = backend._settle_step(acts, None)
    assert calls == 1  # one hidden layer; the head stays torch
    expected_hidden = acts[1] + 0.1 * (
        torch.tanh(
            acts[0] @ backend._layers[0].weight.T
            + backend._layers[0].bias
            + acts[2] @ backend._layers[1].weight
        )
        - acts[1]
    )
    torch.testing.assert_close(out[1], expected_hidden, atol=1e-5, rtol=1e-4)
