"""A setting the sampled system refuses is never offered.

Numeric settings are sampled only from the harvested active space of
the sampled system's own primitives; the schema's ``active()`` oracle
refuses any offered key its selection cannot read. A refused draw (a
system legality refuses outright) costs no result row.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

import pytest

from computronium.experiment.schema.harvest import harvest_schema
from computronium.measure.batch import scan_batches
from computronium.measure.search import (
    SearchSpec,
    accepted_numeric,
    run_search,
    sample_system,
)
from computronium.measure.systems import reference_system

if TYPE_CHECKING:
    from pathlib import Path


def test_sampled_settings_are_all_accepted_by_the_sampled_system() -> None:
    reference = reference_system("xor", device="cpu")
    schema = harvest_schema()
    rng = random.Random(0)
    for _ in range(25):
        coordinate = sample_system("xor", reference=reference, rng=rng, device="cpu")
        # active() raises InactiveHyperparameterError on any offered key
        # the sampled selection cannot read.
        active = schema.active(coordinate)
        active_names = {f"{s.axis_name}.{s.name}" for s in active.specs}
        for key in accepted_numeric(coordinate):
            assert key in active_names
        for key in coordinate.params:
            if key in accepted_numeric(coordinate):
                assert key in active_names


def test_a_restricted_search_offers_only_the_named_axes_and_settings() -> None:
    reference = reference_system("xor", device="cpu")
    rng = random.Random(1)
    coordinate = sample_system(
        "xor",
        reference=reference,
        choices=("update",),
        numeric=frozenset({"step_size"}),
        rng=rng,
        device="cpu",
    )
    for axis in ("substrate", "geometry", "dynamics", "plasticity", "credit"):
        assert getattr(coordinate, axis) == getattr(reference, axis)
    step_keys = {k for k in coordinate.params if k.endswith("step_size")}
    assert step_keys <= {"update.step_size"}


def test_pc_alm_dual_beta_is_never_offered_twice() -> None:
    """PC-ALM names one dual scale: dynamics.beta only (TODO136 F1).

    Measured 2026-12-12: a digits search trial naming pc_alm dynamics
    and pc_alm credit died at compose ("dual scale is declared twice")
    because the two betas were sampled independently. The credit takes
    its scale from the dynamics, so search offers dynamics.beta and
    never credit.beta for this pairing.
    """
    from computronium.measure.search import _trial_params
    from computronium.measure.systems import coordinate_for

    reference = reference_system("digits", device="cpu")
    axes = {
        name: getattr(reference, name)
        for name in (
            "substrate",
            "geometry",
            "dynamics",
            "plasticity",
            "credit",
            "update",
        )
    }
    coordinate = coordinate_for(
        {**axes, "dynamics": "pc_alm", "credit": "pc_alm"}, "digits", device="cpu"
    )
    offered = accepted_numeric(coordinate)
    assert "dynamics.beta" in offered
    assert "credit.beta" not in offered
    assert "credit.beta" not in _trial_params(
        coordinate, reference, ("dynamics", "credit"), None
    )

    from computronium.measure.systems import levels_for_task

    rng = random.Random(0)
    levels = {
        **levels_for_task("digits"),
        "dynamics": ["pc_alm"],
        "credit": ["pc_alm"],
    }
    drawn = sample_system(
        "digits",
        reference=reference,
        choices=("dynamics", "credit"),
        rng=rng,
        levels=levels,
        device="cpu",
    )
    assert drawn.dynamics == "pc_alm" and drawn.credit == "pc_alm"
    assert "credit.beta" not in drawn.params
    assert "dynamics.beta" in drawn.params


@pytest.mark.timeout(180)
def test_a_refused_draw_costs_no_result(tmp_path: Path) -> None:
    results_dir = tmp_path / "exp"
    outcome = run_search(
        results_dir,
        SearchSpec(
            task="xor",
            trials=2,
            choices="geometry",
            workers=1,
            device="cpu",
            levels_override={"geometry": ["conv"]},
        ),
    )

    assert outcome.written == 0
    assert outcome.spent == 0
    assert "refuses" in outcome.stopped
    snapshots = scan_batches(results_dir)
    assert len(snapshots) == 1
    assert snapshots[0].results == ()
