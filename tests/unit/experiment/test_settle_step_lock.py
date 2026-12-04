"""The settle step has one declaration (TODO119).

The factory default and the experiment space's ``dynamics_step_size_default``
prior disagreed: the factory said 0.1, the composed box ran 0.0316, and 0.1 is
the collapsed cell at the vision base box (0.8065 against 0.9171, mnist/L0, one
epoch, measured 2026-12-04). The factory now takes its default from
``SETTLE_STEP_DEFAULT``, and the prior row references that same object.
"""

from __future__ import annotations

import pytest

from computronium.experiment.schema.seed_registries import PRIORS
from computronium.ontology.dynamics import SETTLE_STEP_DEFAULT, StateDynamicsConfig


def _center(name: str) -> object:
    spec = next(spec for spec in PRIORS if spec.name == name)
    return spec.params["center"]


def test_the_space_prior_references_the_factory_default() -> None:
    assert _center("dynamics_step_size_default") is SETTLE_STEP_DEFAULT


def test_the_factory_takes_its_default_from_that_declaration() -> None:
    assert StateDynamicsConfig.energy_minimization().step_size == pytest.approx(
        SETTLE_STEP_DEFAULT
    )
