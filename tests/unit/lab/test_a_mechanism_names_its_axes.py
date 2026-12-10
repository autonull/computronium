"""Lock W5: a mechanism names each axis once, and its arms move together.

A one-axis move is V6's law fix; a crossing is the same evidence rule with
two axes. A repeated axis is one move written twice, and an unknown axis is
refused before a cell runs.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.cli import _law_arms, _law_moves
from computronium.lab.defects import Defect, law_fix, open_defects, record
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path


def _below(store: Store, box: Box) -> Defect:
    defect = Defect(
        task="xor",
        box=box.to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task xor",
        test="tests/unit/lab/test_triage.py::test_below_the_best_point_is_a_defect",
    )
    record(store, defect)
    return defect


def _scored(box: Box, score: float, bar: float = 0.1) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="xor", seed=0, epochs=1),
        status="ok",
        metrics={"val_acc": score},
        ruler="val_acc",
        direction="maximize",
        bar=bar,
    )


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
    arms = _law_arms([defect], {"geometry": "attention", "substrate": "analog"}, arm)
    assert list(arms) == [arm.with_(geometry="attention", substrate="analog").key()]


@pytest.mark.timeout(300)
def test_one_moved_box_closes_every_original_arm(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    adam = Box(update="adam", params=(("update.step_size", 1e-5),))
    euclidean = Box(update="euclidean", params=(("update.step_size", 1e-5),))
    first = _below(store, adam)
    second = _below(store, euclidean)
    arms = _law_arms([first, second], {"update": "ortho_adam"}, Box())
    moved, defects = next(iter(arms.values()))
    assert {defect.key for defect in defects} == {first.key, second.key}
    assert (
        law_fix(
            store,
            "xor",
            [defect.box for defect in defects],
            moved=moved,
            retests=[_scored(moved, 0.94)],
        )
        == 2
    )
    assert open_defects(store) == []
