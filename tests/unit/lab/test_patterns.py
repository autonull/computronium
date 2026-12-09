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


def test_pooled_numbers_match_the_hand_rolled_pool_to_the_last_digit() -> None:
    """Golden values captured from the hand-rolled pool before R7 deleted it.

    statsmodels' ``combine_effects`` differs only in float summation order
    (~1e-16 relative) and in reporting an unclamped I^2; every pooled
    number here must still match the hand-rolled answer.
    """
    cases = [
        (
            [
                TaskEffect("digits", 5, 0.10, 0.06, 0.14),
                TaskEffect("xor", 5, 0.11, 0.07, 0.15),
            ],
            _differences(
                digits=(0.05, 0.15, 0.10, 0.10, 0.10),
                xor=(0.06, 0.16, 0.11, 0.11, 0.11),
            ),
            (
                0.105,
                0.07921808998643934,
                0.13078191001356065,
                0.2,
                1,
                0.654720846018577,
                0.0,
            ),
        ),
        (
            [
                TaskEffect("digits", 5, 0.20, 0.19, 0.21),
                TaskEffect("xor", 5, -0.20, -0.21, -0.19),
            ],
            _differences(
                digits=(0.19, 0.20, 0.20, 0.20, 0.21),
                xor=(-0.19, -0.20, -0.20, -0.20, -0.21),
            ),
            (
                0.0,
                -0.005156382002712128,
                0.005156382002712128,
                8000.0,
                1,
                0.0,
                0.999875,
            ),
        ),
        (
            [
                TaskEffect("a", 5, 0.03, 0.0, 0.06),
                TaskEffect("b", 5, 0.09, 0.03, 0.15),
                TaskEffect("c", 4, 0.05, 0.0, 0.10),
            ],
            _differences(
                a=(0.01, 0.05, 0.03, 0.03, 0.03),
                b=(0.07, 0.11, 0.09, 0.09, 0.09),
                c=(0.02, 0.08, 0.05, 0.05),
            ),
            (
                0.05882352941176471,
                0.049577542357012144,
                0.06806951646651728,
                45.58823529411765,
                2,
                1.2607834114611312e-10,
                0.9561290322580646,
            ),
        ),
    ]
    for effects, differences, (pooled, lo, hi, q, df, p, i2) in cases:
        pattern = pool("x", effects, differences)
        assert pattern.pooled == pytest.approx(pooled, rel=1e-9, abs=1e-12)
        assert pattern.lo == pytest.approx(lo, rel=1e-9, abs=1e-12)
        assert pattern.hi == pytest.approx(hi, rel=1e-9, abs=1e-12)
        assert pattern.q == pytest.approx(q, rel=1e-9, abs=1e-12)
        assert pattern.df == df
        assert pattern.p_heterogeneity == pytest.approx(p, rel=1e-9, abs=1e-12)
        assert pattern.i2 == pytest.approx(i2, rel=1e-9, abs=1e-12)


def test_one_task_is_not_a_pattern() -> None:
    pooled = pool(
        "substrate=analog",
        [TaskEffect("digits", 5, 0.10, 0.06, 0.14)],
        _differences(digits=(0.09, 0.10, 0.11, 0.10, 0.10)),
    )

    assert pooled.verdict == "single-task"
