"""A refusal spends no measurement: the parent writes the row, no worker runs.

The runner checks legality before the pool; an illegal xor coordinate lands
as a refused row with zero epochs and wall time, and no legal job is run.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.experiment.schema.coordinate import Schedule
from computronium.measure.batch import ExperimentBatch
from computronium.measure.runner import Job, execute_jobs
from computronium.measure.systems import every_option_systems, refusal_for

if TYPE_CHECKING:
    from pathlib import Path


def _refused_job() -> Job:
    coordinate = next(
        system
        for system in every_option_systems("xor")
        if refusal_for(system, "xor", device="cpu") is not None
    )
    return Job(
        coordinate=coordinate,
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
    )


@pytest.mark.timeout(300)
def test_refused_entries_cost_no_budget(tmp_path: Path) -> None:
    path = tmp_path / "b.sqlite3"
    header = {
        "kind": "explore",
        "seeds": [0],
        "epochs": 1,
        "fidelity": "L1",
        "max_results": 1,
        "declared": {"systems": []},
        "tasks": ["xor"],
        "question": "refusal row",
        "proposed_by": "test",
    }
    batch = ExperimentBatch.create(path, header, version="v1")
    written = execute_jobs(batch, [_refused_job()], workers=1)
    rows = batch.results()
    batch.close()

    assert len(written) == 1
    assert rows[0].status == "refused"
    assert rows[0].epochs_run == 0 and rows[0].walltime_s == 0.0
