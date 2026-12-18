"""Lock W2: the composer refuses the system the declared space refuses.

The declared space refuses a system by its task shape (a token geometry on a
per-row task, conv on a flat vector), so measure never proposes it and a
refused draw spends no result. The composer asks the same question before
composing, so the refusal arrives by its rule name instead of a builder
raise inside training.

``search_space.task_refusal`` is the one home of the declared rules, and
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
    BATCHED_GRAPH_SPIKE_RULE,
    GEOMETRY_TASK_RULE,
    TASK_RULES,
    TOKEN_LANE_RULE,
    task_refusal,
)
from computronium.experiment.schema.coordinate import Coordinate

REFUSED = (
    ("char_ngram", "conv", GEOMETRY_TASK_RULE),
    ("char_ngram", "causal_transformer", TOKEN_LANE_RULE),
    ("cartpole", "conv", GEOMETRY_TASK_RULE),
    ("cartpole", "causal_transformer", TOKEN_LANE_RULE),
    ("dvs_gestures", "conv", GEOMETRY_TASK_RULE),
    ("dvs_gestures", "causal_transformer", TOKEN_LANE_RULE),
    ("xor", "conv", GEOMETRY_TASK_RULE),
    ("xor", "graph", GEOMETRY_TASK_RULE),
    ("digits", "graph", GEOMETRY_TASK_RULE),
)


class _Task:
    name = "char_ngram"


class _Cifar:
    name = "cifar10"


def _named_rule(message: str) -> str:
    name = message.partition(":")[0].strip()
    assert name in TASK_RULES
    return name


def _coordinate(
    task: str,
    geometry: str,
    *,
    credit: str = "gradient",
    dynamics: str = "instantaneous",
    plasticity: str = "null",
) -> Coordinate:
    return Coordinate(
        substrate="digital",
        geometry=geometry,
        dynamics=dynamics,
        plasticity=plasticity,
        credit=credit,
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


def test_a_void_cross_axis_pairing_is_refused_by_name() -> None:
    """Cross-axis void constraints refuse at the planner, not in a worker.

    Measured 2026-12-12 (TODO135 C2/C3): surrogate-off-routing,
    thermodynamic-on-instantaneous and readout-replacing-plasticity x
    gradient cells died in workers as ``illegal`` errors; the correct
    pairings train (probe-verified on xor). Measured 2026-12-15:
    digits / routing / random_projections returned an all-zero
    pseudo-gradient for 31 weights; the layered FA chain cannot span a
    gated mixture, and gradient on the same routing geometry is legal.
    """
    surrogate = task_refusal(
        _coordinate("xor", "feedforward", credit="surrogate"),
        task_shape("xor", "cpu"),
        "xor",
    )
    assert surrogate is not None and "surrogate" in surrogate

    routing_credit = task_refusal(
        _coordinate("digits", "routing", credit="random_projections"),
        task_shape("digits", "cpu"),
        "digits",
    )
    assert (
        routing_credit is not None
        and "routing_geometry_random_projections" in routing_credit
    )
    assert (
        task_refusal(
            _coordinate("digits", "routing", credit="gradient"),
            task_shape("digits", "cpu"),
            "digits",
        )
        is None
    )

    thermo = task_refusal(
        _coordinate("xor", "feedforward", credit="thermodynamic_contrast"),
        task_shape("xor", "cpu"),
        "xor",
    )
    assert thermo is not None and "thermodynamic" in thermo

    readout = task_refusal(
        _coordinate("xor", "feedforward", plasticity="conflict_adaptive"),
        task_shape("xor", "cpu"),
        "xor",
    )
    assert readout is not None and "readout" in readout

    diffusion = task_refusal(
        _coordinate("xor", "feedforward", dynamics="diffusion"),
        task_shape("xor", "cpu"),
        "xor",
    )
    assert diffusion is not None and "diffusion" in diffusion


def test_nca_and_spatial_lattice_consume_flat_tasks() -> None:
    """TODO136 C5: the rank>=3 rule was wrong for nca/spatial_lattice.

    Measured 2026-12-12 (``scripts/probes/todo136_refusal_settle_probes.py``):
    bypassed, both train on xor/char_ngram — nca reshapes the flat vector
    onto its grid, a spatial lattice projects any input width onto its
    sites — while conv dies in training on the same tasks, so the rule
    now applies to conv only.
    """
    for task in ("xor", "char_ngram"):
        for geometry in ("nca", "spatial_lattice"):
            refusal = task_refusal(
                _coordinate(task, geometry), task_shape(task, "cpu"), task
            )
            assert refusal is None, (task, geometry, refusal)


def test_a_pixel_geometry_keeps_a_pixel_task_legal() -> None:
    """A (C, H, W) sample is a pixel grid; the rank==3 rule is not a blanket.

    Measured 2026-12-15: dvs_gestures' (20, 2, 32, 32) event stream is
    flattened to a 3-D batch by its loader and died in patch embed and conv;
    the rank-3 tasks stay legal for both geometries, and feedforward stays
    legal on the event stream.
    """
    for task, geometry in (
        ("digits", "conv"),
        ("cifar10", "causal_transformer"),
        ("dvs_gestures", "feedforward"),
    ):
        refusal = task_refusal(
            _coordinate(task, geometry), task_shape(task, "cpu"), task
        )
        assert refusal is None, (task, geometry, refusal)


SETTLE_LEGAL = (
    ("diffusion", "recurrent", "temporal_trace"),
    ("error_predictive_coding", "feedforward", "local_goodness"),
    ("predictive_settling", "feedforward", "local_goodness"),
    ("spike_integration", "feedforward", "temporal_trace"),
    ("pc_alm", "feedforward", "pc_alm"),
)


@pytest.mark.parametrize(("dynamics", "geometry", "credit"), SETTLE_LEGAL)
def test_settle_dynamics_have_a_legal_pairing(
    dynamics: str, geometry: str, credit: str
) -> None:
    """TODO136 C6: one legal pairing per settle dynamics on digits.

    The pairing trains (probe-verified on digits at a 4-batch budget);
    the startup pairing (reference credit/geometry) is refused by name.
    """
    legal = task_refusal(
        _coordinate("digits", geometry, credit=credit, dynamics=dynamics),
        task_shape("digits", "cpu"),
        "digits",
    )
    assert legal is None, (dynamics, geometry, credit, legal)
    startup = task_refusal(
        _coordinate("digits", "feedforward", credit="gradient", dynamics=dynamics),
        task_shape("digits", "cpu"),
        "digits",
    )
    assert startup is not None, dynamics


def test_the_correct_pairings_stay_legal() -> None:
    assert (
        task_refusal(
            _coordinate("xor", "routing", credit="surrogate"),
            task_shape("xor", "cpu"),
            "xor",
        )
        is None
    )
    assert (
        task_refusal(
            _coordinate(
                "xor",
                "feedforward",
                credit="thermodynamic_contrast",
                dynamics="energy_minimization",
            ),
            task_shape("xor", "cpu"),
            "xor",
        )
        is None
    )


def test_spike_integration_refuses_a_batched_graph_target() -> None:
    coordinate = _coordinate(
        "graph_classification",
        "graph",
        dynamics="spike_integration",
        credit="target_inversion",
    )
    refusal = task_refusal(
        coordinate, task_shape("graph_classification", "cpu"), "graph_classification"
    )
    assert refusal is not None
    assert _named_rule(refusal) == BATCHED_GRAPH_SPIKE_RULE


def test_spike_integration_keeps_a_node_graph_target() -> None:
    coordinate = _coordinate(
        "pubmed",
        "graph",
        dynamics="spike_integration",
        credit="target_inversion",
    )
    assert task_refusal(coordinate, task_shape("pubmed", "cpu"), "pubmed") is None
