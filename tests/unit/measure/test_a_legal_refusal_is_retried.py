"""Lock: a refused row settles a key only while the refusal still applies.

The fast-weight dynamics rule was removed; a legal pair holding only a
refused row must be retried, while an ``ok`` key and a current illegal
refusal stay settled. The pool is replaced here so the lock tests the
parent's decisions, not a training run.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Self

import pytest

from computronium.experiment.schema.coordinate import Coordinate, Schedule
from computronium.measure import runner
from computronium.measure.batch import ExperimentBatch, Result
from computronium.measure.report import _classify
from computronium.measure.runner import Job, execute_jobs
from computronium.measure.systems import every_option_systems, refusal_for

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from pathlib import Path


_STALE_CAUSE = "void constraint: dynamics_plasticity_compatibility"


def _schedule(task: str) -> Schedule:
    return Schedule(
        fidelity="L1",
        seed=0,
        n_seeds=1,
        epochs=1,
        batch_limit=0,
        budget_id="L1_measure",
        task_id=task,
        device="cpu",
    )


def _job(coordinate: Coordinate, task: str) -> Job:
    return Job(coordinate=coordinate, schedule=_schedule(task))


def _batch(path: Path, task: str) -> ExperimentBatch:
    header: dict[str, object] = {
        "question": "legal refusal retry",
        "proposed_by": "test",
        "kind": "explore",
        "declared": {"systems": []},
        "tasks": [task],
        "seeds": [0],
        "epochs": 1,
        "fidelity": "L1",
        "max_results": 4,
    }
    return ExperimentBatch.create(path, header, version="v1")


def _row(job: Job, status: str, cause: str | None = None) -> Result:
    return Result(
        key=job.key,
        system=job.coordinate.to_dict(),
        system_hash=job.coordinate.cell_key(),
        task=job.schedule.task_id,
        seed=job.schedule.seed,
        status=status,
        cause=cause,
        error=cause,
        metric="val_acc",
        metrics={"val_acc": 1.0} if status == "ok" else {},
        epochs_run=1 if status == "ok" else 0,
        conditions=dict(job.schedule.to_dict()),
    )


def _legal_fast_weight(task: str) -> Coordinate:
    coordinate = next(
        system
        for system in every_option_systems(task, device="cpu")
        if system.plasticity == "fast_weights"
    )
    assert refusal_for(coordinate, task, device="cpu") is None
    return coordinate


@pytest.fixture
def fake_pool(monkeypatch: pytest.MonkeyPatch) -> list[Job]:
    seen: list[Job] = []

    class _Pool:
        def __init__(self, workers: int = 1, **_: object) -> None:
            self.workers = workers

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def map(self, jobs: Iterable[Job]) -> Iterator[Result]:
            items = list(jobs)
            seen.extend(items)
            for job in items:
                yield _row(job, "ok")

    monkeypatch.setattr(runner, "Pool", _Pool)
    return seen


def test_a_stale_refusal_does_not_outrank_a_newer_error() -> None:
    task = "iris"
    job = _job(_legal_fast_weight(task), task)
    refused = _row(job, "refused", _STALE_CAUSE)
    error = _row(job, "error", "runtime_error")
    stale_error = _row(job, "error", "illegal")

    classification, cause, seeds, message = _classify([refused, error], legal=True)
    assert classification == "unattributed"
    assert cause == "runtime_error"
    assert seeds == frozenset()
    assert message == "runtime_error"
    assert _classify([refused, stale_error], legal=True)[0] == "unattributed"
    assert _classify([refused], legal=True)[0] == "refused"
    assert _classify([refused, error], legal=False)[0] == "refused"
    assert _classify([refused, stale_error], legal=False)[0] == "refused"


def test_a_stale_refusal_of_a_legal_pair_is_retried(
    tmp_path: Path, fake_pool: list[Job]
) -> None:
    task = "iris"
    job = _job(_legal_fast_weight(task), task)
    batch = _batch(tmp_path / "b.sqlite3", task)
    batch.append(_row(job, "refused", _STALE_CAUSE))
    written = execute_jobs(batch, [job], workers=1)
    rows = batch.results()
    batch.close()

    assert fake_pool == [job]
    assert [row.status for row in written] == ["ok"]
    assert [row.status for row in rows] == ["refused", "ok"]


def test_an_ok_key_is_not_run_again(tmp_path: Path, fake_pool: list[Job]) -> None:
    task = "iris"
    job = _job(_legal_fast_weight(task), task)
    batch = _batch(tmp_path / "b.sqlite3", task)
    batch.append(_row(job, "ok"))
    written = execute_jobs(batch, [job], workers=1)
    batch.close()

    assert written == []
    assert fake_pool == []


def test_a_current_illegal_refusal_is_not_rewritten(
    tmp_path: Path, fake_pool: list[Job]
) -> None:
    task = "xor"
    coordinate = next(
        system
        for system in every_option_systems(task, device="cpu")
        if refusal_for(system, task, device="cpu") is not None
    )
    job = _job(coordinate, task)
    batch = _batch(tmp_path / "b.sqlite3", task)
    first = execute_jobs(batch, [job], workers=1)
    second = execute_jobs(batch, [job], workers=1)
    rows = batch.results()
    batch.close()

    assert [row.status for row in first] == ["refused"]
    assert second == []
    assert [row.status for row in rows] == ["refused"]
    assert fake_pool == []
