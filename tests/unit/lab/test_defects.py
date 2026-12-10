"""The defect ledger: a named mechanism, a probe and a green re-run."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import (
    Defect,
    open_defects,
    record,
    reopen,
    resolve_box,
)
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def _defect() -> Defect:
    return Defect(
        task="xor",
        box=Box().to_dict(),
        cause="error",
        mechanism="the law raised on one_hot",
        probe="uv run comp probe --task xor",
        test="tests/unit/lab/test_rungs.py::test_a_zero_update_is_a_defect",
    )


def test_the_ledger_lists_every_task_unless_one_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command's step 0 reads the ledger, not the config's default task."""
    from computronium.lab.cli import main

    store = Store(tmp_path / "lab.sqlite3")
    record(store, _defect())
    record(
        store,
        Defect(
            task="breast_cancer",
            box=Box().to_dict(),
            cause="ok",
            mechanism="the law's best declared point on this task",
            probe="uv run comp ladder --task breast_cancer",
            test="tests/unit/lab/test_triage.py",
        ),
    )
    assert main(["defects", "--store", str(store.path)]) == 0
    out = capsys.readouterr().out
    assert "xor" in out
    assert "breast_cancer" in out
    assert main(["defects", "--store", str(store.path), "--task", "xor"]) == 0
    assert "breast_cancer" not in capsys.readouterr().out


def test_a_defect_is_recorded_once_and_listed(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    record(store, _defect())
    record(store, _defect())
    listed = open_defects(store)
    assert len(listed) == 1
    assert listed[0].mechanism == "the law raised on one_hot"


def test_a_green_rerun_with_its_lock_resolves_the_defect(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    record(store, _defect())
    spec = CellSpec(box=Box(), task="xor", seed=1, epochs=1, threads=1)
    retest = CellResult(spec=spec, status="ok", metrics={"val_acc": 0.9})
    store.append(retest)
    closed = resolve_box(
        store, "xor", Box().to_dict(), test_passed=True, retests=[retest]
    )
    assert closed == 1
    assert open_defects(store) == []


def test_a_failed_rerun_does_not_resolve(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    record(store, _defect())
    spec = CellSpec(box=Box(), task="xor", seed=1, epochs=1, threads=1)
    retest = CellResult(spec=spec, status="error", error="still broken")
    assert (
        resolve_box(store, "xor", Box().to_dict(), test_passed=True, retests=[retest])
        == 0
    )
    assert len(open_defects(store)) == 1


def test_a_passing_lock_without_a_green_retest_does_not_resolve(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    record(store, _defect())
    spec = CellSpec(box=Box(), task="xor", seed=1, epochs=1, threads=1)
    retest = CellResult(spec=spec, status="error", error="still broken")
    assert (
        resolve_box(store, "xor", Box().to_dict(), test_passed=False, retests=[retest])
        == 0
    )
    assert len(open_defects(store)) == 1


def test_a_false_close_is_reopened(tmp_path: Path) -> None:
    """An audit reopens the ledger row whose retest did not move the cell."""
    store = Store(tmp_path / "lab.sqlite3")
    key = record(store, _defect())
    spec = CellSpec(box=Box(), task="xor", seed=1, epochs=1, threads=1)
    retest = CellResult(spec=spec, status="ok", metrics={"val_acc": 0.9})
    resolve_box(store, "xor", Box().to_dict(), test_passed=True, retests=[retest])
    assert open_defects(store) == []

    assert reopen(store, key, "the retest sat at its bar")
    assert [defect.key for defect in open_defects(store)] == [key]
    assert not reopen(store, key, "already open")
