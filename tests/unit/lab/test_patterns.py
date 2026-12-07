"""Lock: a slice is a slice, and a pattern is a pooled statement.

Measured 2026-12-07: a `levels` block replaced the whole design, so naming
one axis silently emptied the other five (no other axis had a move to run).
The slice must merge: named axes are restricted, the rest keep every value.
"""

from __future__ import annotations

import pytest

from computronium.lab.cli import _levels
from computronium.lab.config import LabConfig
from computronium.lab.patterns import TaskEffect, pool


def test_a_slice_restricts_one_axis_and_keeps_the_rest() -> None:
    full = _levels(LabConfig(), "digits")
    sliced = _levels(LabConfig(levels={"substrate": ["digital"]}), "digits")

    assert sliced["substrate"] == ["digital"]
    assert sliced["geometry"] == full["geometry"]
    assert sliced["credit"] == full["credit"]


def test_a_slice_refuses_an_unregistered_value() -> None:
    with pytest.raises(ValueError, match="unknown substrate"):
        _levels(LabConfig(levels={"substrate": ["not-a-substrate"]}), "digits")


def _differences(**arms: tuple[float, ...]) -> dict[str, list[float]]:
    return {label: list(values) for label, values in arms.items()}


def test_a_consistent_effect_pools() -> None:
    effects = [
        TaskEffect("digits", 5, 0.10, 0.06, 0.14),
        TaskEffect("xor", 5, 0.11, 0.07, 0.15),
    ]
    pooled = pool(
        "substrate=analog",
        effects,
        _differences(
            digits=(0.05, 0.15, 0.10, 0.10, 0.10),
            xor=(0.06, 0.16, 0.11, 0.11, 0.11),
        ),
    )

    assert pooled.verdict == "consistent"
    assert pooled.i2 == 0.0
    assert pooled.lo < pooled.pooled < pooled.hi


def test_a_zero_variance_arm_cannot_dominate() -> None:
    """An arm with identical differences has no noise estimate: it is dropped."""
    pooled = pool(
        "substrate=analog",
        [
            TaskEffect("digits", 5, 0.10, 0.06, 0.14),
            TaskEffect("xor", 5, 0.12, 0.12, 0.12),
        ],
        _differences(
            digits=(0.09, 0.11, 0.10, 0.10, 0.10),
            xor=(0.12, 0.12, 0.12, 0.12, 0.12),
        ),
    )

    assert pooled.verdict == "single-task"
    assert pooled.q == 0.0


def test_a_reversed_effect_is_task_dependent() -> None:
    effects = [
        TaskEffect("digits", 5, 0.20, 0.19, 0.21),
        TaskEffect("xor", 5, -0.20, -0.21, -0.19),
    ]
    pooled = pool(
        "substrate=analog",
        effects,
        _differences(
            digits=(0.19, 0.20, 0.20, 0.20, 0.21),
            xor=(-0.19, -0.20, -0.20, -0.20, -0.21),
        ),
    )

    assert pooled.verdict == "task-dependent"
    assert pooled.i2 > 0.5
    assert pooled.p_heterogeneity < 0.05


def test_one_task_is_not_a_pattern() -> None:
    pooled = pool(
        "substrate=analog",
        [TaskEffect("digits", 5, 0.10, 0.06, 0.14)],
        _differences(digits=(0.09, 0.10, 0.11, 0.10, 0.10)),
    )

    assert pooled.verdict == "single-task"
