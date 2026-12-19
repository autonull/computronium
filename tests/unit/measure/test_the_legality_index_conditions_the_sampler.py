"""The legality index conditions the sampler on the declared rules.

One legacy index (``refusal_for``) owns legality. The index caches its
one-axis answers and evaluates a declared void rule as soon as every axis
that rule reads is assigned, so a companion value on a later axis stays
reachable. A sampler draw is legal, or it is refused with a named reason
and spends no result row.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

import pytest

from computronium.measure.legality import SAMPLE_ORDER, LegalityIndex
from computronium.measure.search import SearchSpec, run_search, sample_system
from computronium.measure.systems import (
    AXES,
    arm,
    coordinate_for,
    levels_for_task,
    reference_system,
    refusal_for,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.timeout(300)
def test_the_index_matches_refusal_for_on_a_fixed_grid() -> None:
    reference = reference_system("xor", device="cpu")
    levels = levels_for_task("xor")
    index = LegalityIndex("xor", reference, levels, device="cpu")

    for axis in SAMPLE_ORDER:
        for value in levels[axis]:
            moved = arm(reference, axis, value)
            assert index.one_axis_refusal(axis, value) == refusal_for(
                moved, "xor", device="cpu"
            )


def test_a_draw_keeps_a_companion_value_reachable() -> None:
    """pc_alm dynamics is refused alone and legal with pc_alm credit."""
    reference = reference_system("digits", device="cpu")
    levels = {
        **levels_for_task("digits"),
        "dynamics": ["pc_alm"],
        "credit": ["pc_alm"],
    }
    index = LegalityIndex("digits", reference, levels, device="cpu")

    drawn, reason = index.draw(("dynamics", "credit"), random.Random(0))

    assert reason is None
    assert drawn is not None
    assert drawn == {"dynamics": "pc_alm", "credit": "pc_alm"}
    axes = {axis: getattr(reference, axis) for axis in AXES} | drawn
    assert refusal_for(coordinate_for(axes, "digits", device="cpu"), "digits") is None


@pytest.mark.timeout(300)
def test_a_sampled_coordinate_is_legal_or_names_its_refusal() -> None:
    reference = reference_system("xor", device="cpu")
    rng = random.Random(0)

    for _ in range(20):
        try:
            coordinate = sample_system(
                "xor", reference=reference, rng=rng, device="cpu"
            )
        except ValueError as exc:
            assert "no legal" in str(exc)
        else:
            assert refusal_for(coordinate, "xor", device="cpu") is None


@pytest.mark.timeout(300)
def test_a_refused_search_draw_records_its_reason_without_a_row(
    tmp_path: Path,
) -> None:
    outcome = run_search(
        tmp_path / "exp",
        SearchSpec(
            task="xor",
            trials=1,
            choices="geometry",
            workers=1,
            device="cpu",
            levels_override={"geometry": ["conv"]},
        ),
    )

    assert outcome.written == 0
    assert outcome.spent == 0
    assert outcome.draws >= 1
    assert outcome.refused_draws >= 1
    assert outcome.refusal_reasons
    assert "refuses" in outcome.stopped
