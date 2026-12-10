"""Lock D17: a box the ontology refuses is inapplicable, not a broken primitive.

Measured 2026-12-07 on digits: the sweep opened 15 defects for `error` rows,
7 of which were pairings `SystemConfig.validate` forbids (a PC dynamics with
gradient credit, a neuromorphic substrate with instantaneous dynamics) or a
topology the cell does not supply (`graph` needs `edge_index`). The queue asked
the next session to fix primitives the registry already knows cannot compose
that way. The cause is declared where the refusal happens, not matched from a
message here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.experiment.kernel import evaluate
from computronium.experiment.schema.coordinate import Coordinate
from computronium.lab import health
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.queue import queue
from computronium.lab.space import Box

if TYPE_CHECKING:
    from pathlib import Path


def _refused(spec: CellSpec) -> CellResult:
    return CellResult(
        spec=spec,
        status="error",
        error="ValueError: 'gradient' credit is incompatible (diffusion dynamics)",
        cause="illegal",
        ruler="val_acc",
        bar=0.1,
    )


def _cell() -> CellSpec:
    return CellSpec(box=Box(dynamics="diffusion"), task="digits", seed=0, epochs=10)


COORDINATE = Coordinate(
    substrate="digital",
    geometry="feedforward",
    dynamics="instantaneous",
    plasticity="null",
    credit="gradient",
    update="euclidean",
    params={},
)


def test_a_refused_box_records_its_cause(monkeypatch: pytest.MonkeyPatch) -> None:
    from computronium.core.exceptions import StructuralVoidError

    def _refuse(*args: object, **kwargs: object) -> None:
        msg = "credit.credit_type='gradient' is incompatible"
        raise StructuralVoidError(msg)

    monkeypatch.setattr(evaluate, "compose_cell_system", _refuse)
    from computronium.experiment.kernel.evaluate import EvaluationError

    with pytest.raises(EvaluationError) as raised:
        evaluate._compose_cell(  # pyright: ignore[reportPrivateUsage]
            coordinate=COORDINATE,
            geometry={},
            shape=evaluate.TaskShape(input_shape=(4,), output_dim=3),
            param_budget=0,
            task=None,
        )

    assert raised.value.cause == "illegal"
    assert "incompatible" in str(raised.value)


def test_a_refusal_is_an_illegal_row_not_a_defect() -> None:
    rows = health.health([_refused(_cell())], tasks=["digits"])

    assert [row.kind for row in rows] == ["illegal"]
    assert not rows[0].is_work
    assert queue(rows) == []


def test_the_matrix_says_inapplicable_not_broken() -> None:
    rows = health.health([_refused(_cell())], tasks=["digits"])
    text = health.render(rows, ("dynamics",), ("digits",))

    assert "| I |" in text
    assert "inapplicable" in text
    assert "broken" not in text


def test_an_ordinary_error_is_still_work(tmp_path: Path) -> None:
    spec = _cell()
    rows = health.health(
        [
            CellResult(
                spec=spec,
                status="error",
                error="RuntimeError: the cell raised",
                ruler="val_acc",
                bar=0.1,
            )
        ],
        tasks=["digits"],
    )

    assert rows[0].kind == "error"
    assert rows[0].is_work
