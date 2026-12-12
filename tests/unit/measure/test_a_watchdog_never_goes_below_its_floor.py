"""The per-job watchdog floors at ``_MIN_TIMEOUT_S``.

A 0.3 s measured cell otherwise budgets 0.6 s, which cold workers miss on
first-job lazy initialisation and manufacture timeout rows on trials that
would have passed warm.
"""

from __future__ import annotations

from argparse import Namespace
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import Schedule
from computronium.measure.batch import ExperimentBatch, Result
from computronium.measure.cli import _FALLBACK_TIMEOUT_S, _MIN_TIMEOUT_S, _timeout_for
from computronium.measure.runner import Job
from computronium.measure.systems import reference_system

if TYPE_CHECKING:
    from pathlib import Path


def _job(seed: int = 0) -> Job:
    return Job(
        coordinate=reference_system("xor", device="cpu"),
        schedule=Schedule(
            fidelity="L1",
            seed=seed,
            n_seeds=1,
            epochs=1,
            batch_limit=0,
            budget_id="L1_measure",
            task_id="xor",
            device="cpu",
        ),
    )


def _header() -> dict[str, object]:
    return {
        "kind": "explore",
        "seeds": [0],
        "epochs": 1,
        "fidelity": "L1",
        "max_results": 10,
        "declared": {"systems": []},
        "tasks": ["xor"],
        "question": "watchdog floor",
        "proposed_by": "test",
    }


def test_a_watchdog_never_goes_below_its_floor(tmp_path: Path) -> None:
    job = _job()
    batch = ExperimentBatch.create(tmp_path / "b.sqlite3", _header(), version="v1")
    batch.append(
        Result(
            key=job.key,
            system={},
            system_hash="h1",
            task="xor",
            seed=0,
            status="ok",
            metric="val_acc",
            metrics={"val_acc": 0.75},
            walltime_s=0.3,
        )
    )
    batch.close()

    price = _timeout_for(Namespace(timeout_s=None), tmp_path)
    assert price(job) == _MIN_TIMEOUT_S
    assert price(_job(seed=1)) == _FALLBACK_TIMEOUT_S
