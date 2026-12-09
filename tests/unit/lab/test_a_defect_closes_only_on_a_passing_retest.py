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
            store, "xor", Box().to_dict(), test_passed=True, retest=_retest(False)
        )
        == 0
    )
    assert len(open_defects(store)) == 1


def test_a_fix_with_a_green_retest_closes(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    record(store, _defect())
    assert (
        resolve_box(
            store, "xor", Box().to_dict(), test_passed=True, retest=_retest(True)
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
