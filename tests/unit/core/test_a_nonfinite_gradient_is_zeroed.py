"""A non-finite pseudo-gradient is zeroed before the parameter update.

A diverged credit can emit NaN or inf into one layer's gradient; passing it
through poisons every parameter for the next step. The update receipt is
finite while the finite entries are unchanged.
"""

from __future__ import annotations

from types import SimpleNamespace

import torch

from computronium.core.pipeline import _apply_update


class _Update:
    config = SimpleNamespace(handles_own_clipping=True)

    def __init__(self) -> None:
        self.grads: list[torch.Tensor] | None = None
        self.biases: dict[str, torch.Tensor] | None = None

    def step(
        self,
        params: dict[str, torch.Tensor],
        grads: list[torch.Tensor],
        geometry: object,
        bias_grads: dict[str, torch.Tensor] | None,
    ) -> dict[str, torch.Tensor]:
        self.grads = grads
        self.biases = bias_grads
        return params


class _Geometry:
    def __init__(self) -> None:
        self.params: dict[str, torch.Tensor] = {"w": torch.ones(2, 2)}

    def update_params(self, params: dict[str, torch.Tensor]) -> None:
        self.params = params


def test_a_nonfinite_gradient_is_zeroed_before_the_update() -> None:
    update = _Update()
    geometry = _Geometry()
    grads = [torch.tensor([float("nan"), float("inf"), 1.0])]
    biases = {"b": torch.tensor([float("-inf"), 2.0])}

    _apply_update(geometry, update, grads, biases)  # type: ignore[arg-type]

    assert update.grads is not None
    assert torch.isfinite(update.grads[0]).all()
    assert update.grads[0][2].item() == 1.0
    assert update.biases is not None
    assert torch.isfinite(update.biases["b"]).all()
    assert update.biases["b"][1].item() == 2.0
