"""Lock: an arm carries its own declaration, and health reads the best point.

Measured 2026-12-07: the star copied the control's ``update.step_size`` onto
every update rule. It is a gradient-relative lr for euclidean and a
per-element displacement for adam, adafactor and lion, so seven rules read at
chance against a control at 0.89. Reading each rule's own declaration, then
laddering its own range, took the update axis from 8 healthy to 15 of 17.
"""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.health import KINDS, HealthKind, health
from computronium.lab.space import Box, arm, declared_step_size


def _cell(box: Box, value: float | None, *, task: str = "digits") -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task=task, seed=0),
        status="ok" if value is not None else "error",
        metrics={} if value is None else {"val_acc": value},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
        error=None if value is not None else "raised",
    )


def test_an_update_arm_carries_its_own_declared_step() -> None:
    reference = Box(params=(("update.step_size", 0.1),))

    adam = arm(reference, "update", "adam")

    assert adam.update == "adam"
    assert adam.params_dict()["update.step_size"] == declared_step_size("adam")
    assert declared_step_size("adam") != 0.1


def test_a_non_update_arm_keeps_the_reference_knobs() -> None:
    reference = Box(params=(("update.step_size", 0.1),))

    moved = arm(reference, "plasticity", "closed_form_ridge")

    assert moved.plasticity == "closed_form_ridge"
    assert moved.params_dict() == reference.params_dict()


def test_health_reads_the_best_point_not_the_first_cell() -> None:
    reference = Box(params=(("update.step_size", 0.1),))
    rows = [
        _cell(reference, 0.90),
        _cell(
            arm(reference, "update", "adam").with_(params={"update.step_size": 1e-5}),
            0.13,
        ),
        _cell(
            arm(reference, "update", "adam").with_(params={"update.step_size": 1e-3}),
            0.94,
        ),
    ]

    found = health(rows, tasks=["digits"], axes=["update"])

    assert len(found) == 1
    assert found[0].primitive == "adam"
    assert found[0].kind == "healthy"
    assert found[0].value == 0.94


def test_each_kind_is_declared_once_with_its_flags() -> None:
    from typing import get_args

    assert set(KINDS) == set(get_args(HealthKind))
    assert sorted(spec.rank for spec in KINDS.values()) == list(range(len(KINDS)))
    assert len({spec.mark for spec in KINDS.values()}) == len(KINDS)
    assert {k for k, s in KINDS.items() if s.work} == {
        "below_bar",
        "error",
        "timeout",
        "crash",
    }
    assert {k for k, s in KINDS.items() if not s.measured} == {"instrument"}


def test_health_calls_a_chance_cell_broken() -> None:
    reference = Box(params=(("update.step_size", 0.1),))
    rows = [
        _cell(reference, 0.90),
        _cell(arm(reference, "update", "cascade_synapse"), 0.11),
    ]

    found = health(rows, tasks=["digits"], axes=["update"])

    assert found[0].kind == "below_bar"
