"""The breadth lock: coverage schedules the tasks, and power gates the null.

The north star: a low cell is a defect or a hyperparameter until the box is
clean and the design could have seen the margin. These locks hold the three
pieces of that rule in place — the atlas ranks the tasks, the paired design
reports its minimum detectable effect, and a claim's box can be overridden
for a defect probe.
"""

from __future__ import annotations

import pytest

from computronium.experiment.registry.schedule import coverage_schedule
from computronium.experiment.sec_claims import claim_fidelity, floor_for
from computronium.validation.preregistration import minimum_detectable_effect

ATLAS = {
    "tasks": {"xor": 40, "iris": 12, "wine": 3},
    "untouched_tasks": ["wine"],
}


def test_an_untouched_task_leads_the_schedule() -> None:
    rows = coverage_schedule(ATLAS, ["xor", "iris", "wine"])
    assert rows[0] == ("wine", "untouched")
    tasks = [task for task, _ in rows]
    assert tasks.index("wine") < tasks.index("iris") < tasks.index("xor")


def test_a_thin_task_is_kept_before_a_dense_one() -> None:
    rows = coverage_schedule(ATLAS, ["xor", "iris"])
    assert [reason for _, reason in rows] == ["thin", "dense"] or [
        reason for _, reason in rows
    ] == ["thin", "thin"]


def test_the_schedule_keeps_the_limit_and_the_runnable_set() -> None:
    rows = coverage_schedule(ATLAS, ["xor", "iris", "wine"], limit=2)
    assert len(rows) == 2
    assert {task for task, _ in rows} <= {"xor", "iris", "wine"}


def test_the_mde_is_the_interval_it_reads() -> None:
    # At five pairs the power coefficient z/t is 1.009, so the MDE is the
    # interval's half-width: the interval already carries n, and no second
    # noise estimate is needed.
    assert minimum_detectable_effect(-0.10, 0.10, 5) == pytest.approx(0.10, rel=0.02)
    assert minimum_detectable_effect(-0.01, 0.01, 5) < minimum_detectable_effect(
        -0.10, 0.10, 5
    )
    assert minimum_detectable_effect(0.0, 0.0, 5) == 0.0


def test_a_single_seed_has_no_power() -> None:
    assert minimum_detectable_effect(-0.1, 0.1, 1) == float("inf")


@pytest.mark.parametrize(("task", "floor"), [("iris", 1 / 3), ("mnist", 0.1)])
def test_the_floor_is_the_chance_rate(task: str, floor: float) -> None:
    assert floor_for(task) == pytest.approx(floor, rel=1e-3)


def test_the_epochs_override_holds_the_path_and_moves_the_epochs() -> None:
    from computronium.experiment.sec_pilot import base_schedule

    schedule = base_schedule("xor", "cpu")
    assert schedule is not None
    probe = claim_fidelity(schedule, "L0", epochs=3)
    assert (probe.fidelity, probe.epochs) == ("L0", 3)
    assert claim_fidelity(schedule, "L1").epochs == 3
    assert claim_fidelity(schedule, "L1", epochs=1).epochs == 1
