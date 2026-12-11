"""A clip is one kernel, not one op per element.

``NaturalGradientUpdate`` computed its clip norm as
``torch.stack([torch.norm(g) for g in nat_grad.flatten()])``: a Python loop
over every element of every weight tensor, once per step. On digits at the
50k parameter budget that is ~50,000 tiny kernels per step, and the cell never
finished inside its 240 s watchdog (measured 2026-12-07).
"""

from __future__ import annotations

import time

import torch

from computronium.ontology.geometry import FeedforwardGeometry, GeometryConfig
from computronium.ontology.update import NaturalGradientUpdate, ParameterUpdateConfig


def test_a_clipped_step_costs_one_kernel() -> None:
    geometry = FeedforwardGeometry(
        GeometryConfig.feedforward(input_dim=64, output_dim=10, hidden_dims=(128,))
    )
    update = NaturalGradientUpdate(ParameterUpdateConfig.natural_gradient())
    params = {name: value.detach().clone() for name, value in geometry.params.items()}
    names = [name for name in params if params[name].ndim == 2]

    torch.manual_seed(0)
    started = time.monotonic()
    for _ in range(20):
        grads = [torch.randn_like(params[name]) for name in names]
        params = update.step(params, grads, geometry)
    elapsed = time.monotonic() - started

    assert elapsed < 2.0, f"20 steps took {elapsed:.1f} s; the clip loops per element"
    assert all(torch.isfinite(value).all() for value in params.values())
