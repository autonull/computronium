"""Lock: the bound FA kernel reproduces the reference credit's layered path.

TODO38 step parity (FA/digits cell): the composed system's
``RandomProjectionsCredit`` computes ``delta_out = dL/dlogits`` through the
task loss and walks it through fixed feedback matrices seeded per weight
name (``crc32``), with no activation derivative, ``err.T @ a / batch`` per
layer, weight pseudo-gradients only. A bound ``FAKernelBackend`` clones
those matrices and that loss at ``bind_system`` and must land on the same
parameters step for step, momentum buffer included. The stub credit below
generates its feedback exactly as ``FeedbackMatrixMixin`` does; expected
values are manual layered-path arithmetic, not kernel calls.
"""

from __future__ import annotations

import zlib
from types import SimpleNamespace

import torch
import torch.nn.functional
from torch import Tensor

from computronium.acceleration.fa_kernels import FAKernelBackend
from computronium.acceleration.kernel_backend import HardwareTarget, KernelConfig

MOMENTUM = 0.9
LR = 0.1
FEEDBACK_SCALE = 0.01


class _StubCredit:
    """``FeedbackMatrixMixin._init_feedback_weights``, faithfully stubbed."""

    def __init__(self) -> None:
        self.config = SimpleNamespace(
            credit_norm="none",
            adaptive_feedback=False,
            feedback_lr=0.05,
            feedback_scale=FEEDBACK_SCALE,
            orthogonal_init=False,
        )
        self._feedback_weights: dict[str, Tensor] = {}

    def _init_feedback_weights(self, geometry) -> None:
        if self._feedback_weights:
            return
        for name, param in geometry.params.items():
            if "weight" in name and param.ndim == 2:
                gen = torch.Generator(device=param.device)
                gen.manual_seed(zlib.crc32(name.encode()))
                self._feedback_weights[name] = (
                    torch.randn_like(param, generator=gen) * FEEDBACK_SCALE
                )


def _cell():
    torch.manual_seed(7)
    params = {
        "0.weight": torch.nn.Parameter(torch.randn(2, 3) * 0.5),
        "0.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
        "2.weight": torch.nn.Parameter(torch.randn(2, 2) * 0.5),
        "2.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
    }
    geometry = SimpleNamespace(params=params)
    credit = _StubCredit()
    system = SimpleNamespace(geometry=geometry, credit=credit, loss_fn=None)
    x = torch.randn(4, 3)
    y = torch.tensor([0, 1, 1, 0])
    return params, credit, system, x, y


def _expected_step(params, feedback, buffers, x, y):
    """Manual layered path: returns (new params, new buffers)."""
    weights = {n: p.detach().clone() for n, p in params.items() if "weight" in n}
    hidden = torch.nn.functional.relu(
        torch.nn.functional.linear(x, weights["0.weight"], params["0.bias"])
    )
    logits = torch.nn.functional.linear(hidden, weights["2.weight"], params["2.bias"])
    delta = torch.autograd.grad(torch.nn.functional.cross_entropy(logits, y), logits)[0]
    batch = x.shape[0]
    err1 = delta.T @ hidden / batch
    err0 = (delta @ feedback["2.weight"]).T @ x / batch
    grads = {"0.weight": err0, "2.weight": err1}
    updated = dict(params)
    new_buffers = {}
    for name, grad in grads.items():
        buf = MOMENTUM * buffers.get(name, torch.zeros_like(grad)) + grad
        new_buffers[name] = buf
        updated[name] = params[name].detach() - LR * buf
    return updated, new_buffers


def test_bound_fa_kernel_reproduces_reference_layered_path() -> None:
    params, credit, system, x, y = _cell()
    backend = FAKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=FAKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM, "learning_rate": LR, "grad_clip": 0.0},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    assert backend._reference_aligned
    for bound, name in zip(
        backend._feedback_weights, ("0.weight", "2.weight"), strict=True
    ):
        torch.testing.assert_close(bound, credit._feedback_weights[name])
        assert bound is not credit._feedback_weights[name]

    biases0 = {n: p.detach().clone() for n, p in params.items() if "bias" in n}
    buffers: dict[str, Tensor] = {}
    expected = params
    for _ in range(2):
        expected, buffers = _expected_step(
            expected, credit._feedback_weights, buffers, x, y
        )
        backend.train_step(x, y)
        for name in ("0.weight", "2.weight"):
            torch.testing.assert_close(params[name].detach(), expected[name])
    for name, before in biases0.items():
        torch.testing.assert_close(params[name].detach(), before)


def test_bound_fa_step_runs_triton_launchers_on_cuda(monkeypatch) -> None:
    """TODO137 P12: the bound FA step launches the standalone triton ops."""
    import pytest

    if not torch.cuda.is_available():
        pytest.skip("a triton kernel needs a device tensor")
    import computronium.acceleration.fa_kernels as fa_module

    torch.manual_seed(7)
    params = {
        "0.weight": torch.nn.Parameter(torch.randn(2, 3, device="cuda") * 0.5),
        "0.bias": torch.nn.Parameter(torch.randn(2, device="cuda") * 0.1),
        "2.weight": torch.nn.Parameter(torch.randn(2, 2, device="cuda") * 0.5),
        "2.bias": torch.nn.Parameter(torch.randn(2, device="cuda") * 0.1),
    }
    system = SimpleNamespace(
        geometry=SimpleNamespace(params=params), credit=_StubCredit(), loss_fn=None
    )
    x = torch.randn(4, 3, device="cuda")
    y = torch.tensor([0, 1, 1, 0], device="cuda")
    calls = {"outer": 0, "feedback": 0}
    real_outer, real_feedback = (
        fa_module.fa_batched_outer_triton,
        fa_module.fa_feedback_projection_triton,
    )

    def counting_outer(pre, post):
        calls["outer"] += 1
        return real_outer(pre, post)

    def counting_feedback(error, feedback):
        calls["feedback"] += 1
        return real_feedback(error, feedback)

    monkeypatch.setattr(fa_module, "fa_batched_outer_triton", counting_outer)
    monkeypatch.setattr(fa_module, "fa_feedback_projection_triton", counting_feedback)
    backend = FAKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=FAKernelBackend.name,
            hardware=HardwareTarget.CUDA,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM, "learning_rate": LR, "grad_clip": 0.0},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    backend.train_step(x, y)
    assert calls == {"outer": 2, "feedback": 1}
