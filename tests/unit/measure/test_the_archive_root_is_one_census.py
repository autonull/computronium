"""One archive root is one census, across its dated directories.

The archive is split by date, so a census command pointed at the root has to
read every day under it. Otherwise the coverage gate sees an empty population
and fails for the wrong reason.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.measure.batch import ExperimentBatch, Result, scan_batches
from computronium.measure.report import build_report

if TYPE_CHECKING:
    from pathlib import Path


def _write(path: Path, key: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = {
        "kind": "explore",
        "question": key,
        "tasks": ["xor"],
        "seeds": [0],
        "max_results": 1,
    }
    batch = ExperimentBatch.create(path, header, version="v1")
    batch.append(
        Result(
            key=key,
            system={},
            system_hash="h",
            task="xor",
            seed=0,
            status="ok",
            metric="val_acc",
            metrics={"val_acc": 1.0},
        )
    )
    batch.close()


def test_the_archive_root_reads_every_dated_directory(tmp_path: Path) -> None:
    _write(tmp_path / "2026-12-19" / "a.sqlite3", "a")
    _write(tmp_path / "2026-12-19-pass3" / "b.sqlite3", "b")

    assert sorted(snap.id for snap in scan_batches(tmp_path)) == ["a", "b"]
    report = build_report(scan_batches(tmp_path))
    assert len(report["batches"]) == 2  # type: ignore[arg-type]
