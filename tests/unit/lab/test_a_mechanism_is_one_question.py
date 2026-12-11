"""Lock (TODO133 R1): one mechanism is one question, and all its arms.

A below-bar arm is keyed by its own box, but the queue's question is the
moved box it retests: 28 `breast_cancer` arms mapped to one moved box
(``b0f8765275645bb9``), and 5 cells closed all 28. `decide` priced 2 arms
a round, so one question cost 14 rounds; `comp defects` printed one row
per arm, so 76 rows were not ~4 mechanisms. The reference is the moved
box when no level is declared, so the loop prices the whole batch once.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import cli, sec
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect, law_arms, open_defects, record
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

REFERENCE = Box(params=(("update.step_size", 0.0562),))


def _below(box: Box) -> Defect:
    return Defect(
        task="xor",
        box=box.to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task xor",
        test="tests/unit/lab/test_triage.py::test_below_the_best_point_is_a_defect",
    )


def _row(box: Box, score: float = 0.94) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="xor", seed=0, epochs=1),
        status="ok",
        metrics={"val_acc": score},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def test_the_queue_reads_many_arms_as_one_moved_box() -> None:
    boxes = [
        Box(update="adam", params=(("update.step_size", 1e-5),)),
        Box(geometry="attention"),
        Box(credit="local_contrastive"),
    ]

    arms = law_arms([_below(box) for box in boxes], {}, REFERENCE)

    assert len(arms) == 1
    moved, defects = next(iter(arms.values()))
    assert moved == REFERENCE
    assert len(defects) == 3


def test_an_arm_at_the_declared_point_is_not_a_question() -> None:
    assert law_arms([_below(REFERENCE)], {}, REFERENCE) == {}


def test_one_mechanism_is_one_law_question(tmp_path: Path) -> None:
    boxes = [
        Box(update="adam", params=(("update.step_size", 1e-5),)),
        Box(geometry="attention"),
        Box(credit="local_contrastive"),
    ]
    question = sec.decide(
        [_row(REFERENCE)],
        [_below(box) for box in boxes],
        tmp_path / "lab.sqlite3",
        "xor",
        reference=REFERENCE,
    )

    assert question is not None
    assert question.rung == 2
    assert question.argv[0] == "law"
    assert "--defect" not in question.argv
    assert "--level" not in question.argv
    assert REFERENCE.key() in question.decision


def test_the_queue_prints_mechanisms_not_arms(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    for box in (
        Box(update="adam", params=(("update.step_size", 1e-5),)),
        Box(geometry="attention"),
        Box(credit="local_contrastive"),
    ):
        record(store, _below(box))

    args = cli._parser().parse_args(["defects", "--store", str(store.path)])
    assert cli._run_defects(args) == 0

    text = capsys.readouterr().out
    rows = [line for line in text.splitlines() if line.startswith("| xor ")]
    assert len(rows) == 1
    assert "| 3 |" in rows[0]
    assert len(open_defects(store)) == 3
