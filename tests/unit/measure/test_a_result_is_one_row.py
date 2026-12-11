"""A result is one row: at most one successful row per experiment key.

Measuring twice (a resume) adds only the missing results; a failure may
retry as a further attempt inside the same code version.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import ExperimentBatch, Result
from computronium.measure.cli import main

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
        "question": "one row",
        "proposed_by": "test",
    }


def _row(status: str = "ok") -> Result:
    return Result(
        key="k1",
        system={},
        system_hash="h1",
        task="xor",
        seed=0,
        status=status,
        metric="val_acc",
        metrics={"val_acc": 0.75} if status == "ok" else {},
        error=None if status == "ok" else "boom",
    )


def test_a_second_successful_row_for_one_key_is_skipped(tmp_path: Path) -> None:
    batch = ExperimentBatch.create(tmp_path / "b.sqlite3", _header(), version="v1")
    assert batch.append(_row()) == 0
    assert batch.append(_row()) is None
    rows = batch.results()
    batch.close()
    assert len(rows) == 1
    assert rows[0].status == "ok"


def test_a_failure_retries_as_a_new_attempt(tmp_path: Path) -> None:
    batch = ExperimentBatch.create(tmp_path / "b.sqlite3", _header(), version="v1")
    assert batch.append(_row("error")) == 0
    assert batch.append(_row()) == 1
    rows = batch.results()
    batch.close()
    assert [row.attempt for row in rows] == [0, 1]
    assert [row.status for row in rows] == ["error", "ok"]


@pytest.mark.timeout(300)
def test_measuring_twice_gives_one_successful_row(tmp_path: Path) -> None:
    results_dir = tmp_path / "exp"
    argv = [
        "measure",
        "--task",
        "xor",
        "--seeds",
        "1",
        "--epochs",
        "1",
        "--workers",
        "1",
        "--device",
        "cpu",
        "--results-dir",
        str(results_dir),
        "--question",
        "resume",
    ]
    assert main(argv) == 0
    batches = list(results_dir.glob("*.sqlite3"))
    assert len(batches) == 1

    assert main([*argv, "--batch", batches[0].stem]) == 0

    from computronium.measure.batch import scan_batches

    snapshots = scan_batches(results_dir)
    assert len(snapshots) == 1
    assert len(snapshots[0].results) == 1
    assert snapshots[0].results[0].status == "ok"
