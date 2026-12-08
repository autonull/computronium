"""Lock R4 (TODO128): artifacts belong to the store that owns them.

A scratch store's run — status, report, patterns, queue, round close, and
the matrix write — writes nothing outside its own directory, one plant per
artifact. The matrix is written beside the store even when the operator
names a foreign report, and a reference recorded for one store is never
read by another (TODO127 I15/I17).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.experiment.schema.record import FailureCause
from computronium.lab import cli
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.config import LabConfig
from computronium.lab.round import Job, RoundPlan, declare
from computronium.lab.space import AXES, Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def _instrument(primitive: str) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(dynamics=primitive), task="digits", seed=1),
        status="error",  # type: ignore[arg-type]
        error="CUDA error: CUBLAS_STATUS_ALLOC_FAILED",
        cause=FailureCause.INSTRUMENT.value,
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _verdict(primitive: str) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(update=primitive), task="digits", seed=1),
        status="ok",  # type: ignore[arg-type]
        metrics={"val_acc": 0.9},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _plan(store: Path) -> RoundPlan:
    return RoundPlan(
        lane="measure",
        tasks=("digits",),
        axes=AXES,
        seeds=(1,),
        jobs=(Job(kind="measure", task="digits", done_when="digits walked"),),
        store=str(store),
    )


def test_a_scratch_run_writes_nothing_outside_its_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    scratch = tmp_path / "scratch"
    store_path = scratch / "lab.sqlite3"
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    store = Store(store_path)
    store.append_many([_verdict("verd0"), _instrument("inst0")])
    cli._write_matrix(LabConfig(store=store_path), store.results())
    declare(_plan(store_path), scratch / "round.md")
    capsys.readouterr()

    base = ["--store", str(store_path)]
    assert cli.main(["status", "--json", *base]) == 0
    assert cli.main(["report", "--task", "digits", *base]) == 0
    assert cli.main(["patterns", *base]) == 0
    assert cli.main(["queue", *base]) == 0
    assert cli.main(["round", "--close", *base]) == 0
    capsys.readouterr()

    written = {
        path.relative_to(tmp_path).parts[0]
        for path in tmp_path.rglob("*")
        if path.is_file()
    }
    assert written == {"scratch"}
    assert list(foreign.iterdir()) == []


def test_the_matrix_writes_beside_its_store_even_with_a_foreign_report(
    tmp_path: Path,
) -> None:
    store_path = tmp_path / "store" / "lab.sqlite3"
    foreign = tmp_path / "foreign" / "report.md"
    config = LabConfig(store=store_path, report=foreign)

    rows = cli._write_matrix(config, [_verdict("verd0")])

    assert len(rows) == 1
    assert (tmp_path / "store" / "health.json").exists()
    assert (tmp_path / "store" / "health.md").exists()
    assert not foreign.parent.exists()


def test_a_reference_is_never_shared_across_stores(tmp_path: Path) -> None:
    config_a = LabConfig(store=tmp_path / "a" / "lab.sqlite3")
    config_b = LabConfig(store=tmp_path / "b" / "lab.sqlite3")

    cli._save_reference(config_a, Box(update="adam"))

    assert cli._measured_reference(config_a) == Box(update="adam")
    assert cli._measured_reference(config_b) is None
    assert not (tmp_path / "b" / "reference.json").exists()
