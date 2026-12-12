"""Sequential seed stopping must stop early only at the family level.

The decision is a group-sequential t-interval: alpha is split across the
planned looks (Bonferroni), so stopping at the first look that excludes
zero — or fits the equivalence band — keeps the family-wise level the
fixed-count design had. These locks pin the stopping states, the look
accounting (only completed ``look_size`` blocks are judged), and the
price of peeking (the same data can stop under one planned look and not
under five).
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from computronium.validation.statistics import (
    SequentialState,
    sequential_decision,
)


def test_a_constant_positive_effect_stops_at_the_first_look() -> None:
    decision = sequential_decision([0.2] * 10, margin=0.1)
    assert decision.state is SequentialState.POSITIVE
    assert decision.look == 1
    assert decision.n == 2
    assert decision.lower == decision.upper == 0.2


def test_a_constant_zero_effect_is_equivalent() -> None:
    decision = sequential_decision([0.0] * 10, margin=0.1)
    assert decision.state is SequentialState.EQUIVALENT
    assert decision.look == 1


def test_a_constant_negative_effect_stops_negative() -> None:
    decision = sequential_decision([-0.3] * 8, margin=0.1)
    assert decision.state is SequentialState.NEGATIVE
    assert decision.look == 1


def test_only_completed_look_size_blocks_are_judged() -> None:
    # Alternating effects: every interval straddles zero and the band.
    diffs = [1.0, -1.0, 1.0, -1.0, 1.0, -1.0, 5.0]
    decision = sequential_decision(diffs, margin=0.1, look_size=2, max_looks=5)
    assert decision.state is SequentialState.CONTINUE
    assert decision.look == 3
    assert decision.n == 6  # the trailing seventh effect is not a look


def test_exhausting_the_planned_looks_is_undecided() -> None:
    diffs = [1.0, -1.0] * 5
    decision = sequential_decision(diffs, margin=0.1, look_size=2, max_looks=5)
    assert decision.state is SequentialState.UNDECIDED
    assert decision.look == 5
    assert decision.n == 10


def test_a_strong_effect_stops_before_the_seed_budget() -> None:
    diffs = [1.0, 1.2, 0.8, 1.1, 0.9, 1.3, 1.0, 0.7, 1.2, 1.1]
    decision = sequential_decision(diffs, margin=0.1, look_size=2, max_looks=5)
    assert decision.state is SequentialState.POSITIVE
    assert decision.n < len(diffs)


def test_the_alpha_split_is_the_price_of_peeking() -> None:
    # Constructed to t = 2.9 at n = 8: past the one-look critical value
    # (2.365, df 7) but short of the five-look split (3.499).
    raw = np.array([3.0, 1.0, 4.0, 1.0, 5.0, 9.0, 2.0, 6.0])
    z = (raw - raw.mean()) / raw.std(ddof=1)
    diffs = (z + 2.9 / math.sqrt(8)).tolist()
    one_look = sequential_decision(diffs, margin=0.01, look_size=8, max_looks=1)
    five_looks = sequential_decision(diffs, margin=0.01, look_size=8, max_looks=5)
    assert one_look.state is SequentialState.POSITIVE
    assert five_looks.state is SequentialState.CONTINUE
    assert five_looks.upper > one_look.upper


def test_the_interval_is_the_t_interval_at_the_split_alpha() -> None:
    from scipy.stats import t as t_dist

    decision = sequential_decision(
        [1.0, 2.0, 3.0, 4.0], margin=10.0, look_size=4, max_looks=1
    )
    crit = float(t_dist.ppf(0.975, df=3))
    se = float(np.std([1.0, 2.0, 3.0, 4.0], ddof=1) / 2.0)
    assert decision.mean == pytest.approx(2.5)
    assert decision.lower == pytest.approx(2.5 - crit * se)
    assert decision.upper == pytest.approx(2.5 + crit * se)
    # Positive takes precedence over the (here very wide) equivalence band.
    assert decision.state is SequentialState.POSITIVE


@pytest.mark.parametrize(
    "diffs",
    [
        [],
        [1.0],
        [0.1, float("nan"), 0.2, 0.3],
        [0.1, float("inf"), 0.2, 0.3],
    ],
)
def test_refuses_effects_it_cannot_judge(diffs: list[float]) -> None:
    with pytest.raises(ValueError, match="sequential_decision"):
        sequential_decision(diffs, margin=0.1)


@pytest.mark.parametrize(
    "overrides",
    [
        {"margin": 0.0},
        {"margin": -0.1},
        {"alpha": 0.0},
        {"alpha": 1.0},
        {"alpha": 1.5},
        {"max_looks": 0},
        {"look_size": 1},
    ],
)
def test_refuses_boxes_it_cannot_judge(overrides: dict[str, float]) -> None:
    kwargs: dict[str, float] = {"margin": 0.1}
    kwargs.update(overrides)
    with pytest.raises(ValueError, match="sequential_decision"):
        sequential_decision([0.1, 0.2, 0.3, 0.4], **kwargs)  # type: ignore[arg-type]
