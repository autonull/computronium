"""W94: the layered tile compresses its input and trains one step.

The bounds lock in ``test_pilot_calibration.py`` proves the composed cell fits
its declared ceiling; this test proves the compressed cell reaches the trainer:
one step completes, the loss is finite, and the record carries one epoch and a
valid accuracy. The one-epoch/one-seed rung is the probe's measured cell, not
a fast tier test.

Measured 2026-11-28 on this host: the 150,000-box cell is 149,297 with a
784 -> 185 compression; the one-step run exits 0 in ~1.4 s once the CLI is
imported.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
import yaml

from computronium.experiment.evidence import RecordStore, StoreConfig
from computronium.experiment.surface import cli

REPO_ROOT = Path(__file__).resolve().parents[2]
CELL_SPEC = REPO_ROOT / "configs" / "tile_cell.yaml"

pytestmark = pytest.mark.timeout(120)


def test_a_one_step_tile_cell_fits_and_trains(tmp_path: Path) -> None:
    spec = yaml.safe_load(CELL_SPEC.read_text(encoding="utf-8"))
    spec["batch_limit"] = 1
    one_step = tmp_path / "tile_cell_one_step.yaml"
    one_step.write_text(yaml.safe_dump(spec), encoding="utf-8")

    store = tmp_path / "run.duckdb"
    assert (
        cli.main([
            "run",
            "--spec",
            str(one_step),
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
        records = reader.query_records(run_id=run_id)

    assert len(records) == 1
    payload = records[0].payload
    assert 0 < payload["param_count"] <= payload["param_budget"]
    assert math.isfinite(payload["loss"])
    assert payload["epochs_completed"] == 1
    assert 0.0 <= payload["accuracy"] <= 1.0
