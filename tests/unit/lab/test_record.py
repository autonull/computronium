"""F4 — a recorded sentence cites the stored row that produced it."""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.record import measure
from computronium.lab.space import Box


def _cell(box: Box, value: float, seed: int = 0) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="digits", seed=seed, epochs=10),
        status="ok",
        metrics={"val_acc": value},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def test_a_recorded_number_cites_a_stored_row() -> None:
    control = _cell(Box(), 0.9639)
    primitive = _cell(Box(update="adam"), 0.9222, seed=3)

    measured = measure([control, primitive], "update", "adam", "digits", "val_acc")

    assert measured is not None
    assert measured.row == primitive.spec.key()
    assert measured.box == primitive.spec.box.key()
    sentence = measured.sentence()
    assert measured.row in sentence
    assert "seed 3" in sentence
    assert "0.9222" in sentence and "0.9639" in sentence
