"""The backfill writes the identity a re-run needs (TODO119 T2).

A log carries a record and not the ``RunSpec`` ``comp repro`` needs; a store
written before the spec was persisted carries the record and no declaration.
The backfill rebuilds the declaration from the record's own identity and writes
the record the logs hold; this lock asserts both, and that a copy the store
already holds is not written twice.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.experiment.evidence.backfill import backfill_status, backfill_store
from computronium.experiment.evidence.store import RecordStore, StoreConfig
from computronium.experiment.schema import (
    Coordinate,
    DataOrigin,
    FailureCause,
    GateVerdict,
    Maturity,
    Provenance,
    Record,
    ReproducibilityClass,
    RunSpec,
    Schedule,
    Severity,
    Status,
    seed_all_registries,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def _registries() -> None:
    seed_all_registries()


def _record(params: dict | None = None, run_id: str = "backfill-lock") -> Record:
    return Record.create(
        run_id=run_id,
        coordinate=Coordinate(
            substrate="digital",
            geometry="feedforward",
            dynamics="instantaneous",
            plasticity="null",
            credit="gradient",
            update="euclidean",
            params={} if params is None else dict(params),
        ),
        schedule=Schedule(
            fidelity="L0",
            seed=0,
            n_seeds=1,
            epochs=1,
            batch_limit=1,
            budget_id="backfill-lock",
            task_id="mnist",
            param_budget=10_000,
        ),
        provenance=Provenance(
            env={"lock": "backfill"},
            dataset="mnist",
            dataset_version="1.0",
            code_sha="lock",
            policy="lock",
            links={"run_id": run_id},
            data_origin=DataOrigin.EXPLORATION,
        ),
        status=Status(
            gate_verdict=GateVerdict.PENDING,
            defect="",
            cause=FailureCause.UNKNOWN,
            severity=Severity.LOW,
            quarantine=False,
            maturity=Maturity.L0,
            uncertainty={},
            reproducibility=ReproducibilityClass.REPLAYABLE,
            assessment_procedure_version="lock",
            ceec_link=None,
        ),
        payload={"val_acc": 0.9},
    )


def _log(root: Path, name: str, cell: dict) -> None:
    path = root / "results" / name / "cells.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cell) + "\n", encoding="utf-8")


def test_the_record_rebuilds_the_declaration_it_ran_under() -> None:
    """The spec's schedule is the record's, and its axes are pinned."""
    record = _record()

    spec = RunSpec.from_record(record)

    assert spec.task == record.schedule.task_id
    assert spec.fidelity == record.schedule.fidelity
    assert spec.seed == record.schedule.seed
    assert spec.n_seeds == record.schedule.n_seeds
    # The replay's budget is its own; the record's params are the domains.
    assert spec.param_budget == 0
    assert spec.sweep_steps == 1
    assert spec.dataset == record.provenance.dataset
    for selection in spec.axes:
        assert selection.primitives == (getattr(record, selection.axis.value),)


def test_the_record_pins_its_params_as_one_swept_domain() -> None:
    """A numeric param is a narrow band; a categorical is one member."""
    record = _record({
        "geometry.hidden_dim": 128,
        "credit.credit_norm": "none",
    })

    spec = RunSpec.from_record(record)

    hidden = spec.hyperparameters["geometry.hidden_dim"]
    assert hidden.lo is not None and hidden.hi is not None
    assert hidden.lo <= 128 <= hidden.hi
    assert spec.hyperparameters["credit.credit_norm"].members == ("none",)


def test_a_store_run_without_a_declaration_is_set_from_its_records(
    tmp_path: Path,
) -> None:
    """A run written before the spec keeps its records and gains the spec."""
    record = _record()
    store_path = tmp_path / "backfill.duckdb"
    with RecordStore(StoreConfig(path=store_path)) as store:
        store.create_run(run_id=record.run_id)
        store.append(record)

    report = backfill_store(tmp_path, store_path)

    assert report.specs == 1
    assert report.runs == 0
    assert report.records == 0
    with RecordStore(StoreConfig(path=store_path, read_only=True)) as store:
        info = store.query_run(record.run_id)
    assert info is not None
    assert info.spec is not None


def test_a_logged_record_is_written_with_its_run(tmp_path: Path) -> None:
    """A log-only record creates the run and is written once."""
    record = _record()
    _log(
        tmp_path,
        "backfill",
        {
            "screen": {
                "primitive": "primitive.geometry.feedforward",
                "status": "MEASURED",
                "val_acc": 0.9,
            },
            "record": record.to_dict(),
        },
    )
    store_path = tmp_path / "backfill.duckdb"

    report = backfill_store(tmp_path, store_path)

    assert report.runs == 1
    assert report.records == 1
    assert report.specs == 0
    with RecordStore(StoreConfig(path=store_path, read_only=True)) as store:
        info = store.query_run(record.run_id)
        assert info is not None and info.spec is not None
        assert [r.record_id for r in store.query_records()] == [record.record_id]


def test_a_record_the_store_already_holds_is_not_written_again(
    tmp_path: Path,
) -> None:
    """One record is one row: the log's copy is skipped, not appended."""
    record = _record()
    store_path = tmp_path / "backfill.duckdb"
    with RecordStore(StoreConfig(path=store_path)) as store:
        store.create_run(run_id=record.run_id, spec=RunSpec.from_record(record))
        store.append(record)
    _log(
        tmp_path,
        "backfill",
        {
            "screen": {
                "primitive": "primitive.geometry.feedforward",
                "status": "MEASURED",
                "val_acc": 0.9,
            },
            "record": record.to_dict(),
        },
    )

    report = backfill_store(tmp_path, store_path)

    assert report.records == 0
    # The store's own row and the log's copy are both already held.
    assert report.skipped == 2
    with RecordStore(StoreConfig(path=store_path, read_only=True)) as store:
        assert len(store.query_records()) == 1


def test_a_legacy_screen_is_rebuilt_from_its_box(tmp_path: Path) -> None:
    """A screen written before records carries its identity in its box."""
    _log(
        tmp_path,
        "sec",
        {
            "screen": {
                "track": "R1",
                "credit": "local_supervision",
                "seed": 0,
                "box": {
                    "fidelity": "L0",
                    "seed": 0,
                    "n_seeds": 1,
                    "epochs": 1,
                    "batch_limit": 0,
                    "budget_id": "r1",
                    "task_id": "split_mnist",
                    "param_budget": 0,
                },
                "val_acc": 0.9,
                "total_time_s": 1.0,
            }
        },
    )
    store_path = tmp_path / "backfill.duckdb"

    report = backfill_store(tmp_path, store_path)

    assert report.runs == 1
    assert report.records == 1
    assert report.refused == ()
    with RecordStore(StoreConfig(path=store_path, read_only=True)) as store:
        runs = store.query_runs()
    assert [info.run_id for info in runs] == ["sec-r1"]
    assert runs[0].spec is not None
    assert runs[0].spec.task == "split_mnist"


def test_a_status_less_screen_backfills_the_state_its_reading_implies(
    tmp_path: Path,
) -> None:
    """The legacy line gets the word its ``val_acc`` implies, once."""
    log = tmp_path / "results" / "legacy" / "cells.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(
        "".join(
            f"{json.dumps(line)}\n"
            for line in (
                {"screen": {"primitive": "a", "val_acc": 0.5, "box": {}}},
                {"screen": {"primitive": "b", "box": {}}},
                {
                    "screen": {
                        "primitive": "c",
                        "status": "DEFECT",
                        "defect": "x",
                        "box": {},
                    }
                },
            )
        ),
        encoding="utf-8",
    )

    report = backfill_status(tmp_path)

    assert (report.logs, report.written, report.already) == (1, 2, 1)
    assert report.unreadable == ()
    screens = [json.loads(line)["screen"] for line in log.read_text().splitlines()]
    assert [screen["status"] for screen in screens] == [
        "MEASURED",
        "UNMEASURED",
        "DEFECT",
    ]
    assert backfill_status(tmp_path).written == 0
