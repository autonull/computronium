"""A parameter budget fits an explicit width before building the raw width.

Measured 2026-12-16 (TODO147): a search trial with hidden_dim 2088 and 6
attention layers made `_fit_geometry` build the raw width through its budget
binary search; the host OOM killer took the worker at 0.0 s. The exponential
width search starts at the smallest valid width, so the raw width is never
built and the fit is found in milliseconds.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from computronium.experiment.kernel import compose
from computronium.experiment.kernel.compose import (
    _fit_geometry,
    compose_configs,
    geometry_param_count,
)
from computronium.measure.systems import reference_system

if TYPE_CHECKING:
    import pytest


def test_the_fit_never_builds_the_raw_width(monkeypatch: pytest.MonkeyPatch) -> None:
    widths: list[int] = []

    def fake_count(config: object) -> int:
        hidden = int(config.hidden_dims[0])  # type: ignore[attr-defined]
        widths.append(hidden)
        layers = len(config.hidden_dims)  # type: ignore[attr-defined]
        return 12 * layers * hidden * hidden

    monkeypatch.setattr(compose, "geometry_param_count", fake_count)
    config = _fit_geometry(
        {
            "hidden_dim": 1024,
            "num_heads": 4,
            "num_layers": 6,
            "init_scale": 1.0,
        },
        topology="attention",
        input_shape=(1, 8, 8),
        output_dim=10,
        param_budget=50_000,
    )
    assert widths
    assert max(widths) < 1024
    assert config.hidden_dims[0] <= 64


def test_the_fitted_explicit_width_respects_the_budget() -> None:
    reference = reference_system("digits", device="cpu")
    coordinate = replace(
        reference,
        geometry="attention",
        params={
            "geometry.hidden_dim": 1024,
            "geometry.num_heads": 4,
            "geometry.num_layers": 6,
            "geometry.init_scale": 1.0,
        },
    )
    config = compose_configs(
        coordinate=coordinate,
        geometry={},
        input_shape=(1, 8, 8),
        output_dim=10,
        param_budget=50_000,
        task=None,
    )
    assert config.geometry.hidden_dims[0] < 1024
    assert geometry_param_count(config.geometry) <= 50_000
