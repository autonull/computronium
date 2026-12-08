"""G1 — a proposal names two axes and a second task family, or is not written."""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.patterns import Pattern, TaskEffect
from computronium.lab.propose import propose
from computronium.lab.space import Box


def _control(task: str, value: float = 0.94, box: Box | None = None) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box or Box(), task=task, seed=0, epochs=10),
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


def test_a_proposal_reads_each_tasks_own_reference() -> None:
    """Lock I6: a tuned control is clean under its own box, not the default.

    Measured 2026-12-08: campaign cells were measured against each task's
    tuned reference (``update.step_size=0.1``), so the shared default box
    has no row on either task and every task read unclean — the proposal
    refused a pattern its own store had already pooled.
    """
    tuned = Box().with_(params={"update.step_size": 0.1})
    results = [_control("digits", box=tuned), _control("copy_task", box=tuned)]
    references = {"digits": tuned, "copy_task": tuned}

    refused, _ = propose(results, [_pattern()], ["digits", "copy_task"], "val_acc")
    proposals, refusals = propose(
        results,
        [_pattern()],
        ["digits", "copy_task"],
        "val_acc",
        references=references,
    )

    assert not refused
    assert not refusals
    assert len(proposals) == 1
    assert proposals[0].registration.reference == tuned.to_dict()
    proposals[0].registration.verify()
