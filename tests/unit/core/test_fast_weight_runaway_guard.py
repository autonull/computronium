"""TODO156 — the fast-weight row ceiling keeps the Hebbian write finite."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import torch

from computronium.core.plasticity.fast_weights import (
    FAST_WEIGHT_NORM_CEILING,
    FastWeightPlasticity,
)
from computronium.state import CompositeState, SystemContext


def _context() -> SystemContext:
    geometry = SimpleNamespace(activation_layout=lambda batch_size: None)
    return cast(
        "SystemContext",
        SimpleNamespace(geometry=geometry, device=torch.device("cpu")),
    )


def test_a_huge_outer_product_stays_under_the_row_ceiling() -> None:
    plasticity = FastWeightPlasticity(fast_weight_dim=16, decay=0.9, learning_rate=0.1)
    psi = plasticity.initial_psi(None, batch_size=2)
    z = CompositeState(
        activity={
            "x": torch.full((2, 4), 1e6),
            "y": torch.full((2, 3), 1e6),
        },
        plastic=psi,
        substrate={},
    )

    out = plasticity.step(psi, z, _context())
    weights = out["fast_weights"]
    norms = weights.norm(dim=-1)

    assert torch.isfinite(weights).all()
    assert (norms <= FAST_WEIGHT_NORM_CEILING + 1e-4).all()


def test_a_non_finite_write_is_clamped_instead_of_poisoning_psi() -> None:
    plasticity = FastWeightPlasticity(fast_weight_dim=16, decay=0.9, learning_rate=0.1)
    psi = plasticity.initial_psi(None, batch_size=2)
    z = CompositeState(
        activity={
            "x": torch.full((2, 4), float("nan")),
            "y": torch.full((2, 3), float("inf")),
        },
        plastic=psi,
        substrate={},
    )

    out = plasticity.step(psi, z, _context())
    weights = out["fast_weights"]

    assert torch.isfinite(weights).all()
    assert (weights.norm(dim=-1) <= FAST_WEIGHT_NORM_CEILING + 1e-4).all()
