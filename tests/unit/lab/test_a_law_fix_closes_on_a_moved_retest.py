"""Lock V13: a below-bar arm closes only when its law, moved, clears its bar.

An arm's ladder already ran, so a retune of its own box returns the same
below-bar score: the ledger would be a circle. The fix is the law — one axis
moved (V6's ``geometry=attention``) — and its evidence is the moved row.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import (
    Defect,
    law_fix,
    open_defects,
    record,
    resolve_box,
)
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path


def _below(box: Box) -> Defect:
    return Defect(
        task="xor",
        box=box.to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task xor",
        test="tests/unit/lab/test_triage.py::test_below_the_best_point_is_a_defect",
    )


def _scored(box: Box, score: float, bar: float = 0.1) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="xor", seed=0, epochs=1),
        status="ok",
        metrics={"val_acc": score},
        ruler="val_acc",
        direction="maximize",
        bar=bar,
    )


def test_a_retune_of_the_arm_is_not_a_law_fix(tmp_path: Path) -> None:
    """The same box at a cleared score is not evidence of a moved law."""
    store = Store(tmp_path / "lab.sqlite3")
    arm = Box()
    record(store, _below(arm))
    assert (
        law_fix(
            store,
            "xor",
            [arm.to_dict()],
            moved=arm,
            retests=[_scored(arm, 0.94)],
        )
        == 0
    )
    assert len(open_defects(store)) == 1


def test_a_law_move_that_clears_the_bar_closes(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    arm = Box()
    record(store, _below(arm))
    moved = arm.with_(geometry="attention")
    assert (
        law_fix(
            store,
            "xor",
            [arm.to_dict()],
            moved=moved,
            retests=[_scored(moved, 0.94)],
        )
        == 1
    )
    assert open_defects(store) == []


def test_a_law_move_below_the_bar_stays_open(tmp_path: Path) -> None:
    """A moved law at chance is the same below-bar arm, not a fix."""
    store = Store(tmp_path / "lab.sqlite3")
    arm = Box(params=(("update.step_size", 1e-05),))
    record(store, _below(arm))
    moved = arm.with_(geometry="attention")
    assert (
        law_fix(
            store,
            "xor",
            [arm.to_dict()],
            moved=moved,
            retests=[_scored(moved, 0.092)],
        )
        == 0
    )
    assert len(open_defects(store)) == 1


def test_a_two_axis_retest_is_not_a_one_axis_fix(tmp_path: Path) -> None:
    """The fix and its evidence name the same moved box, not one axis of it."""
    store = Store(tmp_path / "lab.sqlite3")
    arm = Box()
    record(store, _below(arm))
    moved = arm.with_(geometry="attention", params={"update.step_size": 0.1})
    assert (
        law_fix(
            store,
            "xor",
            [arm.to_dict()],
            moved=arm.with_(geometry="attention"),
            retests=[_scored(moved, 0.94)],
        )
        == 0
    )


def test_a_two_axis_move_closes_on_its_own_retest(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    arm = Box()
    record(store, _below(arm))
    moved = arm.with_(geometry="attention", substrate="analog")
    assert (
        law_fix(
            store,
            "xor",
            [arm.to_dict()],
            moved=moved,
            retests=[_scored(moved, 0.94)],
        )
        == 1
    )


def _refused(box: Box) -> Defect:
    return Defect(
        task="xor",
        box=box.to_dict(),
        cause="error",
        mechanism=(
            "sequence_credit_requires_recurrent_geometry: a sequence credit "
            "needs a recurrent geometry"
        ),
        probe="uv run comp triage --task xor",
        test="tests/unit/lab/test_an_illegal_box_is_quarantined.py",
    )


def test_a_law_fix_never_closes_a_rules_refusal(tmp_path: Path) -> None:
    """A refused box never trains, so a green row is not its evidence."""
    store = Store(tmp_path / "lab.sqlite3")
    arm = Box()
    record(store, _refused(arm))
    assert (
        law_fix(
            store,
            "xor",
            [arm.to_dict()],
            moved=arm.with_(geometry="attention"),
            retests=[_scored(arm.with_(geometry="attention"), 0.94)],
        )
        == 0
    )
    assert len(open_defects(store)) == 1


def test_a_green_retest_never_closes_a_rules_refusal(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    arm = Box()
    record(store, _refused(arm))
    assert (
        resolve_box(
            store, "xor", arm.to_dict(), test_passed=True, retests=[_scored(arm, 0.94)]
        )
        == 0
    )
    assert len(open_defects(store)) == 1
