"""Lock V7: the pool reads each task on its own ruler, in material effects.

Measured 2026-12-09: `comp patterns` on a store that mixed `val_acc` with
`mean_reward` named every task on the first task's ruler, so the second
task had no paired cell and the pool was empty. A mixed store pools now:
one task's effect divided by its own margin, the cross-task unit the
profiles already use.
"""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.patterns import patterns
from computronium.lab.space import Box

CASES = {"xor": ("val_acc", 0.50), "cartpole": ("mean_reward", 20.0)}
LIFTS = (0.10, 0.30, 0.20, 0.20, 0.20)


def _cell(task: str, ruler: str, box: Box, seed: int, value: float) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task=task, seed=seed, epochs=1),
        status="ok",
        metrics={ruler: value},
        ruler=ruler,
        direction="maximize",
        bar=0.0,
    )


def _rows() -> list[CellResult]:
    rows: list[CellResult] = []
    for task, (ruler, control) in CASES.items():
        for seed, lift in enumerate(LIFTS):
            rows.append(_cell(task, ruler, Box(), seed, control))
            rows.append(_cell(task, ruler, Box(update="adam"), seed, control + lift))
    return rows


def test_a_mixed_store_pools_on_each_tasks_own_ruler() -> None:
    found, skipped = patterns(
        _rows(),
        ("xor", "cartpole"),
        {"xor": Box(), "cartpole": Box()},
    )

    assert skipped == ()
    pattern = next(item for item in found if item.label == "update=adam")
    assert {effect.task for effect in pattern.effects} == {"xor", "cartpole"}
    assert pattern.verdict != "single-task"
    assert pattern.pooled > 0.0


def test_the_one_forced_ruler_cannot_see_the_other_task() -> None:
    found, skipped = patterns(
        _rows(),
        ("xor", "cartpole"),
        {"xor": Box(), "cartpole": Box()},
        "val_acc",
    )

    assert any(task == "cartpole" for task, _ in skipped)
    assert all(
        {effect.task for effect in pattern.effects} == {"xor"} for pattern in found
    )
