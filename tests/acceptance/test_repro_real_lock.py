"""W88: ``comp repro`` runs a real replay on this host and it passes.

The comparison logic is locked against a fake subprocess in
``test_surface_cli_repro_lock.py``; that arm proves the reporter, not the
claim that a run reproduces. This test runs the same one-cell declaration
through ``comp run`` and then through ``comp repro`` with no monkeypatched
runner: the replay's own subprocess re-executes the spec and the comparison
reads its records. Docker is out of scope (TODO108 D7), so the host path is
the one under test.

The shifted-measurement arm stays in the property lock: it fails the same
comparison without paying for a second training run.

Measured 24 s on this host: the replay's dry run and real run are each a
fresh CLI process. It lives in the serial acceptance tier for that reason,
never in the fast tier.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from computronium.experiment.evidence import RecordStore, StoreConfig
from computronium.experiment.surface import cli

REPO_ROOT = Path(__file__).resolve().parents[2]
CELL_SPEC = REPO_ROOT / "configs" / "readiness_cell.yaml"

pytestmark = pytest.mark.timeout(120)


def test_a_real_replay_reproduces_the_cell(tmp_path: Path) -> None:
    store = tmp_path / "run.duckdb"
    assert (
        cli.main([
            "run",
            "--spec",
            str(CELL_SPEC),
            "--store",
            str(store),
            "--device",
            "cpu",
            "--max-workers",
            "1",
        ])
        == 0
    )
    with RecordStore(StoreConfig(path=store, read_only=True)) as reader:
        run_id = reader.latest_run_id()
        assert [r.measurement_key for r in reader.query_records(run_id=run_id)]

    output = tmp_path / "repro.json"
    assert (
        cli.main([
            "repro",
            "--store",
            str(store),
            "--run-id",
            str(run_id),
            "--device",
            "cpu",
            "--format",
            "json",
            "--output",
            str(output),
        ])
        == 0
    )

    result = json.loads(output.read_text(encoding="utf-8"))

    assert result["passed"] is True
    assert result["cells_compared"] == 1
    assert result["mismatches"] == []
