"""A fix records its test outcome in the header, pass or fail.

The header is the only place test outcomes are recorded; a failed fix
attempt is still written as an ExperimentBatch, so the failure stays
visible, and ``fix`` exits nonzero.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import scan_batches
from computronium.measure.cli import main
from computronium.measure.systems import reference_system

if TYPE_CHECKING:
    from pathlib import Path


def _systems_file(tmp_path: Path) -> Path:
    path = tmp_path / "systems.json"
    path.write_text(
        json.dumps([reference_system("xor", device="cpu").to_dict()]), encoding="utf-8"
    )
    return path


def _fix_argv(tmp_path: Path, test_file: Path) -> list[str]:
    return [
        "fix",
        "--test",
        str(test_file),
        "--systems",
        str(_systems_file(tmp_path)),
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
        str(tmp_path / "exp"),
    ]


@pytest.mark.timeout(300)
def test_a_passing_fix_records_passed_true(tmp_path: Path) -> None:
    test_file = tmp_path / "test_probe_ok.py"
    test_file.write_text(
        "def test_probe() -> None:\n    assert True\n", encoding="utf-8"
    )

    assert main(_fix_argv(tmp_path, test_file)) == 0

    header = scan_batches(tmp_path / "exp")[0].header
    assert header["test"] == {"path": str(test_file), "passed": True}  # type: ignore[comparison-overlap]


@pytest.mark.timeout(300)
def test_a_failing_fix_records_passed_false_and_still_measures(tmp_path: Path) -> None:
    test_file = tmp_path / "test_probe_bad.py"
    test_file.write_text(
        "def test_probe() -> None:\n    assert False\n", encoding="utf-8"
    )

    assert main(_fix_argv(tmp_path, test_file)) == 1

    snapshots = scan_batches(tmp_path / "exp")
    assert len(snapshots) == 1
    assert snapshots[0].header["test"] == {"path": str(test_file), "passed": False}  # type: ignore[comparison-overlap]
    assert snapshots[0].results[0].status == "ok"
