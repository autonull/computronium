"""The scan needs no rebuild: a new ExperimentBatch appears in the next report.

Reports open ExperimentBatch files read-only and scan them directly, so
a batch added between two reports is in the second with no step between.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.measure.cli import main

if TYPE_CHECKING:
    from pathlib import Path

    from _pytest.capture import CaptureFixture


def _measure(results_dir: Path, batch: str, capsys: CaptureFixture[str]) -> None:
    assert (
        main([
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
            "--batch",
            batch,
            "--question",
            f"scan {batch}",
            "--remeasure",
        ])
        == 0
    )
    capsys.readouterr()


def _report_batches(
    results_dir: Path, capsys: CaptureFixture[str]
) -> dict[str, object]:
    assert (
        main([
            "report",
            "--format",
            "json",
            "--results-dir",
            str(results_dir),
            "--tasks",
            "xor",
        ])
        == 0
    )
    return json.loads(capsys.readouterr().out)


@pytest.mark.timeout(300)
def test_a_new_batch_changes_the_next_report_with_no_rebuild(
    tmp_path: Path, capsys: CaptureFixture[str]
) -> None:
    results_dir = tmp_path / "exp"
    _measure(results_dir, "scan-a", capsys)
    first = _report_batches(results_dir, capsys)
    assert len(first["batches"]) == 1  # type: ignore[arg-type]
    assert first["counts"]["results"] == 1  # type: ignore[index]

    _measure(results_dir, "scan-b", capsys)
    second = _report_batches(results_dir, capsys)
    assert len(second["batches"]) == 2  # type: ignore[arg-type]
    assert second["counts"]["results"] == 2  # type: ignore[index]
