"""Composition reads the task's declaration, never its data (TODO119 T5).

``create_task`` carries the class's input shape, layout and loss; ``setup``
reads the dataset. Rung 0 composes a box, so it must not pay the task's first
load: the frontier sweep's first rung 0 was 89.3 s where the other five were
0.1 s, and the load belonged to ``setup``.
"""

from __future__ import annotations


def test_the_shape_is_the_declaration_not_the_set_up_task(monkeypatch) -> None:
    """Composition answers the shape without loading the dataset."""
    from computronium.experiment.kernel import evaluate

    def _loaded(*_args, **_kwargs):
        raise AssertionError("composition loaded the task's data")

    monkeypatch.setattr(evaluate, "_task", _loaded)
    shape = evaluate.task_shape("mnist")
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
