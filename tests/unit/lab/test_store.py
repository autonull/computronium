"""The lab's store: a rerun measures only what is missing."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path


def _spec(seed: int = 1) -> CellSpec:
    return CellSpec(box=Box(), task="xor", seed=seed, epochs=1, threads=1)


def test_a_new_store_has_every_declaration_pending(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    assert store.pending([_spec()]) == [_spec()]


def test_a_measured_row_is_skipped_on_the_next_run(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    spec = _spec()
    store.append(CellResult(spec=spec, status="ok", metrics={"val_acc": 0.5}))
    assert store.pending([spec]) == []
    rows = store.results(task="xor")
    assert len(rows) == 1
    assert rows[0].score("val_acc") == 0.5
    assert rows[0].spec.key() == spec.key()


def test_the_census_keeps_a_failed_row(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    spec = _spec(2)
    store.append(CellResult(spec=spec, status="timeout", error="no result"))
    rows = store.results(task="xor")
    assert rows[0].status == "timeout"
    assert store.pending([spec]) == []
