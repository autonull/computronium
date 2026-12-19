"""A stored success at the same code version is reused, not re-run.

Measure reads the live store before enqueueing and skips every job whose
measurement key already has an ``ok`` row under the current version. A row
from another version is not evidence for this one, so it never matches.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import (
    ExperimentBatch,
    Result,
    scan_batches,
    stored_ok_keys,
)
from computronium.measure.cli import main
from computronium.measure.systems import reference_system

if TYPE_CHECKING:
    from pathlib import Path


def _row(key: str, status: str) -> Result:
    return Result(
        key=key,
        system={},
        system_hash="h",
        task="xor",
        seed=0,
        status=status,
        metric="val_acc",
        metrics={"val_acc": 1.0} if status == "ok" else {},
    )


def _write(path: Path, version: str, keys: list[tuple[str, str]]) -> None:
    header = {
        "kind": "explore",
        "question": "reuse",
        "tasks": ["xor"],
        "seeds": [0],
        "max_results": max(1, len(keys)),
    }
    batch = ExperimentBatch.create(path, header, version=version)
    for key, status in keys:
        batch.append(_row(key, status))
    batch.close()


def test_stored_ok_keys_are_read_at_one_version(tmp_path: Path) -> None:
    _write(tmp_path / "old.sqlite3", "v1", [("kept", "ok"), ("errored", "error")])
    _write(tmp_path / "new.sqlite3", "v2", [("other", "ok")])

    assert stored_ok_keys(scan_batches(tmp_path), "v1") == {"kept"}
    assert stored_ok_keys(scan_batches(tmp_path), "v2") == {"other"}
    assert stored_ok_keys(scan_batches(tmp_path)) == {"kept", "other"}


@pytest.mark.timeout(300)
def test_the_measure_command_does_not_run_a_stored_cell_twice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results_dir = tmp_path / "exp"
    systems = tmp_path / "systems.json"
    systems.write_text(
        json.dumps([reference_system("xor", device="cpu").to_dict()]),
        encoding="utf-8",
    )
    argv = [
        "measure",
        "--task",
        "xor",
        "--systems",
        str(systems),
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
    ]

    assert main(argv) == 0
    first = scan_batches(results_dir)
    assert len(first) == 1
    assert len(first[0].results) == 1
    capsys.readouterr()

    assert main(argv) == 0
    assert "reused" in capsys.readouterr().out
    assert len(scan_batches(results_dir)) == 1
