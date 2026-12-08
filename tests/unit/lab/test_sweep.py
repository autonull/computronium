"""F1 — the sweep resumes: a measured declaration is never measured twice."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.space import Box
from computronium.lab.store import Store


def _spec(box: Box) -> CellSpec:
    return CellSpec(box=box, task="digits", seed=0, epochs=10)


def test_a_sweep_resumes_from_the_store(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    first = _spec(Box())
    second = _spec(Box(update="adam"))
    specs = [first, second]

    assert store.pending(specs) == specs
    store.append(CellResult(spec=first, status="ok", metrics={"val_acc": 0.9}))

    assert store.pending(specs) == [second]
    store.append(CellResult(spec=second, status="ok", metrics={"val_acc": 0.91}))

    assert store.pending(specs) == []
