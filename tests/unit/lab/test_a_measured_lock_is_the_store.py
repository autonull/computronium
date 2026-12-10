"""Lock R4: a measured row's lock is the store, not a test file.

The defect's condition is the cell the store holds: the box's latest row
clears its own bar or the defect stands. A classifier's unit test passes for
every box, so it can never hold one; naming it refused 81 open rows before
the lane spent a cell (measured 2026-12-10).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import fix
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect, open_defects, record
from computronium.lab.space import Box
from computronium.lab.store import Store
from computronium.lab.triage import triage

if TYPE_CHECKING:
    from pathlib import Path

BAR = 0.5


def _cell(score: float) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(), task="xor", seed=0, epochs=1),
        status="ok",
        metrics={"val_acc": score},
        ruler="val_acc",
        direction="maximize",
        bar=BAR,
    )


def _defect() -> Defect:
    return Defect(
        task="xor",
        box=Box().to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task xor",
    )


def _probe(store: Store, score: float):
    def runner(_command: str) -> tuple[bool, str]:
        store.append(_cell(score))
        return True, "measured"

    return runner


def test_the_store_judges_a_measured_row(tmp_path: Path) -> None:
    """A below-bar row fails its lock; a clearing row passes it."""
    store = Store(tmp_path / "lab.sqlite3")
    defect = _defect()
    record(store, defect)
    store.append(_cell(0.2))
    assert fix.verdict(store, defect)[0] is False
    store.append(_cell(0.9))
    ok, detail = fix.verdict(store, defect)
    assert ok
    assert "0.9000" in detail
    assert "0.5000" in detail


def test_a_measured_row_names_no_test() -> None:
    """The classifier's unit test is not the arm's lock."""
    assert _defect().test == ""
    assert triage(_cell(0.2), rung=2).test is None


def test_a_clearing_probe_closes_without_a_test_file(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    defect = _defect()
    record(store, defect)
    store.append(_cell(0.2))
    outcome = fix.run(defect, store, probe_runner=_probe(store, 0.9))
    assert outcome.closed
    assert "0.2000" in outcome.reason
    assert open_defects(store) == []


def test_a_probe_at_the_same_value_leaves_the_row_open(tmp_path: Path) -> None:
    """V9: a rerun that reads the same value is not the mechanism's fix."""
    store = Store(tmp_path / "lab.sqlite3")
    defect = _defect()
    record(store, defect)
    store.append(_cell(0.2))
    outcome = fix.run(defect, store, probe_runner=_probe(store, 0.2))
    assert not outcome.closed
    assert not outcome.moved
    assert len(open_defects(store)) == 1


def test_an_unnamed_lock_refuses_by_name() -> None:
    """An empty lock never means the whole suite; it names the store."""
    ok, detail = fix.lock("")
    assert not ok
    assert "the store" in detail
