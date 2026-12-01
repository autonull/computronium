"""Every family base box composes for its own task at rung 0.

``BASE_BOXES`` is the one source of a family's axes and structural params. A
box that does not compose is a coverage sweep that measures a refusal, not a
primitive — C1 found the sequence box missing ``geometry.sequence`` and the lm
box carrying factory-only names. This lock composes each box, no training.
"""

from __future__ import annotations

import pytest

from computronium.experiment.kernel.evaluate import task_shape
from computronium.experiment.kernel.search_space import _compose_rejection
from computronium.experiment.sec_loop import _base_axes, _coordinate
from computronium.experiment.sec_pilot import BASE_BOXES, base_family

TASKS = ("cartpole", "delayed_cue", "tiny_shakespeare", "cora", "copy_task")


@pytest.mark.parametrize("task", TASKS)
def test_family_base_box_composes(task: str) -> None:
    """The family's declared base box composes on the task it names."""
    family = base_family(task)
    assert family is not None
    assert family in BASE_BOXES
    coordinate = _coordinate(_base_axes(task), task_id=task, shape=task_shape(task))
    reason = _compose_rejection(coordinate, task, task_shape, 0)
    assert reason is None, f"{family}: {reason}"
