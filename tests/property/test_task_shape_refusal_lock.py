"""Lock W2: the composer refuses the system the declared space refuses.

The declared space refuses a system by its task shape (a token geometry on a
per-row task, conv on a flat vector), so measure never proposes it and a
refused draw spends no result. The composer asks the same question before
composing, so the refusal arrives by its rule name instead of a builder
raise inside training.

``search_space.task_refusal`` is the one home of the four rules, and
``evaluate._compose_cell`` asks it before it composes. The refusal names its
rule (``"{rule}: ..."``), and the name is one of the declared ``TASK_RULES``.

Falsified by removing the gate: the composer composes the refused system again.
"""

from __future__ import annotations

import pytest

from computronium.experiment.kernel.evaluate import (
    EvaluationError,
    _compose_cell,
    task_shape,
)
from computronium.experiment.kernel.search_space import (
    GEOMETRY_TASK_RULE,
    TASK_RULES,
    TOKEN_LANE_RULE,
    task_refusal,
)
from computronium.experiment.schema.coordinate import Coordinate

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


def _named_rule(message: str) -> str:
    name = message.partition(":")[0].strip()
    assert name in TASK_RULES
    return name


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
    assert _named_rule(refusal) == rule


def test_the_composer_refuses_the_same_system_by_name() -> None:
    coordinate = _coordinate("char_ngram", "causal_transformer")
    with pytest.raises(EvaluationError) as raised:
        _compose_cell(
            coordinate, None, task_shape("char_ngram", "cpu"), 50_000, _Task()
        )
    assert raised.value.cause == "illegal"
    assert _named_rule(str(raised.value)) == TOKEN_LANE_RULE


def test_the_composer_refuses_a_graph_system_on_a_vision_task_by_name() -> None:
    """The declared rule is asked before the builder, so its name wins."""
    coordinate = _coordinate("cifar10", "graph")
    with pytest.raises(EvaluationError) as raised:
        _compose_cell(coordinate, None, task_shape("cifar10", "cpu"), 50_000, _Cifar())
    assert raised.value.cause == "illegal"
    assert _named_rule(str(raised.value)) == GEOMETRY_TASK_RULE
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


def test_a_legal_system_keeps_its_rule_free() -> None:
    """The fixture's other half: the gate is not a blanket refusal."""
    assert (
        task_refusal(
            _coordinate("char_ngram", "feedforward"),
            task_shape("char_ngram", "cpu"),
            "char_ngram",
        )
        is None
    )
