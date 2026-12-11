"""The model: one ExperimentBatch file holds exactly two tables.

The header row is written once at creation and never updated; result
rows are append-only beneath it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.measure.batch import ExperimentBatch, Result, scan_batch, tables_in

if TYPE_CHECKING:
    from pathlib import Path


def _header() -> dict[str, object]:
    return {
        "kind": "explore",
        "seeds": [0],
        "epochs": 1,
        "fidelity": "L1",
        "max_results": 10,
        "declared": {"systems": []},
        "tasks": ["xor"],
        "question": "two tables",
        "proposed_by": "test",
    }


def _row() -> Result:
    return Result(
        key="k1",
        system={},
        system_hash="h1",
        task="xor",
        seed=0,
        status="ok",
        metric="val_acc",
        metrics={"val_acc": 0.75},
    )


def test_an_experiment_batch_file_has_two_tables(tmp_path: Path) -> None:
    path = tmp_path / "batch.sqlite3"
    batch = ExperimentBatch.create(path, _header(), version="v1")
    batch.append(_row())
    batch.close()

    assert tables_in(path) == {"experiment_batches", "results"}


def test_the_header_is_written_once_and_never_updated(tmp_path: Path) -> None:
    path = tmp_path / "batch.sqlite3"
    batch = ExperimentBatch.create(path, _header(), version="v1")
    before = scan_batch(path).header
    batch.append(_row())
    batch.close()

    after = scan_batch(path).header
    assert after == before == _header()
    assert len(scan_batch(path).results) == 1
