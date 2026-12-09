"""Lock V4: a defect closes only when its lock and its retest both pass."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import round as round_module
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect, open_defects, record, resolve_box
from computronium.lab.round import Job, RoundPlan
from computronium.lab.space import AXES, Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path


def _defect() -> Defect:
    return Defect(
        task="xor",
        box=Box().to_dict(),
        cause="error",
        mechanism="the law raised on one_hot",
        probe="uv run comp probe --task xor",
        test="tests/unit/lab/test_rungs.py",
    )


def _retest(ok: bool) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(), task="xor", seed=0, epochs=1),
        status="ok" if ok else "error",
        metrics={"val_acc": 0.9} if ok else {},
        error=None if ok else "still broken",
    )


def test_a_fix_with_a_failed_retest_stays_open(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    record(store, _defect())
    assert (
        resolve_box(
            store, "xor", Box().to_dict(), test_passed=True, retests=[_retest(False)]
        )
        == 0
    )
    assert len(open_defects(store)) == 1


def test_a_fix_with_a_green_retest_closes(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    record(store, _defect())
    assert (
        resolve_box(
            store, "xor", Box().to_dict(), test_passed=True, retests=[_retest(True)]
        )
        == 1
    )
    assert open_defects(store) == []


def test_the_campaign_marks_a_fix_done_only_after_its_retest(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    plan = RoundPlan(
        lane="fix",
        tasks=("xor",),
        axes=AXES,
        seeds=(0,),
        jobs=(
            Job(
                kind="fix",
                task="xor",
                primitive="adam",
                test="lock-a",
                done_when="lock passes: lock-a",
            ),
        ),
        store=str(store.path),
        fix_class="I",
    )
    missed = round_module.run(
        plan,
        store,
        fix_runner=lambda _test: (True, "1 passed"),
        retest_runner=lambda _job: (False, "still broken"),
    )
    assert missed.jobs_done == ()
    assert missed.fix_results == (("adam", False, "still broken"),)
    passed = round_module.run(
        plan,
        store,
        fix_runner=lambda _test: (True, "1 passed"),
        retest_runner=lambda _job: (True, "green"),
    )
    assert passed.jobs_done == ("adam",)


def _below() -> Defect:
    return Defect(
        task="xor",
        box=Box().to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task xor",
        test="tests/unit/lab/test_triage.py::test_below_the_best_point_is_a_defect",
    )


def _scored(score: float, bar: float) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(), task="xor", seed=0, epochs=1),
        status="ok",
        metrics={"val_acc": score},
        ruler="val_acc",
        direction="maximize",
        bar=bar,
    )


def test_a_rerun_at_the_bar_is_not_a_fix(tmp_path: Path) -> None:
    """The same below-bar row is the same defect, not a green retest."""
    store = Store(tmp_path / "lab.sqlite3")
    record(store, _below())
    retest = _scored(0.6316, 0.6316)
    assert (
        resolve_box(store, "xor", Box().to_dict(), test_passed=True, retests=[retest])
        == 0
    )
    assert len(open_defects(store)) == 1


def test_a_rerun_that_clears_its_bar_closes(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    record(store, _below())
    retest = _scored(0.94, 0.6316)
    assert (
        resolve_box(store, "xor", Box().to_dict(), test_passed=True, retests=[retest])
        == 1
    )
    assert open_defects(store) == []
