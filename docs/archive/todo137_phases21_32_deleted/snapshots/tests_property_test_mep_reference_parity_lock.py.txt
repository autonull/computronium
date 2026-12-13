"""Lock: the bound MEP kernel reproduces the reference gradient step.

TODO137 Phase 6 step parity (mep/digits cell): the composed system's
``GradientCredit`` differentiates the task loss at the dynamics-nudged
output (instantaneous settle nudges the output layer toward the target);
``EuclideanUpdate`` global-norm clips the weight pseudo-gradients, leaves
bias gradients (``train_biases`` only) unclipped, and heavy-balls both.
A bound ``MEPKernelBackend`` adopts those semantics at ``bind_system``
and must land on the same parameters step for step, momentum included.

Also pinned here: ``kernel_config_of`` threads the credit ``beta`` onto
the ``KernelConfig.beta`` field — the field defaulted to 0.0 while beta
rode only in ``extra``, so beta-dividing backends (MEP/O1/Tile/
contrastive) read 0.0 on every composed attach and the legacy MEP step
produced NaN (Phase 6 diag).
Expected values are manual autograd arithmetic, not kernel calls.
"""

from __future__ import annotations

from types import SimpleNamespace

import torch
import torch.nn.functional

from computronium.acceleration.coordinate import kernel_config_of
from computronium.acceleration.kernel_backend import HardwareTarget, KernelConfig
from computronium.acceleration.mep_kernels import MEPKernelBackend

MOMENTUM = 0.9
LR = 0.1
NUDGE_BETA = 0.3
GRAD_CLIP = 0.05


def _cell(*, train_biases: bool = True, routing: bool = False):
    torch.manual_seed(13)
    params = {
        "0.weight": torch.nn.Parameter(torch.randn(2, 3) * 0.5),
        "0.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
        "2.weight": torch.nn.Parameter(torch.randn(2, 2) * 0.5),
        "2.bias": torch.nn.Parameter(torch.randn(2) * 0.1),
    }
    geometry = SimpleNamespace(
        params=params,
        config=SimpleNamespace(
            topology_type="feedforward",
            input_dim=3,
            output_dim=2,
            hidden_dims=(2,),
            num_layers=2,
        ),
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
                credit_type="gradient", train_biases=train_biases, beta=0.5
            )
        ),
        dynamics=SimpleNamespace(
            config=SimpleNamespace(
                dynamics_type="instantaneous", beta=NUDGE_BETA, max_steps=1
            )
        ),
        update=SimpleNamespace(
            config=SimpleNamespace(
                update_type="euclidean",
                step_size=LR,
                momentum=MOMENTUM,
                grad_clip=GRAD_CLIP,
            )
        ),
    )
    if routing:
        from computronium.core.plasticity.routing import RoutingPlasticity

        system.plasticity = RoutingPlasticity(gate_dim=8)
        system.context = SimpleNamespace(theta={}, device=None)
    x = torch.randn(4, 3)
    y = torch.tensor([0, 1, 1, 0])
    return params, system, x, y


def _expected_step(params, buffers, x, y):
    weights = [
        params["0.weight"].detach().clone().requires_grad_(True),
        params["2.weight"].detach().clone().requires_grad_(True),
    ]
    biases = [
        params["0.bias"].detach().clone().requires_grad_(True),
        params["2.bias"].detach().clone().requires_grad_(True),
    ]
    h = torch.nn.functional.linear(x, weights[0], biases[0])
    h = torch.nn.functional.relu(h)
    output = torch.nn.functional.linear(h, weights[1], biases[1])
    one_hot = torch.nn.functional.one_hot(y, num_classes=2).float()
    nudged = output + NUDGE_BETA * (one_hot - output)
    loss = torch.nn.functional.cross_entropy(nudged, y)
    grads = torch.autograd.grad(loss, [*weights, *biases])
    total = torch.linalg.vector_norm(torch.stack([g.norm() for g in grads[:2]]))
    scale = GRAD_CLIP / (total + 1e-8) if total > GRAD_CLIP else torch.tensor(1.0)
    updated = dict(params)
    new_buffers = {}
    names = ("0.weight", "2.weight", "0.bias", "2.bias")
    for idx, name in enumerate(names):
        grad = grads[idx] * scale if idx < 2 else grads[idx]
        buf = MOMENTUM * buffers.get(name, torch.zeros_like(grad)) + grad
        new_buffers[name] = buf
        updated[name] = params[name].detach() - LR * buf
    return updated, new_buffers


def test_bound_mep_kernel_reproduces_reference_gradient_step() -> None:
    params, system, x, y = _cell()
    backend = MEPKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=MEPKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={
                "momentum": MOMENTUM,
                "learning_rate": LR,
                "grad_clip": GRAD_CLIP,
            },
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    assert backend._reference_aligned
    assert backend._train_biases
    assert type(backend._activation).__name__ == "ReLU"

    h = torch.nn.functional.linear(
        x, params["0.weight"].detach(), params["0.bias"].detach()
    )
    expected_out = torch.nn.functional.linear(
        torch.nn.functional.relu(h),
        params["2.weight"].detach(),
        params["2.bias"].detach(),
    )
    logits, _acts = backend.forward(x)
    torch.testing.assert_close(logits, expected_out)

    buffers = {}
    expected = params
    for _ in range(2):
        expected, buffers = _expected_step(expected, buffers, x, y)
        backend.train_step(x, y)
        for name in params:
            torch.testing.assert_close(params[name].detach(), expected[name])


def test_kernel_config_of_threads_beta_field() -> None:
    _params, system, _x, _y = _cell()
    config = kernel_config_of(system, MEPKernelBackend)  # type: ignore[arg-type]
    assert config.beta == 0.5
    assert config.extra["beta"] == 0.5


def _routing_mask(
    act_index: int, width: int, gate_logits: torch.Tensor
) -> torch.Tensor:
    """RoutingPlasticity.modulate's per-layer mask, from its seeded draws."""
    generator = torch.Generator()
    generator.manual_seed(act_index * 2654435761 + width)
    unit_proj = torch.randn(8, width, generator=generator) / (8**0.5)
    return torch.sigmoid(gate_logits @ unit_proj)


def test_bound_mep_kernel_reproduces_routing_modulated_step() -> None:
    """With routing plasticity bound, the aligned step modulates ψ-first.

    Manual routing: gate logits step from zero ψ by ``lr * x @ G``
    (G seeded per input_dim), each act scaled by ``sigmoid(logits @ U_i)``
    (U seeded per layer/width), loss at the modulated nudged output.
    """
    params, system, x, y = _cell(train_biases=False, routing=True)
    backend = MEPKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=MEPKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM, "learning_rate": LR, "grad_clip": GRAD_CLIP},
        )
    )
    backend.bind_system(system)  # type: ignore[arg-type]
    assert backend._reference_aligned
    assert backend._plasticity is not None

    def expected_step(current, buffers):
        weights = [
            current["0.weight"].detach().clone().requires_grad_(True),
            current["2.weight"].detach().clone().requires_grad_(True),
        ]
        biases = [
            current["0.bias"].detach().clone().requires_grad_(True),
            current["2.bias"].detach().clone().requires_grad_(True),
        ]
        acts = [x]
        h = torch.nn.functional.linear(x, weights[0], biases[0])
        acts.append(torch.nn.functional.relu(h))
        out = torch.nn.functional.linear(acts[-1], weights[1], biases[1])
        acts.append(out)
        one_hot = torch.nn.functional.one_hot(y, num_classes=2).float()
        nudged_acts = [*acts[:-1], out + NUDGE_BETA * (one_hot - out)]
        generator = torch.Generator()
        generator.manual_seed(3 * 7717 + 13)
        gate_proj = torch.randn(3, 8, generator=generator) / (3**0.5)
        gate_logits = 0.01 * (x @ gate_proj)
        modulated = [
            act * _routing_mask(i, act.shape[-1], gate_logits)
            for i, act in enumerate(nudged_acts)
        ]
        loss = torch.nn.functional.cross_entropy(modulated[-1], y)
        grads = torch.autograd.grad(loss, weights)
        total = torch.linalg.vector_norm(torch.stack([g.norm() for g in grads]))
        scale = GRAD_CLIP / (total + 1e-8) if total > GRAD_CLIP else torch.tensor(1.0)
        updated = dict(current)
        new_buffers = {}
        for idx, name in enumerate(("0.weight", "2.weight")):
            grad = grads[idx] * scale
            buf = MOMENTUM * buffers.get(name, torch.zeros_like(grad)) + grad
            new_buffers[name] = buf
            updated[name] = current[name].detach() - LR * buf
        return updated, new_buffers

    biases0 = {n: p.detach().clone() for n, p in params.items() if "bias" in n}
    buffers = {}
    expected = params
    for _ in range(2):
        expected, buffers = expected_step(expected, buffers)
        backend.train_step(x, y)
        for name in ("0.weight", "2.weight"):
            torch.testing.assert_close(params[name].detach(), expected[name])
    for name, before in biases0.items():
        torch.testing.assert_close(params[name].detach(), before)
