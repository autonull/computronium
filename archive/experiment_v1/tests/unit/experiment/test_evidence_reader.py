"""The reader is one: the logs' screens and the stores' records, read once.

``comp coverage report``, ``comp gate breadth`` and ``comp defect list`` are
three surfaces over ``evidence.reader.read_corpus``. This lock builds one root
and asserts each surface names the same screens and the same records: a surface
that opens the logs itself fails here, and so does a second status vocabulary.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.experiment.evidence.reader import (
    default_cell_logs,
    read_cell_logs,
    read_corpus,
)
from computronium.experiment.schema import (
    Coordinate,
    DataOrigin,
    FailureCause,
    GateVerdict,
    Maturity,
    Provenance,
    Record,
    ReproducibilityClass,
    Schedule,
    Severity,
    Status,
    seed_all_registries,
)
from computronium.experiment.sec_status import RowStatus
from computronium.experiment.surface import cli

if TYPE_CHECKING:
    from pathlib import Path


def _record() -> Record:
    return Record.create(
        run_id="reader-lock",
        coordinate=Coordinate(
            substrate="digital",
            geometry="feedforward",
            dynamics="instantaneous",
            plasticity="null",
            credit="gradient",
            update="euclidean",
            params={},
        ),
        schedule=Schedule(
            fidelity="L0",
            seed=0,
            n_seeds=1,
            epochs=1,
            batch_limit=1,
            budget_id="reader-lock",
            task_id="mnist",
            param_budget=10_000,
        ),
        provenance=Provenance(
            env={"lock": "reader"},
            dataset="mnist",
            dataset_version="1.0",
            code_sha="lock",
            policy="lock",
            links={"run_id": "reader-lock"},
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
            assessment_procedure_version="1.0",
            ceec_link=None,
        ),
        payload={"val_acc": 0.5},
    )


def _screen(primitive: str, status: str, **extra: object) -> dict:
    return {
        "screen": {
            "track": "P0",
            "primitive": primitive,
            "status": status,
            "box": {"task_id": "mnist", "fidelity": "L0", "n_seeds": 1},
            **extra,
        },
        "record": None,
    }


@pytest.fixture()
def reader_root(tmp_path: Path) -> Path:
    """Two logs, one record logged twice, one legacy row, and one cut log."""
    seed_all_registries()
    first = tmp_path / "results" / "first"
    first.mkdir(parents=True)
    record = _record()
    lines = [
        {
            "screen": {
                "track": "P0",
                "primitive": "primitive.credit_assignment.gradient",
                "status": "MEASURED",
                "val_acc": 0.5,
                "box": {"task_id": "mnist", "fidelity": "L0", "n_seeds": 1},
            },
            "record": record.to_dict(),
        },
        _screen("primitive.geometry.attention", "DEFECT", val_acc=0.4),
        # A legacy row: no status, one carrying its metric and one without.
        {"screen": {"credit": "gradient", "val_acc": 0.31, "box": {}}, "record": None},
        {"screen": {"credit": "gradient", "box": {}}, "record": None},
    ]
    (first / "cells.jsonl").write_text(
        "".join(f"{json.dumps(line)}\n" for line in lines), encoding="utf-8"
    )

    second = tmp_path / "results" / "second"
    second.mkdir(parents=True)
    lines = [
        {  # the same record, logged by a second run
            "screen": {"primitive": "primitive.credit_assignment.gradient"},
            "record": record.to_dict(),
        },
        _screen(
            "primitive.geometry.nca",
            "UNAVAILABLE",
            reason="refused at the base box",
        ),
    ]
    (second / "cells.jsonl").write_text(
        "".join(f"{json.dumps(line)}\n" for line in lines), encoding="utf-8"
    )

    cut = tmp_path / "results" / "cut"
    cut.mkdir(parents=True)
    (cut / "cells.jsonl").write_text('{"screen": {"primitive": "x"', encoding="utf-8")
    return tmp_path


def test_the_reader_names_every_log_once(reader_root: Path) -> None:
    logs = read_cell_logs(reader_root)

    assert tuple(log.path for log in logs) == default_cell_logs(reader_root)
    assert [len(log.rows) for log in logs] == [0, 4, 2]
    assert logs[0].unreadable is not None
    assert logs[1].unreadable is None


def test_a_record_logged_twice_is_one_record(reader_root: Path) -> None:
    corpus = read_corpus(reader_root, stores=False)

    assert len(corpus.records) == 1
    assert len(corpus.screens) == 6


def test_a_row_without_a_status_reads_as_measured_or_unmeasured(
    reader_root: Path,
) -> None:
    corpus = read_corpus(reader_root, stores=False)
    counts = corpus.counts()

    assert counts[RowStatus.MEASURED] == 2
    assert counts[RowStatus.DEFECTIVE] == 1
    assert counts[RowStatus.REFUSED] == 1
    assert counts[RowStatus.UNMEASURED] == 2


def test_a_traceback_is_the_rows_reason(reader_root: Path) -> None:
    """A screen that raised carries its traceback: the row is not unfiled."""
    log = reader_root / "results" / "raised" / "cells.jsonl"
    log.parent.mkdir(parents=True)
    screen = _screen(
        "primitive.geometry.attention",
        "DEFECT",
        error="Training failed: grid requires 768 features",
    )
    log.write_text(f"{json.dumps(screen)}\n", encoding="utf-8")

    row = read_cell_logs(reader_root, logs=(log,))[0].rows[0]

    assert row.reason == "Training failed: grid requires 768 features"
    assert not row.unfiled


def test_a_defect_without_a_reason_is_the_unfiled_queue(reader_root: Path) -> None:
    corpus = read_corpus(reader_root, stores=False)

    assert len(corpus.defective()) == 1
    assert len(corpus.unfiled()) == 1
    assert corpus.unfiled()[0].primitive == "primitive.geometry.attention"


def test_the_gate_and_the_report_read_one_corpus(
    reader_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from computronium.experiment.surface._cli._gates import _breadth_corpus

    reader = read_corpus(reader_root)
    gate_records, _, _ = _breadth_corpus(reader_root)

    assert {record.record_id for record in gate_records} == {
        record.record_id for record in reader.records
    }

    monkeypatch.chdir(reader_root)
    assert cli.main(["coverage", "report", "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["screens"]["total"] == 6
    assert report["screens"]["by_status"] == {
        "measured": 2,
        "unmeasured": 2,
        "refused": 1,
        "defective": 1,
    }
    assert report["records"] == 1


def test_the_defect_surface_reads_the_same_unfiled_rows(
    reader_root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(reader_root)

    assert cli.main(["defect", "list", "--format", "json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["screens"]["unfiled"] == 1
    assert listed["screens"]["rows"][0]["primitive"] == "primitive.geometry.attention"
    assert listed["screens"]["rows"][0]["defect_class"] is None

    assert cli.main(["defect", "cluster", "--format", "json"]) == 0
    clustered = json.loads(capsys.readouterr().out)
    assert clustered["screens"]["unfiled"] == 1
    assert clustered["screens"]["clusters"][0]["defect_class"] == "unregistered"
