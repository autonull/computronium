"""The ruler belongs to the task: the payload carries it, the bar exists."""

from __future__ import annotations

from computronium.lab.cell import _ruler


def test_every_accuracy_task_has_a_bar() -> None:
    for task in ("xor", "digits", "iris"):
        ruler, direction, bar = _ruler(task)
        assert ruler == "val_acc"
        assert direction == "maximize"
        assert bar is not None and bar > 0


def test_a_regression_task_reads_its_loss_not_accuracy() -> None:
    ruler, direction, bar = _ruler("pendulum_state")
    assert ruler == "val_loss"
    assert direction == "minimize"
    assert bar is not None and bar > 0
