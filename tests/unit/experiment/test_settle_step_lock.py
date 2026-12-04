"""One declared settle step per dynamics (TODO119).

The factories declared 0.1 while every composed cell ran the experiment
space's prior (0.0316 shared; 0.001 diffusion; 0.01 predictive_settling), so a
direct construction trained a different box. Measured at the vision base box
(2026-12-04, mnist/L0, one epoch): 0.1 collapsed at 0.8065 where the space's
0.0316 gave 0.9082. Every factory now takes ``settle_step_default``, and the
prior rows reference the same objects.
"""

from __future__ import annotations

import pytest

from computronium.experiment.schema.seed_registries import PRIORS
from computronium.ontology.dynamics import (
    SETTLE_STEP_CALIBRATED,
    SETTLE_STEP_DEFAULT,
    StateDynamicsConfig,
    settle_step_default,
)

FACTORIES = (
    "energy_minimization",
    "predictive_settling",
    "error_predictive_coding",
    "spike_integration",
    "instantaneous",
    "diffusion",
    "lazy",
    "pc_alm",
)


def _center(name: str) -> object:
    spec = next(spec for spec in PRIORS if spec.name == name)
    return spec.params["center"]


def test_every_factory_takes_the_declared_step() -> None:
    for dynamics in FACTORIES:
        factory = getattr(StateDynamicsConfig, dynamics)
        assert factory().step_size == pytest.approx(settle_step_default(dynamics))


def test_every_prior_row_references_that_declaration() -> None:
    assert _center("dynamics_step_size_default") is SETTLE_STEP_DEFAULT
    for dynamics, value in SETTLE_STEP_CALIBRATED.items():
        assert _center(f"dynamics_step_size_{dynamics}") is value
