"""Lock I4 (D20): the file is the store's matrix, not the slice a run walked.

Measured 2026-12-08: ``comp sweep --axis credit`` wrote 18 ``health.json``
rows over the store's 67, so the queue and the next session read a slice as
the matrix. A narrowed run prints its slice and writes the store's matrix.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import cli, health
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.space import AXES, Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def _cell(axis: str, primitive: str, task: str) -> CellResult:
    return CellResult(
        spec=CellSpec(
            box=Box().with_(**{axis: primitive}), task=task, seed=0, epochs=10
        ),
        status="ok",
        metrics={"val_acc": 0.9},
        ruler="val_acc",
        bar=0.1,
    )


def test_the_matrix_holds_the_store_tasks_and_every_axis() -> None:
    results = [
        _cell(axis, primitive, task)
        for axis in AXES
        for primitive, task in (
            (_primitive(axis), "digits"),
            (_primitive(axis), "copy_task"),
        )
    ]

    rows = health.matrix(results)

    assert {row.axis for row in rows} == set(AXES)
    assert {row.task for row in rows} == {"digits", "copy_task"}


def _primitive(axis: str) -> str:
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis

    default = getattr(Box(), axis)
    return next(
        spec.name
        for spec in AXES_REGISTRIES[StructuralAxis(axis)]
        if spec.name != default
    )


def test_a_narrowed_run_writes_the_store_matrix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = tmp_path / "lab.sqlite3"
    report = tmp_path / "report.md"
    results = [_cell(axis, _primitive(axis), "digits") for axis in AXES]

    def _sweep(config, opened, tasks, *, axes, **_kwargs):
        opened.append_many(results)
        return health.health(results, tasks=tasks, axes=axes)

    monkeypatch.setattr(cli, "_sweep_rows", _sweep)
    code = cli.main([
        "health",
        "--task",
        "digits",
        "--axis",
        "credit",
        "--store",
        str(store),
        "--report",
        str(report),
    ])

    assert code == 0
    written = health.read(report.with_name("health.json"))
    assert {row.axis for row in written} == set(AXES)
    assert len(written) == len(Store(store).results()) == len(AXES)


def test_a_check_reads_the_matrix_and_spends_no_cell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Measured 2026-12-08: `--check` measured 63 xor cells into a store."""
    store = tmp_path / "lab.sqlite3"
    report = tmp_path / "report.md"
    results = [_cell(axis, _primitive(axis), "digits") for axis in AXES]
    matrix = health.health(results, tasks=["digits"])
    health.write(report.with_name("health.json"), matrix)

    def _sweep(*_args, **_kwargs):
        raise AssertionError("a check must never spend a cell")

    monkeypatch.setattr(cli, "_sweep_rows", _sweep)
    code = cli.main([
        "health",
        "--task",
        "digits",
        "--check",
        "--store",
        str(store),
        "--report",
        str(report),
    ])

    assert code == 0
    assert health.read(report.with_name("health.json")) == matrix
