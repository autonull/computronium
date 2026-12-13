"""Lock: the backprop rung reproduces the composed step, not a sibling rule.

The rung is attached only when its training step reproduces the system's own:
the same pseudo-gradient direction, the same weights-only contract, and the
same global-norm clip. Three defects made it train a different network —
an ascending pseudo-gradient, bias updates the reference never applies, and a
learning rate scaled away from the system's own — so the fixture compares one
step against autograd descent on the same geometry.

The parity probe feeds the rung; a class-index target reshaped to ``[B, 1]``
is read as a dense one-hot row, which is how the vision and continual base
cells failed at the target, not at the maths.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import torch

from computronium.acceleration.backprop_kernels import BackpropKernelBackend
from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelConfig,
)
from computronium.experiment.kernel.evaluate import _parity_probe
from computronium.ontology.geometry import FeedforwardGeometry, GeometryConfig

#: The step the fixture compares: one batch, one deterministic init.
INPUT_DIM, HIDDEN, OUTPUT_DIM, BATCH = 6, 8, 3, 4


def _geometry() -> FeedforwardGeometry:
    torch.manual_seed(0)
    return FeedforwardGeometry(
        GeometryConfig.feedforward(
            input_dim=INPUT_DIM, output_dim=OUTPUT_DIM, hidden_dims=(HIDDEN,)
        )
    )


def _backend(
    geometry: FeedforwardGeometry, *, train_biases: bool, momentum: float = 0.0
) -> BackpropKernelBackend:
    backend = BackpropKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=AlgorithmFamily.BACKPROP,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={
                "activation": "relu",
                "learning_rate": 0.1,
                "train_biases": train_biases,
                "grad_clip": 1e-3,
                "momentum": momentum,
            },
        )
    )
    backend.bind_system(SimpleNamespace(geometry=geometry))  # type: ignore[arg-type]
    return backend


def _reference_step(
    geometry: FeedforwardGeometry,
    x: torch.Tensor,
    y: torch.Tensor,
    *,
    train_biases: bool,
    momentum: float = 0.0,
    buffers: dict[str, torch.Tensor] | None = None,
) -> None:
    weight_names = [name for name in geometry.params if ".weight" in name]
    bias_names = [name for name in geometry.params if ".bias" in name]
    names = weight_names + (bias_names if train_biases else [])
    params = [geometry.params[name] for name in names]
    loss = torch.nn.functional.cross_entropy(geometry.forward(x), y)
    grads = torch.autograd.grad(loss, params)
    weight_grads = grads[: len(weight_names)]
    total_norm = torch.linalg.vector_norm(torch.stack([g.norm() for g in weight_grads]))
    scale = 1e-3 / (total_norm + 1e-8) if total_norm > 1e-3 else 1.0

    def apply(name: str, grad: torch.Tensor) -> None:
        if momentum > 0.0:
            assert buffers is not None
            buf = buffers.setdefault(name, torch.zeros_like(geometry.params[name]))
            buf.mul_(momentum).add_(grad)
            geometry.params[name] -= 0.1 * buf
        else:
            geometry.params[name] -= 0.1 * grad

    with torch.no_grad():
        for name, grad in zip(weight_names, weight_grads, strict=True):
            apply(name, scale * grad)
        if train_biases:
            for name, grad in zip(bias_names, grads[len(weight_names) :], strict=True):
                apply(name, grad)


@pytest.mark.parametrize("train_biases", [False, True])
def test_backprop_step_reproduces_autograd_descent(train_biases: bool) -> None:
    """One rung step equals the system's clipped SGD step, weight for weight."""
    geometry = _geometry()
    before = {name: p.detach().clone() for name, p in geometry.params.items()}
    x = torch.randn(BATCH, INPUT_DIM)
    y = torch.randint(0, OUTPUT_DIM, (BATCH,))

    backend = _backend(geometry, train_biases=train_biases)
    backend.train_step(x, y)
    rung = {name: p.detach().clone() for name, p in geometry.params.items()}

    with torch.no_grad():
        for name, value in before.items():
            geometry.params[name].copy_(value)
    _reference_step(geometry, x, y, train_biases=train_biases)

    for name in before:
        torch.testing.assert_close(
            rung[name], geometry.params[name], rtol=1e-5, atol=1e-6
        )


@pytest.mark.parametrize("train_biases", [False, True])
def test_backprop_momentum_reproduces_euclidean_trajectory(train_biases: bool) -> None:
    """Five heavy-ball steps equal the composed euclidean trajectory (TODO137).

    The one-step probe cannot see the accumulating buffer, so the lock runs
    the sequence: clipped gradients into ``buf ← 0.9·buf + g``, biases
    through the same buffer unclipped, weights-only when biases are frozen.
    """
    geometry = _geometry()
    before = {name: p.detach().clone() for name, p in geometry.params.items()}
    torch.manual_seed(7)
    batches = [
        (torch.randn(BATCH, INPUT_DIM), torch.randint(0, OUTPUT_DIM, (BATCH,)))
        for _ in range(5)
    ]

    backend = _backend(geometry, train_biases=train_biases, momentum=0.9)
    for x, y in batches:
        backend.train_step(x, y)
    rung = {name: p.detach().clone() for name, p in geometry.params.items()}

    with torch.no_grad():
        for name, value in before.items():
            geometry.params[name].copy_(value)
    buffers: dict[str, torch.Tensor] = {}
    for x, y in batches:
        _reference_step(
            geometry, x, y, train_biases=train_biases, momentum=0.9, buffers=buffers
        )

    for name in before:
        torch.testing.assert_close(
            rung[name], geometry.params[name], rtol=1e-5, atol=1e-6
        )


def test_backprop_step_leaves_biases_untouched_by_default() -> None:
    """The composed weights-only contract: a default rung trains no bias."""
    geometry = _geometry()
    biases = {n: p.detach().clone() for n, p in geometry.params.items() if ".bias" in n}
    x = torch.randn(BATCH, INPUT_DIM)
    y = torch.randint(0, OUTPUT_DIM, (BATCH,))

    _backend(geometry, train_biases=False).train_step(x, y)

    for name, value in biases.items():
        torch.testing.assert_close(geometry.params[name], value)


class _LoaderTask:
    name = "digits"
    input_dim = (INPUT_DIM,)
    output_dim = OUTPUT_DIM

    def get_dataloader(self, _split: str) -> list[tuple[torch.Tensor, torch.Tensor]]:
        return [(torch.zeros(2, INPUT_DIM), torch.tensor([1, 2]))]


class _Geometry:
    sequence_output = False


def test_parity_probe_keeps_class_index_targets_one_dimensional() -> None:
    """A ``[B]`` class-index target stays ``[B]``: ``[B, 1]`` is not a one-hot row."""
    probe = _parity_probe(SimpleNamespace(geometry=_Geometry()), _LoaderTask(), "cpu")

    assert probe is not None
    probe_x, probe_y = probe
    assert probe_x.shape == (2, INPUT_DIM)
    assert probe_y is not None
    assert probe_y.shape == (2,)
