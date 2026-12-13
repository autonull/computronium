"""Lock: the bound Hebbian kernel reproduces the reference rate-STDP step.

TODO137 Phase 5 step parity (hebbian/digits cell): the composed system's
``TemporalTraceCredit`` under instantaneous dynamics is the rate-coded
fallback — per layer ``grad = -(a_plus * post^T@pre/B - a_minus *
pre^T@post/B transposed)``, per-parameter clipped at the credit's
``grad_clip``, weights only. At ``a_plus == a_minus`` the correlations
coincide and the step is identically zero. A bound ``HebbianKernelBackend``
adopts those semantics at ``bind_system`` and must land on the same
parameters step for step, momentum included, at unequal gains too.
Expected values are manual correlation arithmetic, not kernel calls.
"""

from __future__ import annotations

from types import SimpleNamespace

import torch
import torch.nn.functional

from computronium.acceleration.hebbian_kernels import HebbianKernelBackend
from computronium.acceleration.kernel_backend import HardwareTarget, KernelConfig

MOMENTUM = 0.9
LR = 0.1
A_PLUS = 1.0
A_MINUS = 0.5
CREDIT_CLIP = 1.0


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
        config=SimpleNamespace(topology_type="feedforward"),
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
                credit_type="temporal_trace",
                a_plus=A_PLUS,
                a_minus=A_MINUS,
                grad_clip=CREDIT_CLIP,
                homeostatic_scaling=False,
            )
        ),
        dynamics=SimpleNamespace(config=SimpleNamespace(dynamics_type="instantaneous")),
    )
    x = torch.randn(4, 3)
    y = torch.tensor([0, 1, 1, 0])
    return params, system, x, y


def _acts(weights, biases, x):
    acts = [x]
    h = x
    for i, (w, b) in enumerate(zip(weights, biases, strict=True)):
        h = torch.nn.functional.linear(h, w, b)
        if i < len(weights) - 1:
            h = torch.nn.functional.relu(h)
        acts.append(h)
    return acts


def _clip(grad):
    norm = grad.norm()
    if norm > CREDIT_CLIP:
        return grad * (CREDIT_CLIP / (norm + 1e-8))
    return grad


def _expected_step(params, buffers, x):
    weights = [params["0.weight"].detach(), params["2.weight"].detach()]
    biases = [params["0.bias"].detach(), params["2.bias"].detach()]
    acts = _acts(weights, biases, x)
    updated = dict(params)
    new_buffers = {}
    for i, name in enumerate(("0.weight", "2.weight")):
        pre, post = acts[i], acts[i + 1]
        causal = post.T @ pre / pre.shape[0]
        anticausal_w = (pre.T @ post / pre.shape[0]).T
        grad = _clip(-(A_PLUS * causal - A_MINUS * anticausal_w))
        buf = MOMENTUM * buffers.get(name, torch.zeros_like(grad)) + grad
        new_buffers[name] = buf
        updated[name] = params[name].detach() - LR * buf
    return updated, new_buffers


def test_bound_hebbian_kernel_reproduces_reference_rate_stdp_step() -> None:
    params, system, x, y = _cell()
    backend = HebbianKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=HebbianKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM, "learning_rate": LR, "grad_clip": 0.0},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    assert backend._reference_aligned
    assert type(backend._activation).__name__ == "ReLU"

    settled = _acts(
        [params["0.weight"].detach(), params["2.weight"].detach()],
        [params["0.bias"].detach(), params["2.bias"].detach()],
        x,
    )
    logits, _acts_out = backend.forward(x)
    torch.testing.assert_close(logits, settled[-1])

    biases0 = {n: p.detach().clone() for n, p in params.items() if "bias" in n}
    buffers = {}
    expected = params
    for _ in range(2):
        expected, buffers = _expected_step(expected, buffers, x)
        backend.train_step(x, y)
        for name in ("0.weight", "2.weight"):
            torch.testing.assert_close(params[name].detach(), expected[name])
    for name, before in biases0.items():
        torch.testing.assert_close(params[name].detach(), before)


def test_bound_hebbian_step_calls_outer_triton(monkeypatch) -> None:
    """TODO137 P12: the bound step routes each layer's correlation through
    ``hebbian_update_triton`` (one call per layer)."""
    import computronium.acceleration.hebbian_kernels as heb_module

    _params, system, x, y = _cell()
    calls = 0
    real = heb_module.hebbian_update_triton

    def counting(pre, post, lr):
        nonlocal calls
        calls += 1
        return real(pre, post, lr)

    monkeypatch.setattr(heb_module, "hebbian_update_triton", counting)
    backend = HebbianKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=HebbianKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM, "learning_rate": LR, "grad_clip": 0.0},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    backend.train_step(x, y)
    assert calls == 2
