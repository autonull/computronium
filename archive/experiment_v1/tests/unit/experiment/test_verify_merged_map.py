"""`comp verify` reads the map the reader produces (TODO119 T0b).

``results/sec/map.json`` is one directory's census: a primitive the census
measured on its base box has no row for a cell another directory measured on
another family. These locks build one census row, one logged screen on a second
family, and one re-run of the census cell, and assert the verdict each slice
deserves: the census row holds its own family, the logged row holds its own,
and the re-run never displaces the published row.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.cli.__main__ import main
from computronium.experiment.evidence.reader import read_cell_logs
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
from computronium.experiment.sec_census import MAP_VERSION
from computronium.experiment.sec_extension import merge_screens

if TYPE_CHECKING:
    from pathlib import Path

_PRIMITIVE = "primitive.credit_assignment.surrogate"


def _record(task: str, code_sha: str) -> dict:
    return Record.create(
        run_id="verify-lock",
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
            budget_id="verify-lock",
            task_id=task,
            param_budget=10_000,
        ),
        provenance=Provenance(
            env={"lock": "verify"},
            dataset=task,
            dataset_version="1.0",
            code_sha=code_sha,
            policy="lock",
            links={"run_id": "verify-lock"},
            data_origin=DataOrigin.EXPLORATION,
        ),
        status=Status(
            gate_verdict=GateVerdict.PASS_,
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
    ).to_dict()


def _screen(task: str, code_sha: str, *, fidelity: str = "L0") -> dict:
    return {
        "screen": {
            "primitive": _PRIMITIVE,
            "status": "MEASURED",
            "val_acc": 0.97,
            "loss": 0.2,
            "box": {"task_id": task, "fidelity": fidelity, "n_seeds": 1},
            "ruler": f"val_acc on {task}",
            "rule": "base box, one axis varied",
            "binding": "bound",
            "control_val_acc": 0.73,
        },
        "record": _record(task, code_sha),
    }


def _census_row() -> dict:
    return {
        "primitive": _PRIMITIVE,
        "axis": "credit",
        "capability": "a credit the census measured",
        "status": "measured",
        "binding": "bound",
        "binding_reason": None,
        "task": "mnist",
        "ruler": "val_acc on mnist",
        "rule": "base box, one axis varied",
        "box": {"task": "mnist", "fidelity": "L0", "n_seeds": 1},
        "control": {"val_acc": 0.89},
        "measurement": {"val_acc": 0.9},
        "resource": {},
        "swapped": False,
        "defect": None,
        "trigger": None,
        "replay_hash": "census",
        "last_screened": None,
    }


@pytest.fixture()
def verify_root(tmp_path: Path) -> Path:
    """A census row on mnist and a logged row on iris."""
    seed_all_registries()
    (tmp_path / "results" / "second").mkdir(parents=True)
    line = json.dumps(_screen("iris", "logrow"))
    (tmp_path / "results" / "second" / "cells.jsonl").write_text(
        f"{line}\n", encoding="utf-8"
    )
    (tmp_path / "results" / "map.json").write_text(
        json.dumps({
            "version": MAP_VERSION,
            "primitives": {_PRIMITIVE: _census_row()},
        }),
        encoding="utf-8",
    )
    return tmp_path


def _verify(root: Path, family: str) -> int:
    return main([
        "verify",
        "--primitive",
        _PRIMITIVE,
        "--slice",
        family,
        "--map",
        str(root / "results" / "map.json"),
        "--root",
        str(root),
    ])


def test_the_census_row_holds_its_own_family(verify_root: Path) -> None:
    assert _verify(verify_root, "vision") == 0


def test_a_logged_row_holds_the_family_the_census_never_screened(
    verify_root: Path,
) -> None:
    """The census never screened tabular: the log's iris row is the row."""
    assert _verify(verify_root, "tabular") == 0


def test_a_screen_on_another_family_is_not_this_slice(verify_root: Path) -> None:
    assert _verify(verify_root, "lm") == 1


def test_a_census_row_wins_its_own_tie(verify_root: Path) -> None:
    """A re-run of the census cell is the same rank: the published row wins."""
    log = verify_root / "results" / "second" / "cells.jsonl"
    line = json.dumps(_screen("mnist", "rerun"))
    log.write_text(f"{line}\n", encoding="utf-8")

    merged = merge_screens(
        json.loads((verify_root / "results" / "map.json").read_text()),
        read_cell_logs(verify_root)[0].rows,
        family="vision",
    )
    assert merged["primitives"][_PRIMITIVE]["replay_hash"] == "census"


def test_a_higher_fidelity_screen_displaces_the_census_row(
    verify_root: Path,
) -> None:
    """An L1 screen on the census family is the stronger row, so it is read."""
    log = verify_root / "results" / "second" / "cells.jsonl"
    line = json.dumps(_screen("mnist", "l1row", fidelity="L1"))
    log.write_text(f"{line}\n", encoding="utf-8")

    merged = merge_screens(
        json.loads((verify_root / "results" / "map.json").read_text()),
        read_cell_logs(verify_root)[0].rows,
        family="vision",
    )
    assert merged["primitives"][_PRIMITIVE]["replay_hash"] == "l1row"
