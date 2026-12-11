"""A cheap task is measured briefly and reported, in the frozen ranges.

The reference system on xor at one epoch: the frozen lab store's
empty-box rows read val_acc in [0.465, 1.000] (29 rows, 1 epoch), and a
measure row carries the metric, its pass mark, the curve and the time.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import Result, scan_batches
from computronium.measure.cli import main
from computronium.measure.report import counts, render_counts
from computronium.measure.runner import starts_up
from computronium.measure.systems import reference_system

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.timeout(300)
def test_xor_reference_is_measured_and_counted(tmp_path: Path) -> None:
    results_dir = tmp_path / "exp"
    rc = main([
        "measure",
        "--task",
        "xor",
        "--seeds",
        "2",
        "--epochs",
        "1",
        "--workers",
        "1",
        "--device",
        "cpu",
        "--results-dir",
        str(results_dir),
        "--question",
        "cheap task",
    ])

    assert rc == 0
    snapshots = scan_batches(results_dir)
    assert len(snapshots) == 1
    rows = snapshots[0].results
    assert len(rows) == 2
    for row in rows:
        assert row.status == "ok"
        assert row.metric == "val_acc"
        assert row.bar is not None
        score = row.score()
        assert score is not None and 0.4 <= score <= 1.0
        assert row.epochs_run == 1
        assert len(row.curve) == 1
        assert "train_loss" in row.curve[0]
        assert row.param_count > 0
        assert row.walltime_s > 0

    data = counts(snapshots)
    assert data["by_status"] == {"ok": 2}  # type: ignore[comparison-overlap]
    assert "| ok | 2 |" in render_counts(data)


def _fabricated(*, clears: bool) -> Result:
    return Result(
        key="k",
        system={},
        system_hash="h",
        task="xor",
        seed=0,
        status="ok",
        metric="val_acc",
        direction="maximize",
        bar=0.5,
        metrics={"val_acc": 0.9 if clears else 0.5, "train_loss": 0.3},
        curve=({"train_loss": 0.9}, {"train_loss": 0.3}),
        epochs_run=2,
        param_count=10,
    )


def test_the_starts_up_check_reads_its_curve_and_bar() -> None:
    coordinate = reference_system("xor", device="cpu")

    ok, failures = starts_up(_fabricated(clears=True), coordinate)
    assert ok and failures == ()

    ok, failures = starts_up(_fabricated(clears=False), coordinate)
    assert not ok
    assert any("above chance" in failure for failure in failures)
