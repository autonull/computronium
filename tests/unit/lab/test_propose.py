"""G1 — a proposal names two axes and a second task family, or is not written."""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.patterns import Pattern, TaskEffect
from computronium.lab.propose import propose
from computronium.lab.space import Box


def _control(task: str, value: float = 0.94) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(), task=task, seed=0, epochs=10),
        status="ok",
        metrics={"val_acc": value},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _pattern() -> Pattern:
    return Pattern(
        label="geometry=attention",
        effects=(
            TaskEffect(task="digits", n=5, effect=0.0444, lo=0.03, hi=0.06),
            TaskEffect(task="copy_task", n=5, effect=0.0275, lo=0.01, hi=0.04),
        ),
        pooled=0.0274,
        lo=0.02,
        hi=0.04,
        q=0.2,
        df=1,
        p_heterogeneity=0.65,
        i2=0.0,
        verdict="consistent",
    )


def test_a_proposal_names_two_axes_and_a_second_task() -> None:
    results = [_control("digits"), _control("copy_task")]

    proposals, refusals = propose(
        results, [_pattern()], ["digits", "copy_task"], "val_acc", top=3
    )

    assert not refusals
    assert len(proposals) == 1
    registration = proposals[0].registration
    assert len(registration.difference()) == 2
    assert registration.replicate == "copy_task"
    registration.verify()
