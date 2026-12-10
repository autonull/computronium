"""Lock R2: a defect closes only on a failing lock and a cell that moves.

The lane's three refusals are the test: a lock that already passes names no
mechanism, a lock that passes twice beside an unmoved cell is V9's false
close, and only a lock that failed then passed beside a moved value closes
the defect with both values in its row.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import fix
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect, all_defects, record
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path


def _defect() -> Defect:
    return Defect(
        task="xor",
        box=Box().to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task xor",
        test="tests/unit/lab/test_triage.py",
    )


def _cell(score: float) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(), task="xor", seed=0, epochs=1),
        status="ok",
        metrics={"val_acc": score},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _scripted(*results: bool):
    """A runner that returns the scripted verdicts in order, then the last."""
    calls = iter(results)

    def runner(_test: str) -> tuple[bool, str]:
        ok = next(calls, results[-1])
        return ok, "passed" if ok else "failed"

    return runner


def _probe(store: Store, score: float):
    def runner(_command: str) -> tuple[bool, str]:
        store.append(_cell(score))
        return True, "measured"

    return runner


def test_a_lock_that_passes_before_the_fix_closes_nothing(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    defect = _defect()
    record(store, defect)
    store.append(_cell(0.5))
    outcome = fix.run(
        defect,
        store,
        lock_runner=_scripted(True, True),
        probe_runner=_probe(store, 0.9),
    )
    assert not outcome.closed
    assert "failing test" in outcome.reason
    assert len(all_defects(store)[0].evidence or "") == 0


def test_a_lock_that_passes_beside_an_unmoved_cell_is_no_fix(
    tmp_path: Path,
) -> None:
    """V9's false close: both locks passed, the cell read the same value."""
    store = Store(tmp_path / "lab.sqlite3")
    defect = _defect()
    record(store, defect)
    store.append(_cell(0.5))
    outcome = fix.run(
        defect,
        store,
        lock_runner=_scripted(False, True),
        probe_runner=_probe(store, 0.5),
    )
    assert not outcome.moved
    assert not outcome.closed
    assert "did not move" in outcome.reason


def test_a_moved_cell_under_a_passing_retest_closes(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    defect = _defect()
    record(store, defect)
    store.append(_cell(0.5))
    outcome = fix.run(
        defect,
        store,
        lock_runner=_scripted(False, True),
        probe_runner=_probe(store, 0.9),
    )
    assert outcome.closed
    assert outcome.moved
    stored = all_defects(store)[0]
    assert stored.status == "resolved"
    assert "0.5000" in (stored.evidence or "")
    assert "0.9000" in (stored.evidence or "")


def test_a_probe_that_cannot_run_is_a_refusal() -> None:
    """A malformed or missing probe names its refusal; the lane never crashes."""
    assert fix.probe("") == (False, "the probe is empty")
    ok, detail = fix.probe("'unbalanced")
    assert not ok
    assert "not a command" in detail
    ok, detail = fix.probe("no-such-probe-xyz")
    assert not ok
    assert "did not run" in detail


def test_a_missing_probe_leaves_the_defect_open(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    defect = _defect()
    record(store, defect)
    store.append(_cell(0.5))
    outcome = fix.run(
        defect,
        store,
        lock_runner=_scripted(False, True),
        probe_runner=lambda _command: (False, "the probe did not run: no binary"),
    )
    assert not outcome.closed
    assert "did not run" in outcome.reason
    assert all_defects(store)[0].status == "open"
