"""A crash is a result row: a lost worker never takes the batch down.

A worker lost on its own reads ``crash``; one killed from outside under
load reads ``instrument``; one that spent its whole budget reads
``timeout`` — and the row lands in the ExperimentBatch file either way.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.experiment.schema.coordinate import Schedule
from computronium.measure.batch import ExperimentBatch
from computronium.measure.runner import Job, expired_row
from computronium.measure.systems import reference_system

if TYPE_CHECKING:
    from pathlib import Path


def _job(timeout_s: float = 600.0) -> Job:
    return Job(
        coordinate=reference_system("xor", device="cpu"),
        schedule=Schedule(
            fidelity="L1",
            seed=0,
            n_seeds=1,
            epochs=1,
            batch_limit=0,
            budget_id="L1_measure",
            task_id="xor",
            device="cpu",
        ),
        timeout_s=timeout_s,
    )


class _KilledError(Exception):
    """A worker exit carrying the signal that took it, as pebble reports."""

    def __init__(self, signal: int) -> None:
        super().__init__(f"worker died by signal {signal}")
        self.exitcode = -signal


def test_a_worker_lost_on_its_own_stays_a_crash() -> None:
    row = expired_row(_job(), elapsed_s=121.0, timeout_s=577.0, exc=_KilledError(11))

    assert row.status == "crash"
    assert row.cause is None
    assert row.key == _job().key


def test_a_worker_killed_from_outside_is_an_instrument_row() -> None:
    from computronium.experiment.schema.record import FailureCause

    row = expired_row(_job(), elapsed_s=121.0, timeout_s=577.0, exc=_KilledError(9))

    assert row.status == "error"
    assert row.cause == FailureCause.INSTRUMENT.value


def test_a_spent_budget_is_a_timeout_row() -> None:
    row = expired_row(_job(), elapsed_s=600.0, timeout_s=577.0, exc=_KilledError(11))

    assert row.status == "timeout"


@pytest.mark.timeout(180)
def test_a_timed_out_experiment_still_leaves_its_row(tmp_path: Path) -> None:
    from computronium.measure.runner import execute_jobs

    path = tmp_path / "b.sqlite3"
    header = {
        "kind": "explore",
        "seeds": [0],
        "epochs": 1,
        "fidelity": "L1",
        "max_results": 10,
        "declared": {"systems": []},
        "tasks": ["xor"],
        "question": "crash row",
        "proposed_by": "test",
    }
    batch = ExperimentBatch.create(path, header, version="v1")
    execute_jobs(batch, [_job(timeout_s=0.001)], workers=1)
    rows = batch.results()
    batch.close()

    assert len(rows) == 1
    assert rows[0].status == "timeout"
    assert rows[0].error is not None and "0.001" in rows[0].error
