"""Lock: the SEC loop decides the next question, then records what it learned.

The loop's own two false positives are the fixture: a 10-epoch cell beside
3-epoch cells is not a repeated seed, and two neighbouring values on a
1/114-resolution ruler are quantization, not a seed defect. Only exact
repetition across seeds is the defect — and it is rung 0, which costs no cell.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from computronium.lab import sec
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect
from computronium.lab.space import Box

if TYPE_CHECKING:
    from pathlib import Path

SCORES = {0: 0.6316, 1: 0.6316, 2: 0.6316}


def _cell(
    box: Box,
    seed: int,
    score: float,
    epochs: int = 10,
    status: Literal["ok", "error"] = "ok",
    loss: float | None = None,
) -> CellResult:
    spec = CellSpec(box=box, task="breast_cancer", seed=seed, epochs=epochs)
    metrics = {"val_acc": score} if loss is None else {"val_acc": score, "loss": loss}
    return CellResult(
        spec=spec,
        status=status,
        metrics=metrics,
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
    defect = _defect(Box(update="adam", params=(("update.step_size", 1e-5),)))
    question = sec.decide(
        rows, [defect], tmp_path / "lab.sqlite3", "breast_cancer", "x"
    )
    assert question is not None
    assert question.rung == 2
    assert not question.free
    assert question.argv[0] == "law"


def test_an_unmeasured_box_asks_rung_one(tmp_path: Path) -> None:
    """A box no store row has measured is asked once, at one seed."""
    question = sec.decide([], [], tmp_path / "lab.sqlite3", "breast_cancer", "x")
    assert question is not None
    assert question.rung == 1
    assert not question.free
    assert question.argv[0] == "probe"


def test_an_open_illegal_box_is_a_free_rung(tmp_path: Path) -> None:
    """A box the declared space refuses costs no cell: rung 0 names the rule."""
    defect = Defect(
        task="breast_cancer",
        box=Box().to_dict(),
        cause="illegal",
        mechanism="sequence_credit_requires_recurrent_geometry",
        probe="uv run comp triage --task breast_cancer",
        test="tests/unit/lab/test_an_illegal_box_is_quarantined.py",
    )
    question = sec.decide(
        [_cell(Box(), 0, 0.6316)],
        [defect],
        tmp_path / "lab.sqlite3",
        "breast_cancer",
        "x",
    )
    assert question is not None
    assert question.rung == 0
    assert question.free
    assert Box().key() in question.decision
    assert "legal" in question.decision


def test_a_rule_refusal_is_read_before_its_cause_is_named(
    tmp_path: Path,
) -> None:
    """An error row whose mechanism is a rule is the same illegal box (W2)."""
    defect = Defect(
        task="breast_cancer",
        box=Box().to_dict(),
        cause="error",
        mechanism="sequence_credit_requires_recurrent_geometry",
        probe="uv run comp triage --task breast_cancer",
        test="tests/unit/lab/test_an_illegal_box_is_quarantined.py",
    )
    question = sec.decide(
        [_cell(Box(), 0, 0.6316)],
        [defect],
        tmp_path / "lab.sqlite3",
        "breast_cancer",
        "x",
    )
    assert question is not None
    assert question.rung == 0
    assert Box().key() in question.decision


def test_a_registered_pair_asks_the_claim(tmp_path: Path) -> None:
    """A pair with a committed registration is rung 3, not a second screen."""
    from computronium.lab.registration import Registration

    registered = Registration(
        claim="attention on digits",
        task="breast_cancer",
        kind="axis",
        metric="val_acc",
        direction="maximize",
        margin=0.01,
        n_max=5,
        alpha=0.05,
        reference=Box().to_dict(),
        treatment=Box().with_(geometry="attention").to_dict(),
    )
    rows = [_cell(Box(), 0, 0.6316)]
    question = sec.decide(
        rows,
        [],
        tmp_path / "lab.sqlite3",
        "breast_cancer",
        "x",
        registration=registered,
    )
    assert question is not None
    assert question.rung == 3
    assert question.argv[0] == "claim"


def test_a_post_hoc_registration_asks_no_claim(tmp_path: Path) -> None:
    """A registration written after the pair's cells cannot carry a claim."""
    from computronium.lab.registration import Registration

    rows = [_cell(Box(), 0, 0.6316)]
    registered = Registration(
        claim="attention on digits",
        task="breast_cancer",
        kind="axis",
        metric="val_acc",
        direction="maximize",
        margin=0.01,
        n_max=5,
        alpha=0.05,
        reference=Box().to_dict(),
        treatment=Box().with_(geometry="attention").to_dict(),
        created="2999-01-01T00:00:00+00:00",
    )
    assert (
        sec.decide(
            rows,
            [],
            tmp_path / "lab.sqlite3",
            "breast_cancer",
            "x",
            registration=registered,
        )
        is None
    )


def test_settle_names_the_rung_that_decided() -> None:
    """A rung 1 verdict is definitive: the box trained, or it did not."""
    green = sec.settle(
        sec.Question("does the box train?", 1, "breast_cancer"),
        [],
        [_cell(Box(), 0, 0.6316)],
    )
    assert (green.verdict, green.stop, green.cells) == ("coordinate", "verdict", 1)
    failed = sec.settle(
        sec.Question("does the box train?", 1, "breast_cancer"),
        [],
        [_cell(Box(), 0, 0.6316, status="error")],
    )
    assert (failed.verdict, failed.stop) == ("defect", "verdict")


def test_a_budget_is_part_of_the_cell_not_the_seed() -> None:
    rows = [
        _cell(Box(), 0, 0.6316),
        _cell(Box(), 0, 0.3684, epochs=3),
        _cell(Box(), 1, 0.3684, epochs=3),
    ]
    assert sec.seed_defect(rows, "breast_cancer") is None


def test_a_saturated_ruler_is_not_a_missing_seed(tmp_path: Path) -> None:
    """A box on the majority class repeats its ruler; its loss still moves."""
    rows = [_cell(Box(), seed, 0.6316, loss=0.617 + seed / 1000) for seed in range(3)]
    assert sec.seed_defect(rows, "breast_cancer") is None
    defect = _defect(Box(update="adam", params=(("update.step_size", 1e-5),)))
    question = sec.decide(
        rows, [defect], tmp_path / "lab.sqlite3", "breast_cancer", "x"
    )
    assert question is not None
    assert question.rung == 2
    assert question.argv[0] == "law"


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
