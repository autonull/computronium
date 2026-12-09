"""Lock V5: the query reads the store and spends no cell."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.report import (
    effect_tensor,
    profiles,
    render_tensor,
)
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def _rows() -> list[CellResult]:
    rows: list[CellResult] = []
    for task in ("xor", "digits"):
        reference = Box()
        treatment = Box(update="adam")
        for seed in range(3):
            for box, value in ((reference, 0.5), (treatment, 0.8)):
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
    return rows


def test_the_effect_tensor_is_one_row_per_primitive_one_column_per_task() -> None:
    references = {"xor": Box(), "digits": Box()}
    tensor = effect_tensor(_rows(), ("xor", "digits"), references, "val_acc")
    assert {(cell.primitive, cell.task) for cell in tensor} == {
        ("adam", "xor"),
        ("adam", "digits"),
    }
    assert all(cell.effect is not None for cell in tensor)


def test_the_query_spends_no_cell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    store.append_many(_rows())
    before = len(store.results())

    def _no_cell(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the query ran a cell")

    from computronium.lab import cell

    monkeypatch.setattr(cell, "run_cell", _no_cell)
    references = {"xor": Box(), "digits": Box()}
    tensor = effect_tensor(store.results(), ("xor", "digits"), references, "val_acc")
    profiled = profiles(store.results(), ("xor", "digits"), references, "val_acc")
    markdown = render_tensor(tensor, ("xor", "digits"))
    csv_text = render_tensor(tensor, ("xor", "digits"), format="csv")
    payload = json.loads(render_tensor(tensor, ("xor", "digits"), format="json"))
    assert "| primitive | xor | digits |" in markdown
    assert "primitive,task,verdict,effect,n" in csv_text
    assert len(payload) == 2
    assert len(profiled) == 1
    assert len(store.results()) == before
