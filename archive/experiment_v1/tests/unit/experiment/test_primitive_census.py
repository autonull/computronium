"""Every declared primitive answers; no primitive is silent (TODO118 P0/P2).

The sweep asks each axis primitive for a cell in each declared family base:
composed with a ladder knob, composed with no numeric knob, or refused by a
named rule. It also names the dynamics knobs with no measured ceiling. Ten
seconds, CPU, no cell.
"""

from __future__ import annotations

import pytest

from computronium.experiment.execution.primitive_census import (
    gap_answers,
    hpo_gaps,
    primitive_answers,
    single_family,
    stability_gaps,
)
from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis


@pytest.fixture(scope="module")
def sweep():
    from computronium.experiment.schema.seed_registries import (
        ensure_registries_seeded,
    )

    ensure_registries_seeded()
    expected = {
        (axis.value, primitive)
        for axis in StructuralAxis
        for primitive in AXES_REGISTRIES[axis].keys()  # ruff: ignore[in-dict-keys] - a registry iterates specs
    }
    return expected, primitive_answers()


def test_every_declared_primitive_answers(sweep) -> None:
    """The sweep proposes every declared primitive, not a selected subset."""
    expected, answers = sweep
    answered = {(answer.axis, answer.primitive) for answer in answers}
    assert answered == expected
    assert len(answered) == len(answers)


def test_every_refusal_names_the_rule_that_refused_it(sweep) -> None:
    """A refused primitive is a capability gap, not a silent skip."""
    _expected, answers = sweep
    for answer in answers:
        if answer.status == "refused":
            assert answer.reason
            assert answer.family is None
            assert answer.reason.startswith("void constraint:")


def test_a_composed_primitive_is_laddered_or_unimplemented(sweep) -> None:
    """A composed primitive has a knob, or its law declares none (a gap)."""
    _expected, answers = sweep
    composed = [answer for answer in answers if answer.composed]
    assert composed
    for answer in composed:
        assert answer.task is not None
        assert answer.knob is None or answer.knob_axis in {"geometry", answer.axis}


def test_a_stability_knob_has_a_ceiling_or_a_named_gap(sweep) -> None:
    """No dynamics step is silently unbounded: ceiling or pilot gap."""
    from computronium.ontology.system import stability_ceiling

    _expected, answers = sweep
    for dynamics, knob in stability_gaps(answers):
        assert stability_ceiling(dynamics, knob) is None
    laddered = {
        (answer.primitive, answer.knob.partition(".")[2])
        for answer in answers
        if answer.composed and answer.axis == "dynamics" and answer.knob
    }
    ceilinged = {("pc_alm", "beta"), ("lazy", "step_size")}
    assert laddered - ceilinged


def test_the_pc_alm_ceiling_is_the_measured_one() -> None:
    """The one measured ceiling is declared and enforced by composition."""
    from dataclasses import replace

    from computronium.experiment.kernel.compose import compose_configs
    from computronium.experiment.sec_loop import screen_coordinate
    from computronium.ontology.system import stability_ceiling

    assert stability_ceiling("pc_alm", "beta") == pytest.approx(0.2)
    assert stability_ceiling("energy_minimization", "beta") is None
    coordinate = screen_coordinate(
        {
            "substrate": "digital",
            "geometry": "feedforward",
            "dynamics": "pc_alm",
            "plasticity": "null",
            "credit": "pc_alm",
            "update": "euclidean",
        },
        "dynamics",
        "pc_alm",
    )
    at_ceiling = replace(
        coordinate,
        params={
            **coordinate.params,
            "dynamics.beta": stability_ceiling("pc_alm", "beta"),
        },
    )
    with pytest.raises(ValueError, match="stability ceiling"):
        compose_configs(
            coordinate=at_ceiling,
            geometry={},
            input_shape=(784,),
            output_dim=10,
        )


def test_the_lazy_settle_ceiling_is_the_measured_one() -> None:
    """``lazy`` diverged at 10 where 3 completed, so composition refuses 10."""
    from dataclasses import replace

    from computronium.experiment.sec_loop import _is_legal, screen_coordinate
    from computronium.experiment.sec_pilot import BASE_BOXES
    from computronium.ontology.system import stability_ceiling

    base = BASE_BOXES["vision"]
    params = {
        **dict(base.base_coordinate or {}),
        "dynamics": "lazy",
        "dynamics.step_size": 3.0,
    }
    measured = screen_coordinate(params, "dynamics", "lazy", task_id=base.task_id)
    assert _is_legal(measured, base.task_id)[0]
    ceiling = stability_ceiling("lazy", "step_size")
    assert ceiling == pytest.approx(10.0)
    at_ceiling = replace(
        measured, params={**measured.params, "dynamics.step_size": ceiling}
    )
    legal, reason = _is_legal(at_ceiling, base.task_id)
    assert not legal
    assert reason is not None and "stability ceiling" in reason
    assert stability_ceiling("energy_minimization", "step_size") is None


def test_a_dropped_metric_is_the_cells_record() -> None:
    """A diverged settle still trains: the dropped keys are its only record."""
    import math

    from computronium.experiment.kernel.evaluate import (
        EvaluationError,
        _validate_metrics_finite,
    )
    from computronium.experiment.sec_loop import screen_coordinate
    from computronium.experiment.sec_pilot import BASE_BOXES

    base = BASE_BOXES["vision"]
    coordinate = screen_coordinate(
        dict(base.base_coordinate or {}), "credit", "gradient", task_id=base.task_id
    )
    metrics = {"val_acc": 0.5, "val_loss": 2.0, "val_ppl": math.nan}
    dropped = _validate_metrics_finite(metrics, coordinate, base.task_id)
    assert dropped == ("val_ppl",)
    assert "val_ppl" not in metrics
    with pytest.raises(EvaluationError, match="non-finite training metrics"):
        _validate_metrics_finite(
            {"val_acc": 0.5, "loss": math.nan}, coordinate, base.task_id
        )


def test_every_laddered_knob_has_a_declared_sweep_domain(sweep) -> None:
    """A knob with no domain cannot be optimized: the HPO gap is named."""
    _expected, answers = sweep
    assert hpo_gaps(answers) == ()


def test_every_laddered_primitive_is_versatile(sweep) -> None:
    """A hyperparameter optimized on one family will not generalize.

    The census names a single-family primitive as a versatility gap; with no
    such gap, every laddered knob can be optimized across >=2 declared
    families (TODO118 P2).
    """
    _expected, answers = sweep
    assert single_family(answers) == ()
    for answer in answers:
        if answer.ladders:
            assert answer.versatile, (answer.axis, answer.primitive)


def test_the_gap_list_is_short_and_named(sweep) -> None:
    """The gaps are the actionable remaining work, named one by one."""
    _expected, answers = sweep
    gaps = {(answer.axis, answer.primitive) for answer in gap_answers(answers)}
    assert ("dynamics", "pc_alm") in gaps
    assert ("credit", "pc_alm") in gaps
    assert ("credit", "surrogate") in gaps
    assert len(gaps) < 20
