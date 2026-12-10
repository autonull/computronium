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
from computronium.lab.defects import (
    Defect,
    all_defects,
    open_defects,
    record,
    rule_of,
)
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


RULE = "sequence_credit_requires_recurrent_geometry"


def _illegal() -> Defect:
    return Defect(
        task="xor",
        box=Box(credit="eligibility_prop").to_dict(),
        cause="error",
        mechanism=RULE,
        probe="uv run comp triage --task xor",
        test="tests/unit/lab/test_an_illegal_box_is_quarantined.py",
    )


def _refusal(box: Box) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="xor", seed=0, epochs=1),
        status="error",
        error=f"{RULE}: a time-major credit reads (time, batch, input)",
    )


def test_an_illegal_box_closes_on_a_fresh_refusal(tmp_path: Path) -> None:
    """A rule's refusal closes its quarantine; a green row never can."""
    store = Store(tmp_path / "lab.sqlite3")
    defect = _illegal()
    record(store, defect)
    outcome = fix.quarantine(
        defect,
        store,
        rule=RULE,
        lock_runner=lambda _test: (True, "1 passed"),
        retest=lambda: _refusal(Box(credit="eligibility_prop")),
    )
    assert outcome.closed
    assert open_defects(store) == []


def test_a_quarantine_without_a_refusal_stays_open(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    defect = _illegal()
    record(store, defect)
    outcome = fix.quarantine(
        defect,
        store,
        rule=RULE,
        lock_runner=lambda _test: (True, "1 passed"),
        retest=lambda: None,
    )
    assert not outcome.closed
    assert "no fresh refusal" in outcome.reason
    assert len(open_defects(store)) == 1


def test_a_quarantine_whose_lock_fails_closes_nothing(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    defect = _illegal()
    record(store, defect)
    outcome = fix.quarantine(
        defect,
        store,
        rule=RULE,
        lock_runner=lambda _test: (False, "1 failed"),
        retest=lambda: _refusal(Box(credit="eligibility_prop")),
    )
    assert not outcome.closed
    assert "lock failed" in outcome.reason
    assert len(open_defects(store)) == 1


def test_a_rule_breaking_box_names_its_rule_without_a_rule_message() -> None:
    """A builder's message is not the rule; the box's own axes name it."""
    from computronium.experiment.kernel.search_space import GEOMETRY_TASK_RULE

    defect = Defect(
        task="cifar10",
        box=Box(geometry="graph").to_dict(),
        cause="error",
        mechanism="graph topology requires edge_index: list[list[int]]",
        probe="uv run comp probe --task cifar10",
        test="tests/unit/lab/test_an_illegal_box_is_quarantined.py",
    )
    assert rule_of(defect) == GEOMETRY_TASK_RULE
