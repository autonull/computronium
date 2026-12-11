"""Lock (TODO133 R2): a straddling box is `unstable`, not a below-bar defect.

`cartpole` at one box read 23.6 at seed 0 and 9.1 at seeds 1-4 against a
20.0 bar: 49 arms were queued as below-bar defects the lane could never
close, because the second seed already disagreed with the first. The seed
set is the verdict: a clear and a miss with a spread above ``2 * margin``
is `unstable`, and it costs no cell.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import cli, sec
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.config import LabConfig
from computronium.lab.defects import Defect, open_defects
from computronium.lab.space import Box
from computronium.lab.store import Store
from computronium.lab.triage import seed_set, triage

if TYPE_CHECKING:
    from pathlib import Path

BOX = Box(params=(("update.step_size", 1e-5),))
SCORES = {0: 23.6, 1: 9.1, 2: 9.4, 3: 9.1, 4: 9.1}


def _row(seed: int, score: float) -> CellResult:
    return CellResult(
        spec=CellSpec(box=BOX, task="cartpole", seed=seed, epochs=1),
        status="ok",
        metrics={"mean_reward": score},
        ruler="mean_reward",
        direction="maximize",
        bar=20.0,
        epochs=1,
    )


def _defect(box: Box) -> Defect:
    return Defect(
        task="cartpole",
        box=box.to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task cartpole",
        test="tests/unit/lab/test_triage.py::test_below_the_best_point_is_a_defect",
    )


def test_a_straddling_seed_set_is_unstable() -> None:
    rows = [_row(seed, score) for seed, score in SCORES.items()]

    verdict = seed_set(rows, "cartpole", BOX)

    assert verdict is not None
    assert verdict.kind == "unstable"
    assert not verdict.is_work
    assert "spread" in verdict.reason


def test_every_seed_below_is_a_defect_not_unstable() -> None:
    rows = [_row(seed, 9.1) for seed in range(5)]

    assert seed_set(rows, "cartpole", BOX) is None
    assert triage(rows[0]).kind == "defect"


def test_every_seed_above_is_a_coordinate_not_unstable() -> None:
    rows = [_row(seed, 23.6) for seed in range(5)]

    assert seed_set(rows, "cartpole", BOX) is None


def test_a_below_row_in_a_wide_seed_set_is_unstable() -> None:
    rows = [_row(seed, 9.1) for seed in range(5)]

    verdict = triage(rows[0], rung=2, variance=14.5, margin=0.01)

    assert verdict.kind == "unstable"
    assert "straddle" in verdict.reason


def test_a_straddling_box_is_not_queued(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    rows = [_row(seed, score) for seed, score in SCORES.items()]

    queued = cli._queue_defects(LabConfig(task="cartpole"), store, rows, rung=3)

    assert queued == 0
    assert open_defects(store) == []


def test_a_straddling_mechanism_costs_no_cell(tmp_path: Path) -> None:
    rows = [_row(seed, score) for seed, score in SCORES.items()]
    defect = _defect(Box(update="adam", params=(("update.step_size", 1e-5),)))

    question = sec.decide(
        rows,
        [defect],
        tmp_path / "lab.sqlite3",
        "cartpole",
        reference=BOX,
    )

    assert question is None
