"""Lock W6: the page reads a resolved law fix from its evidence row.

A resolved below-bar arm is a law fix when its evidence row sits at a moved
box, whatever axis moved: the page must not assume ``geometry=attention``.
A resolved error row is the quarantine, not a training retest.
"""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect
from computronium.lab.space import Box
from computronium.visualization.lab_report import _law_fix


def _cell(box: Box) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="xor", seed=0, epochs=1),
        status="ok",
        metrics={"val_acc": 0.94},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _defect(box: Box, evidence: str, *, cause: str = "ok") -> Defect:
    return Defect(
        task="xor",
        box=box.to_dict(),
        cause=cause,
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task xor",
        test="tests/unit/lab/test_triage.py::test_below_the_best_point_is_a_defect",
        status="resolved",
        evidence=evidence,
    )


def test_a_resolved_update_fix_is_a_law_fix() -> None:
    reference = Box()
    original = Box(update="adam", params=(("update.step_size", 1e-5),))
    moved = Box(update="ortho_adam", params=(("update.step_size", 2e-5),))
    row = _cell(moved)
    law = _law_fix(
        [row], [_defect(original, row.spec.key())], {"xor": reference}, task="xor"
    )
    assert law.law_closed == 1
    assert law.quarantined == 0


def test_a_resolved_error_is_the_quarantine() -> None:
    reference = Box()
    original = Box(update="adam", params=(("update.step_size", 1e-5),))
    moved = Box(update="ortho_adam", params=(("update.step_size", 2e-5),))
    row = _cell(moved)
    law = _law_fix(
        [row],
        [_defect(original, row.spec.key(), cause="error")],
        {"xor": reference},
        task="xor",
    )
    assert law.law_closed == 0
    assert law.quarantined == 1
