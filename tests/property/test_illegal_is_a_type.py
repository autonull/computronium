"""Lock I1: a refusal is a type, not a message.

Measured 2026-12-08: ``_compose_cell`` caught every ``ValueError`` as
``ILLEGAL`` (``experiment/kernel/evaluate.py``), so a typo'd parameter read as
"the ontology refuses this box" and the queue ranked a one-line fix as design
work. The refusal is ``StructuralVoidError``; anything else propagates and the
cell records an ordinary ``error`` row, which is work.
"""

from __future__ import annotations

import pytest

from computronium.core.exceptions import IncompatibilityError, StructuralVoidError
from computronium.experiment.kernel import evaluate
from computronium.experiment.kernel.evaluate import EvaluationError, TaskShape
from computronium.experiment.schema.coordinate import Coordinate

COORDINATE = Coordinate(
    substrate="digital",
    geometry="feedforward",
    dynamics="instantaneous",
    plasticity="null",
    credit="gradient",
    update="euclidean",
    params={},
)


def _compose(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    def _raise(*args: object, **kwargs: object) -> None:
        raise error

    monkeypatch.setattr(evaluate, "compose_cell_system", _raise)
    evaluate._compose_cell(  # pyright: ignore[reportPrivateUsage]
        coordinate=COORDINATE,
        geometry={},
        shape=TaskShape(input_shape=(4,), output_dim=3),
        param_budget=0,
        task=None,
    )


def test_a_refusal_is_a_structural_void() -> None:
    refusal = StructuralVoidError("credit='gradient' is incompatible")

    assert isinstance(refusal, IncompatibilityError)
    assert isinstance(refusal, ValueError)


def test_a_refused_box_is_illegal(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(EvaluationError) as raised:
        _compose(monkeypatch, StructuralVoidError("density='sparse' needs sparsity"))

    assert raised.value.cause == "illegal"
    assert "sparsity" in str(raised.value)


def test_a_typo_is_not_a_verdict(monkeypatch: pytest.MonkeyPatch) -> None:
    """A typo'd parameter is work for the design, not a verdict on the box."""
    with pytest.raises(ValueError) as raised:
        _compose(monkeypatch, ValueError("unexpected keyword argument 'gradiant'"))

    assert not isinstance(raised.value, StructuralVoidError)
    assert not isinstance(raised.value, EvaluationError)
