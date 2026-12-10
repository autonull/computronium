"""Lock W2: the composer refuses the box the declared space refuses.

The planner filters a cell by the task's declared shape (a token geometry on a
per-row task, conv on a flat vector), so it never proposes it. The composer
did not ask the same question, so the lab trained the box and read a batch
raise: four cells folded a flat input into rows, and the ledger opened a
defect for a box the library already refuses.

`search_space.task_refusal` is the one home of the four rules, and
`evaluate._compose_cell` asks it before it composes. The refusal is a named
rule, so the ledger quarantines the box instead of holding it open forever.

Falsified by removing the gate: the composer composes the refused box again.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.experiment.kernel.evaluate import (
    EvaluationError,
    _compose_cell,
    task_shape,
)
from computronium.experiment.kernel.search_space import (
    GEOMETRY_TASK_RULE,
    TOKEN_LANE_RULE,
    task_refusal,
)
from computronium.experiment.schema.coordinate import Coordinate
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect, quarantine, record
from computronium.lab.space import Box
from computronium.lab.store import Store
from computronium.lab.triage import rule_named

if TYPE_CHECKING:
    from pathlib import Path

REFUSED = (
    ("char_ngram", "conv", GEOMETRY_TASK_RULE),
    ("char_ngram", "causal_transformer", TOKEN_LANE_RULE),
    ("char_ngram", "spatial_lattice", GEOMETRY_TASK_RULE),
    ("cartpole", "conv", GEOMETRY_TASK_RULE),
    ("cartpole", "causal_transformer", TOKEN_LANE_RULE),
)


class _Task:
    name = "char_ngram"


class _Cifar:
    name = "cifar10"


def _coordinate(task: str, geometry: str) -> Coordinate:
    return Coordinate(
        substrate="digital",
        geometry=geometry,
        dynamics="instantaneous",
        plasticity="null",
        credit="gradient",
        update="euclidean",
        params={},
    )


@pytest.mark.parametrize(("task", "geometry", "rule"), REFUSED)
def test_the_declared_space_names_the_rule(task: str, geometry: str, rule: str) -> None:
    refusal = task_refusal(_coordinate(task, geometry), task_shape(task, "cpu"), task)
    assert refusal is not None
    assert rule_named(refusal) == rule


def test_the_composer_refuses_the_same_box_by_name() -> None:
    coordinate = _coordinate("char_ngram", "causal_transformer")
    with pytest.raises(EvaluationError) as raised:
        _compose_cell(
            coordinate, None, task_shape("char_ngram", "cpu"), 50_000, _Task()
        )
    assert raised.value.cause == "illegal"
    assert rule_named(str(raised.value)) == TOKEN_LANE_RULE


def test_the_composer_refuses_a_graph_box_on_a_vision_task_by_name() -> None:
    """The declared rule is asked before the builder, so its name wins."""
    coordinate = _coordinate("cifar10", "graph")
    with pytest.raises(EvaluationError) as raised:
        _compose_cell(coordinate, None, task_shape("cifar10", "cpu"), 50_000, _Cifar())
    assert raised.value.cause == "illegal"
    assert rule_named(str(raised.value)) == GEOMETRY_TASK_RULE
    assert "edge_index" not in str(raised.value)


def test_a_vision_lattice_derives_its_dims_from_the_input() -> None:
    """A (C, H, W) input is a (C, H, W) lattice; the builder is not asked to guess."""
    from computronium.experiment.kernel._geometry_builders import (
        build_geometry_config_dispatch,
    )

    config = build_geometry_config_dispatch(
        "spatial_lattice",
        input_shape=(3, 32, 32),
        output_dim=10,
        param_budget=0,
        geometry={},
    )
    assert config.lattice_dims == (3, 32, 32)


def test_a_legal_box_keeps_its_rule_free() -> None:
    """The fixture's other half: the gate is not a blanket refusal."""
    assert (
        task_refusal(
            _coordinate("char_ngram", "feedforward"),
            task_shape("char_ngram", "cpu"),
            "char_ngram",
        )
        is None
    )


def test_the_refusal_closes_the_ledger_defect(tmp_path: Path) -> None:
    box = Box(geometry="causal_transformer").to_dict()
    task = "char_ngram"
    store = Store(tmp_path / "lab.sqlite3")
    defect = Defect(
        task=task,
        box=box,
        cause="error",
        mechanism=TOKEN_LANE_RULE,
        probe="uv run comp probe --task char_ngram",
        test="tests/property/test_task_shape_refusal_lock.py",
    )
    record(store, defect)
    refusal = CellResult(
        spec=CellSpec(box=Box.from_dict(box), task=task, seed=0, epochs=10),
        status="error",
        error=f"{TOKEN_LANE_RULE}: geometry=causal_transformer",
    )
    assert rule_named(refusal.error or "") == TOKEN_LANE_RULE
    assert (
        quarantine(
            store,
            task,
            box,
            mechanism=TOKEN_LANE_RULE,
            test_passed=True,
            refusal=refusal,
        )
        == 1
    )
