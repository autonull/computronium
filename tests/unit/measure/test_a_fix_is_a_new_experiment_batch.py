"""A fix is a new ExperimentBatch: the test and the probes, together.

``fix`` runs the named test plus the given systems into a fresh
ExperimentBatch and exits 0 only when both pass.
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


@pytest.mark.timeout(300)
def test_a_fix_writes_a_new_batch_and_exits_zero(tmp_path: Path) -> None:
    test_file = tmp_path / "test_probe_ok.py"
    test_file.write_text(
        "def test_probe() -> None:\n    assert True\n", encoding="utf-8"
    )
    results_dir = tmp_path / "exp"

    rc = main([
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
        str(results_dir),
    ])

    assert rc == 0
    snapshots = scan_batches(results_dir)
    assert len(snapshots) == 1
    assert snapshots[0].results[0].status == "ok"
