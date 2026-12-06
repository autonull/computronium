"""Composition reads the task's declaration, never its data (TODO119 T5/R4).

``TaskSpecEnriched`` carries the task's input shape and class count; ``setup``
reads the dataset. Rung 0 composes a box, so it must not pay the task's first
load: the frontier sweep's first rung 0 was 89.3 s where the other five were
0.1 s, and the load belonged to ``setup``.

The full-lane half is the declared == loaded check: every registry row is
compared to the shape its own set-up task reports. A row that drifts is a
declaration the planner trusted and the evaluator did not use.
"""

from __future__ import annotations

import pytest

from computronium.domains.factory import create_task
from computronium.domains.registry import SUPPORTED_TASKS
from computronium.experiment.kernel.evaluate import (
    _task_shape,
    task_shape,
)


def test_the_shape_is_the_declaration_not_the_set_up_task(monkeypatch) -> None:
    """Composition answers the shape without loading the dataset."""
    from computronium.core.losses import LossKind
    from computronium.experiment.kernel import evaluate

    class _Declared:
        name = "mnist"
        loss_kind = LossKind.CROSS_ENTROPY
        batch_layout = "flat"
        token_lane = False

        @property
        def input_dim(self):
            raise AssertionError("composition read the loaded input_dim")

        @property
        def output_dim(self):
            raise AssertionError("composition read the loaded output_dim")

    monkeypatch.setattr(evaluate, "_task", lambda *_a, **_k: _Declared())
    monkeypatch.setattr(evaluate, "_declared_task", lambda *_a, **_k: _Declared())
    shape = task_shape("mnist")
    assert shape.input_shape == (1, 28, 28)
    assert shape.output_dim == 10
    assert shape.batch_layout == "flat"


def test_the_data_is_set_up_once_per_process(monkeypatch) -> None:
    """A cell pays the dataset's load once, and only a cell pays it."""

    class _Declared:
        def __init__(self) -> None:
            self.setups = 0

        def setup(self) -> None:
            self.setups += 1

    from computronium.experiment.kernel import evaluate

    declared = _Declared()
    monkeypatch.setattr(evaluate, "_TASK_CACHE", {})
    monkeypatch.setattr(evaluate, "_TASK_SETUP", set())
    monkeypatch.setattr(evaluate, "_declared_task", lambda *_a, **_k: declared)
    evaluate._task("mnist", "cpu")
    evaluate._task("mnist", "cpu")
    assert declared.setups == 1


@pytest.mark.parametrize("task_id", sorted(SUPPORTED_TASKS))
@pytest.mark.timeout(300)
def test_the_declared_shape_is_the_loaded_shape(task_id: str) -> None:
    """Every registry row is the shape its own set-up task reports."""
    task = create_task(task_id, device="cpu", quick_mode=True)
    task.setup()

    declared = task_shape(task_id)
    loaded = _task_shape(task)
    assert declared.input_shape == loaded.input_shape, task_id
    assert declared.output_dim == loaded.output_dim, task_id
    assert declared.target_kind == loaded.target_kind, task_id
    assert declared.batch_layout == loaded.batch_layout, task_id
    assert declared.token_lane == loaded.token_lane, task_id
