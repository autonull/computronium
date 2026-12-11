"""Lock (TODO133 R3): a predating primary seed falls back to confirmation.

`char_ngram` (11) and `cifar10` (8) cleared on four primary seeds, but
seed 0's row at the moved box predated the defect, so the close was
reopened: the store is resumable by cell key, and the same key cannot be
re-measured. The confirmation plan is a new sample (`seed_plan(
confirmation=True)`), so five fresh seeds close the moved box on ~10 cells.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import cli
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect, law_fix, open_defects, record
from computronium.lab.space import Box, seed_plan
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

MOVED = Box(params=(("update.step_size", 1e-5),))
SINCE = "2026-12-10T00:33:15+00:00"
PRIMARY = {0, 1, 2, 3, 4}


def _row(seed: int, created: str, score: float = 0.94) -> CellResult:
    return CellResult(
        spec=CellSpec(box=MOVED, task="xor", seed=seed, epochs=1),
        status="ok",
        metrics={"val_acc": score},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
        created=created,
    )


def _below(box: Box) -> Defect:
    return Defect(
        task="xor",
        box=box.to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task xor",
        test="tests/unit/lab/test_triage.py::test_below_the_best_point_is_a_defect",
        created=SINCE,
    )


def test_the_confirmation_plan_is_a_new_sample() -> None:
    primary = seed_plan(0, 5)
    confirmation = seed_plan(0, 5, confirmation=True)

    assert confirmation == (5, 6, 7, 8, 9)
    assert not set(primary) & set(confirmation)


def test_a_predating_primary_seed_falls_back_to_confirmation() -> None:
    rows = [
        _row(0, "2026-12-09T19:06:05"),  # predates the defect
        *(_row(seed, "2026-12-10T22:52:02") for seed in (1, 2, 3, 4)),
        *(_row(seed, "2026-12-11T01:00:00") for seed in (5, 6, 7, 8, 9)),
    ]

    retests, missing = cli._evidence(rows, MOVED, SINCE, PRIMARY)

    assert missing == (0,)
    assert {row.spec.seed for row in retests} == {5, 6, 7, 8, 9}


def test_a_complete_primary_plan_is_its_own_evidence() -> None:
    rows = [_row(seed, "2026-12-10T22:52:02") for seed in PRIMARY]

    retests, missing = cli._evidence(rows, MOVED, SINCE, PRIMARY)

    assert missing == ()
    assert {row.spec.seed for row in retests} == PRIMARY


def test_a_confirmation_retest_closes_the_moved_box(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    originals = [
        _below(Box(update="adam", params=(("update.step_size", 1e-5),))),
        _below(Box(geometry="attention")),
    ]
    for defect in originals:
        record(store, defect)
    rows = [
        _row(0, "2026-12-09T19:06:05"),
        *(_row(seed, "2026-12-10T22:52:02") for seed in (1, 2, 3, 4)),
        *(_row(seed, "2026-12-11T01:00:00") for seed in (5, 6, 7, 8, 9)),
    ]
    retests, _ = cli._evidence(rows, MOVED, SINCE, PRIMARY)

    closed = law_fix(
        store,
        "xor",
        [defect.box for defect in originals],
        moved=MOVED,
        retests=retests,
    )

    assert closed == 2
    assert open_defects(store, task="xor") == []
