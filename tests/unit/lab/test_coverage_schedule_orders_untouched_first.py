"""Lock V2: the schedule spends where the store is thinnest, untouched first."""

from __future__ import annotations

from computronium.lab.schedule import REASONS, coverage_schedule


def test_coverage_schedule_orders_untouched_first() -> None:
    rows = coverage_schedule(
        {"dense": 9, "thin": 2, "untouched": 0},
        ["dense", "thin", "untouched"],
    )
    assert [task for task, _ in rows] == ["untouched", "thin", "dense"]
    assert [reason for _, reason in rows] == list(REASONS)


def test_a_limit_bounds_the_campaign_without_a_hand_tuple() -> None:
    rows = coverage_schedule(
        {"a": 4, "b": 0, "c": 1, "d": 4},
        ["a", "b", "c", "d"],
        limit=2,
    )
    assert [task for task, _ in rows] == ["b", "c"]


def test_a_dense_task_still_runs_when_nothing_thin_is_left() -> None:
    rows = coverage_schedule({"a": 4, "b": 4}, ["b", "a"])
    assert rows == (("a", "thin"), ("b", "thin"))
