"""Computronium Experiment Learning Package — Pillar 5: learning primitives."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from computronium.experiment.learning import (
        benchmark,
        icu,
        prior,
        reasoning,
        surrogate,
    )

__all__ = [
    "benchmark",
    "icu",
    "prior",
    "reasoning",
    "surrogate",
]


def __getattr__(name: str) -> Any:
    if name not in __all__:
        raise AttributeError(
            f"module 'computronium.experiment.learning' has no attribute '{name}'"
        )
    module = __import__(f"computronium.experiment.learning.{name}", fromlist=[name])
    globals()[name] = module
    return module


def __dir__() -> list[str]:
    return __all__
