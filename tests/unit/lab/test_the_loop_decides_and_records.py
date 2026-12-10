"""Lock: the SEC loop decides the next question, then records what it learned.

The loop's own two false positives are the fixture: a 10-epoch cell beside
3-epoch cells is not a repeated seed, and two neighbouring values on a
1/114-resolution ruler are quantization, not a seed defect. Only exact
repetition across seeds is the defect — and it is rung 0, which costs no cell.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import sec
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect
from computronium.lab.space import Box

if TYPE_CHECKING:
    from pathlib import Path

SCORES = {0: 0.6316, 1: 0.6316, 2: 0.6316}


def _cell(box: Box, seed: int, score: float, epochs: int = 10) -> CellResult:
    spec = CellSpec(box=box, task="breast_cancer", seed=seed, epochs=epochs)
    return CellResult(
        spec=spec,
        status="ok",
        metrics={"val_acc": score},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _defect(box: Box) -> Defect:
    return Defect(
        task="breast_cancer",
        box=box.to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task breast_cancer",
        test="tests/unit/lab/test_triage.py",
    )


def test_a_repeated_seed_is_the_first_question(tmp_path: Path) -> None:
    rows = [_cell(Box(), seed, score) for seed, score in SCORES.items()]
    question = sec.decide(rows, [], tmp_path / "lab.sqlite3", "breast_cancer", "x")
    assert question is not None
    assert question.rung == 0
    assert question.free
    assert sec.seed_defect(rows, "breast_cancer") is not None


def test_a_neighbouring_value_is_quantization_not_a_defect(tmp_path: Path) -> None:
    rows = [
        _cell(Box(), seed, score)
        for seed, score in ((0, 0.9561), (1, 0.9561), (2, 0.9649))
    ]
    assert sec.seed_defect(rows, "breast_cancer") is None
    defect = _defect(Box())
    question = sec.decide(
        rows, [defect], tmp_path / "lab.sqlite3", "breast_cancer", "x"
    )
    assert question is not None
    assert question.rung == 2
    assert not question.free
    assert question.argv[0] == "law"


def test_a_budget_is_part_of_the_cell_not_the_seed() -> None:
    rows = [
        _cell(Box(), 0, 0.6316),
        _cell(Box(), 0, 0.3684, epochs=3),
        _cell(Box(), 1, 0.3684, epochs=3),
    ]
    assert sec.seed_defect(rows, "breast_cancer") is None


def test_a_round_is_recorded_once(tmp_path: Path) -> None:
    log = tmp_path / "sec.md"
    learning = sec.Learning(
        decision="does `update=ortho_adam` close 2 arms?",
        rung=2,
        verdict="refused",
        stop="n_max",
        evidence="0 of 10 arm(s) closed, exit 0",
        cells=2,
    )
    sec.record(log, learning)
    sec.record(log, learning)
    text = log.read_text(encoding="utf-8")
    assert text.count("| decision |") == 1
    assert text.count("does `update=ortho_adam`") == 2
