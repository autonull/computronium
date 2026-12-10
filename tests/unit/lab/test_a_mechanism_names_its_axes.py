"""Lock W5: a mechanism names each axis once, and its arms move together.

A one-axis move is V6's law fix; a crossing is the same evidence rule with
two axes. A repeated axis is one move written twice, and an unknown axis is
refused before a cell runs.
"""

from __future__ import annotations

import pytest

from computronium.lab.cli import _law_arms, _law_moves
from computronium.lab.defects import Defect
from computronium.lab.space import Box


def test_a_crossing_names_both_axes() -> None:
    assert _law_moves(["geometry:attention", "substrate:analog"]) == {
        "geometry": "attention",
        "substrate": "analog",
    }


def test_a_repeated_axis_is_refused() -> None:
    with pytest.raises(ValueError, match="names 'geometry' twice"):
        _law_moves(["geometry:attention", "geometry:feedforward"])


@pytest.mark.parametrize("declaration", ["knob:0.1", "geometry"])
def test_an_unknown_axis_or_empty_level_is_refused(declaration: str) -> None:
    with pytest.raises(ValueError, match="--level needs one of"):
        _law_moves([declaration])


def test_the_arms_move_on_the_whole_crossing() -> None:
    arm = Box()
    defect = Defect(
        task="xor",
        box=arm.to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task xor",
        test="tests/unit/lab/test_triage.py::test_below_the_best_point_is_a_defect",
    )
    arms = _law_arms([defect], {"geometry": "attention", "substrate": "analog"})
    assert list(arms) == [arm.with_(geometry="attention", substrate="analog").key()]
