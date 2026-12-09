"""Lock V5: one query, three formats, no cell spent.

``comp report --format md|json|csv`` is the query's surface: the page is
``md``, and ``json``/``csv`` render the effect tensor or the profiles
table from the store's existing rows. Rendering spends nothing.
"""

from __future__ import annotations

import csv
import io
import json
from typing import TYPE_CHECKING

from computronium.lab import cli
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def _store(path: Path) -> Store:
    store = Store(path)
    rows: list[CellResult] = []
    for task in ("xor", "digits"):
        for seed in range(3):
            for box, value in ((Box(), 0.5), (Box(update="adam"), 0.8)):
                rows.append(
                    CellResult(
                        spec=CellSpec(box=box, task=task, seed=seed, epochs=1),
                        status="ok",
                        metrics={"val_acc": value},
                        ruler="val_acc",
                        direction="maximize",
                        bar=0.1,
                    )
                )
    store.append_many(rows)
    return store


def test_the_report_renders_the_tensor_as_json_and_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    store = _store(store_path)
    before = len(store.results())
    assert (
        cli.main([
            "report",
            "--store",
            str(store_path),
            "--tasks",
            "xor,digits",
            "--format",
            "json",
        ])
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert {(cell["primitive"], cell["task"]) for cell in payload} == {
        ("adam", "xor"),
        ("adam", "digits"),
    }
    assert (
        cli.main([
            "report",
            "--store",
            str(store_path),
            "--tasks",
            "xor,digits",
            "--format",
            "csv",
        ])
        == 0
    )
    rows = [row for row in csv.reader(io.StringIO(capsys.readouterr().out)) if row]
    assert rows[0] == ["primitive", "task", "verdict", "effect", "n"]
    assert {row[1] for row in rows[1:]} == {"xor", "digits"}
    assert len(store.results()) == before


def test_the_report_renders_the_profiles_as_csv_and_markdown(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    _store(store_path)
    assert (
        cli.main([
            "report",
            "--store",
            str(store_path),
            "--tasks",
            "xor,digits",
            "--format",
            "csv",
            "--table",
            "profiles",
        ])
        == 0
    )
    rows = [row for row in csv.reader(io.StringIO(capsys.readouterr().out)) if row]
    assert rows[0] == ["primitive", "n", "mean_effect", "loading", "cluster"]
    assert rows[1][0] == "adam"
    assert cli.main(["report", "--store", str(store_path), "--tasks", "xor"]) == 0
    page = capsys.readouterr().out
    assert "# Lab report: xor" in page
    assert "- ruler: `val_acc`" in page


def test_an_empty_store_names_its_refusal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "empty.sqlite3"
    assert cli.main(["report", "--store", str(store_path), "--format", "json"]) == 1
    assert "no cells" in capsys.readouterr().out


def test_the_tensor_is_a_page_too(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    _store(store_path)
    assert (
        cli.main([
            "report",
            "--store",
            str(store_path),
            "--tasks",
            "xor,digits",
            "--table",
            "tensor",
        ])
        == 0
    )
    page = capsys.readouterr().out
    assert "| primitive | xor | digits |" in page
    assert "| adam |" in page


def test_a_mixed_store_reads_every_task_on_its_own_ruler(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A campaign store mixes rulers: each cell keeps its task's scale."""
    store_path = tmp_path / "mixed.sqlite3"
    store = Store(store_path)
    rows: list[CellResult] = []
    for task, ruler in (("digits", "val_acc"), ("acrobot", "mean_reward")):
        for seed in range(3):
            for box, value in ((Box(), 0.5), (Box(update="adam"), 0.8)):
                rows.append(
                    CellResult(
                        spec=CellSpec(box=box, task=task, seed=seed, epochs=1),
                        status="ok",
                        metrics={ruler: value},
                        ruler=ruler,
                        direction="maximize",
                        bar=0.1,
                    )
                )
    store.append_many(rows)
    assert cli.main(["report", "--store", str(store_path), "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert {(cell["primitive"], cell["task"]) for cell in payload} == {
        ("adam", "digits"),
        ("adam", "acrobot"),
    }
    assert (
        cli.main([
            "report",
            "--store",
            str(store_path),
            "--format",
            "csv",
            "--table",
            "profiles",
        ])
        == 0
    )
    rows = [row for row in csv.reader(io.StringIO(capsys.readouterr().out)) if row]
    assert [row[0] for row in rows[1:]] == ["adam"]
    assert abs(float(rows[1][2]) - 30.0) < 1e-9
