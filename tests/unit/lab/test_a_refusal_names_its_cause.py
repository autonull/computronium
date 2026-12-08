"""Lock I5 (2f): a refusal names the cause ``patterns`` already computed.

Measured 2026-12-08: ``comp propose`` printed "single-task" where ``comp
patterns`` named "no paired treatment against its reference", so the reader
had to re-run the pool to learn why the task was skipped. The refusal carries
the reason, and a ``task-dependent`` verdict still names its own.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import cli, health
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.patterns import Pattern, TaskEffect
from computronium.lab.propose import propose
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

REASON = "no paired treatment against its reference"


def _control(task: str) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(), task=task, seed=0, epochs=10),
        status="ok",
        metrics={"val_acc": 0.94},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _pattern(verdict: str, i2: float) -> Pattern:
    return Pattern(
        label="geometry=attention",
        effects=(TaskEffect(task="digits", n=5, effect=0.0444, lo=0.03, hi=0.06),),
        pooled=0.0444,
        lo=0.03,
        hi=0.06,
        q=0.0,
        df=0,
        p_heterogeneity=i2,
        i2=i2,
        verdict=verdict,  # type: ignore[arg-type]
    )


def test_a_single_task_refusal_names_the_cause() -> None:
    proposals, refusals = propose(
        [_control("digits"), _control("copy_task")],
        [_pattern("single-task", 1.0)],
        ["digits", "copy_task"],
        "val_acc",
        skipped=(("copy_task", REASON),),
    )

    assert not proposals
    assert len(refusals) == 1
    assert REASON in refusals[0]
    assert "single-task" not in refusals[0]


def test_a_single_task_refusal_names_the_timeout_rows() -> None:
    """A task pooled for other moves still names why it carries no effect here."""
    timed_out = CellResult(
        spec=CellSpec(
            box=Box(geometry="attention"), task="copy_task", seed=0, epochs=10
        ),
        status="timeout",
        metrics={},
    )

    proposals, refusals = propose(
        [_control("digits"), timed_out],
        [_pattern("single-task", 0.0)],
        ["digits", "copy_task"],
        "val_acc",
    )

    assert not proposals
    assert len(refusals) == 1
    assert "copy_task: geometry=attention cells ['timeout']" in refusals[0]


def test_the_command_carries_the_cause(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from computronium.lab import patterns as patterns_module

    store = Store(tmp_path / "lab.sqlite3")
    store.append_many([_control("digits"), _control("copy_task")])
    monkeypatch.setattr(
        patterns_module,
        "patterns",
        lambda *args, **kwargs: (
            [_pattern("single-task", 1.0)],
            (("copy_task", REASON),),
        ),
    )

    code = cli.main(["propose", "--store", str(store.path)])

    out = capsys.readouterr().out
    assert code == 1
    assert REASON in out
    assert "single-task" not in out
    assert health.read(tmp_path / "health.json") == []
