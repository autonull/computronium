"""Regression rows carry a loss signal, never a hollow accuracy (TODO136 F8).

Measured 2026-12-12: every ok row on diabetes/lorenz_state/
pendulum_state/synthetic_forecast carried ``val_acc = 0.0`` (112/112 on
diabetes) beside the real primary metric ``val_loss`` — priced and
classified measured, but any reader of the accuracy column saw no
quality signal. The lock:

1. a regression cell's metrics omit ``val_acc`` entirely (the tabular
   ``evaluate()`` already omitted its ``accuracy`` the same way);
2. coverage counts only scored ok rows toward measured/thin;
3. best-per-task names the minimum-loss system on a regression task.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from computronium.measure.batch import BatchSnapshot, Result
from computronium.measure.report import _best_per_task, _classify


def _row(
    *,
    seed: int,
    status: str = "ok",
    metrics: dict[str, float] | None = None,
    system_hash: str = "h",
) -> Result:
    return Result(
        key=f"k{seed}-{system_hash}",
        system={},
        system_hash=system_hash,
        task="diabetes",
        seed=seed,
        status=status,
        metric="val_loss",
        direction="minimize",
        bar=1.0,
        metrics=metrics or {},
    )


@pytest.mark.timeout(300)
def test_regression_cell_metrics_omit_val_acc() -> None:
    from computronium.experiment.kernel.evaluate import evaluate_cell
    from computronium.experiment.schema.coordinate import Schedule
    from computronium.measure.systems import reference_system

    evaluation = evaluate_cell(
        reference_system("diabetes", device="cpu"),
        Schedule(
            fidelity="L0",
            seed=0,
            n_seeds=1,
            epochs=1,
            batch_limit=2,
            budget_id="f8_lock",
            task_id="diabetes",
            batch_size=32,
            device="cpu",
            deterministic=True,
        ),
    )
    assert "val_acc" not in evaluation.metrics
    assert evaluation.metrics["val_loss"] == evaluation.metrics["val_loss"]


def test_coverage_counts_only_scored_rows() -> None:
    scored = [
        _row(seed=0, metrics={"val_loss": 0.9}),
        _row(seed=1, metrics={"val_loss": 0.8}),
    ]
    assert _classify(scored)[0] == "measured"

    hollow = [
        _row(seed=0, metrics={"val_acc": 0.0}),
        _row(seed=1, metrics={"val_acc": 0.0}),
    ]
    assert _classify(hollow)[0] == "unattributed"

    mixed = [*scored, _row(seed=2, metrics={"val_acc": 0.0})]
    classification, _, seeds, _ = _classify(mixed)
    assert classification == "measured"
    assert seeds == frozenset({0, 1})


def test_best_per_task_names_minimum_loss_system() -> None:
    snap = BatchSnapshot(
        id="batch-1",
        path=Path("unused.sqlite3"),
        header={},
        version="test",
        created="2026-12-12T00:00:00+00:00",
        results=(
            _row(
                seed=0, metrics={"val_loss": 0.9, "val_acc": 0.0}, system_hash="worse"
            ),
            _row(
                seed=0, metrics={"val_loss": 0.4, "val_acc": 0.0}, system_hash="better"
            ),
        ),
    )
    best = _best_per_task([snap])
    assert best["diabetes"]["system_hash"] == "better"
    assert best["diabetes"]["metric"] == "val_loss"
    assert best["diabetes"]["value"] == 0.4
