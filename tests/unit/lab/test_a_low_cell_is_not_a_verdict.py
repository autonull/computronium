"""Lock V3: a low cell is a defect or a hyperparameter, never a verdict."""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.space import Box
from computronium.lab.triage import triage


def _cell(value: float) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(), task="xor", seed=0, epochs=1),
        status="ok",
        metrics={"val_acc": value},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
        epochs=1,
    )


def test_a_low_cell_at_rung_one_is_a_defect_not_a_verdict() -> None:
    verdict = triage(_cell(0.02), rung=1)
    assert verdict.kind == "defect"
    assert verdict.kind not in {"claim", "negative"}


def test_a_low_cell_above_rung_one_is_still_a_defect() -> None:
    verdict = triage(_cell(0.02), rung=3)
    assert verdict.kind == "defect"
    assert "below the bar" in verdict.reason


def test_a_cell_above_the_bar_is_a_coordinate() -> None:
    verdict = triage(_cell(0.8), rung=1)
    assert verdict.kind == "coordinate"
