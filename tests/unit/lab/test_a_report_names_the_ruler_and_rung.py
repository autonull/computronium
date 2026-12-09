"""Lock V0: the page names its ruler, its rung and its cost."""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.report import render
from computronium.lab.space import Box


def test_a_report_names_the_ruler_and_rung() -> None:
    box = Box(update="adam", params=(("update.step_size", 0.01),))
    result = CellResult(
        spec=CellSpec(box=box, task="digits", seed=0, epochs=10),
        status="ok",
        metrics={"val_acc": 0.9},
        walltime_s=1.5,
        ruler="val_acc",
        bar=0.1,
    )
    page = render([result], "digits", Box(), rung=4)
    assert "- ruler: `val_acc`" in page
    assert "- rung: 4 (HPO)" in page
    assert "- cost: 1.5 s wall clock across 1 cells" in page


def test_the_tuned_reference_still_names_its_knobs() -> None:
    box = Box(params=(("update.step_size", 0.01),))
    result = CellResult(
        spec=CellSpec(box=box, task="digits", seed=0, epochs=10),
        status="ok",
        metrics={"val_acc": 0.9},
        ruler="val_acc",
        bar=0.1,
    )
    page = render([result], "digits", Box(), rung=4)
    assert "**reference** (update.step_size=0.01)" in page
