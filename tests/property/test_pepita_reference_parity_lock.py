"""Locks: PepitaCredit caches one fixed B; the bound PEPITA kernel mirrors it.

TODO38 step parity (PEPITA/cifar10 cell): ``PepitaCredit`` steps on one
fixed feedback matrix B — ``delta = one_hot - softmax(logits1)``,
``x_tilde = x + gamma * delta @ B``, exact autograd grads of the
second-pass CE, per-parameter clipped (weights), biases from the same
pass. The first lock pins the cache (the documented contract the code
now honors); the second pins the bound kernel against manual
second-pass arithmetic, momentum and both clips included.
"""

from __future__ import annotations

from types import SimpleNamespace

import torch
import torch.nn.functional

from computronium.acceleration.ff_kernels import PEPITAKernelBackend
from computronium.acceleration.kernel_backend import HardwareTarget, KernelConfig
from computronium.ontology.credit import PepitaCredit

MOMENTUM = 0.9
LR = 0.1
GAMMA = 0.05
CREDIT_CLIP = 0.3
GLOBAL_CLIP = 0.4


class DigitalSubstrate:
    """Name-only stub: the bound guard reads the substrate class name."""


def test_pepita_credit_caches_one_fixed_feedback_matrix() -> None:
    torch.manual_seed(3)
    credit = PepitaCredit()
    x = torch.zeros(2, 6)
    delta = torch.zeros(2, 4)
    first = credit._modulated_input(x, delta)  # ruff: ignore[private-member-access]
    second = credit._modulated_input(x, delta)  # ruff: ignore[private-member-access]
    assert credit._feedback_matrix is not None  # ruff: ignore[private-member-access]
    torch.testing.assert_close(first, second)
    assert credit._feedback_matrix.shape == (4, 6)  # ruff: ignore[private-member-access]


def _cell():
    torch.manual_seed(17)
    params = {
        "0.weight": torch.nn.Parameter(torch.randn(2, 3) * 0.5),
        "0.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
        "2.weight": torch.nn.Parameter(torch.randn(2, 2) * 0.5),
        "2.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
    }
    feedback = torch.randn(2, 3)
    geometry = SimpleNamespace(params=params)
    system = SimpleNamespace(
        geometry=geometry,
        substrate=DigitalSubstrate(),
        credit=SimpleNamespace(
            config=SimpleNamespace(
                credit_type="pepita",
                feedback_scale=GAMMA,
                feedback_matrix=feedback,
                grad_clip=CREDIT_CLIP,
            ),
            _feedback_matrix=None,
            _modulated_input=lambda x, d: x + GAMMA * (d @ feedback),
        ),
    )
    x = torch.randn(4, 3)
    y = torch.tensor([0, 1, 1, 0])
    return params, feedback, system, x, y


def _forward(params, weights, biases, x):
    h = torch.nn.functional.relu(torch.nn.functional.linear(x, weights[0], biases[0]))
    return torch.nn.functional.linear(h, weights[1], biases[1])


def _expected_step(params, feedback, buffers, x, y):
    detached = [params["0.weight"].detach(), params["2.weight"].detach()]
    detached_b = [params["0.bias"].detach(), params["2.bias"].detach()]
    with torch.no_grad():
        logits1 = _forward(params, detached, detached_b, x)
        delta = torch.nn.functional.one_hot(y, num_classes=2).float() - torch.softmax(
            logits1, dim=-1
        )
    x_tilde = x + GAMMA * (delta @ feedback)
    weights = [w.clone().requires_grad_(True) for w in detached]
    biases = [b.clone().requires_grad_(True) for b in detached_b]
    loss2 = torch.nn.functional.cross_entropy(
        _forward(params, weights, biases, x_tilde), y
    )
    grads = torch.autograd.grad(loss2, [*weights, *biases])
    weight_grads = []
    for grad in grads[:2]:
        norm = grad.norm()
        weight_grads.append(
            grad * (CREDIT_CLIP / (norm + 1e-8)) if norm > CREDIT_CLIP else grad
        )
    total = torch.linalg.vector_norm(torch.stack([g.norm() for g in weight_grads]))
    if total > GLOBAL_CLIP:
        scale = GLOBAL_CLIP / (total + 1e-8)
        weight_grads = [g * scale for g in weight_grads]
    updated = dict(params)
    new_buffers = {}
    names = ("0.weight", "0.bias", "2.weight", "2.bias")
    ordered = [weight_grads[0], grads[2], weight_grads[1], grads[3]]
    for name, grad in zip(names, ordered, strict=True):
        buf = MOMENTUM * buffers.get(name, torch.zeros_like(grad)) + grad
        new_buffers[name] = buf
        updated[name] = params[name].detach() - LR * buf
    return updated, new_buffers


def test_bound_pepita_kernel_reproduces_reference_second_pass() -> None:
    params, feedback, system, x, y = _cell()
    backend = PEPITAKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=PEPITAKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={
                "momentum": MOMENTUM,
                "learning_rate": LR,
                "grad_clip": GLOBAL_CLIP,
                "input_dim": 3,
                "output_dim": 2,
            },
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    assert backend._reference_aligned
    torch.testing.assert_close(backend._reference_feedback, feedback)

    buffers = {}
    expected = params
    for _ in range(2):
        expected, buffers = _expected_step(expected, feedback, buffers, x, y)
        backend.train_step(x, y)
        for name in ("0.weight", "0.bias", "2.weight", "2.bias"):
            torch.testing.assert_close(params[name].detach(), expected[name])


def test_bound_pepita_step_calls_feedback_projection(monkeypatch) -> None:
    """TODO137 P12: the bound step routes ``delta @ B`` through the FA
    feedback-projection launcher (one call per step)."""
    import computronium.acceleration.ff_kernels as ff_module

    _params, _feedback, system, x, y = _cell()
    calls = 0
    real = ff_module.fa_feedback_projection_triton

    def counting(error, feedback):
        nonlocal calls
        calls += 1
        return real(error, feedback)

    monkeypatch.setattr(ff_module, "fa_feedback_projection_triton", counting)
    backend = PEPITAKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=PEPITAKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"learning_rate": LR, "momentum": MOMENTUM, "grad_clip": 0.0},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    backend.train_step(x, y)
    assert calls == 1
