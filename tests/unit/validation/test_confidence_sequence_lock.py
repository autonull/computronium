"""Lock: the confidence sequence holds its error rate at every look (TODO143).

The claim interval was fixed-n: `paired_comparison` bootstrapped at `n_max` and
the confirm stage built every job before the first ran, so a decisive effect
paid all ten rows. The sequence below is the pre-registered group-sequential
form (each look at `1 - alpha/looks`, the union bound holding the whole
sequence at `alpha`), and `looks=1` is the fixed-n interval.

These locks are the instrument's licence to decide early. A boundary that
misses more often than `alpha` is a broken instrument, and a boundary that
never decides is a capability gap: both fail here in a second, not in a
campaign.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from computronium.core.statistics import ConfidenceSequence, confidence_sequence

_ALPHA = 0.05
_DIFFS_SD = 0.05
_RUNS = 2_000
#: The stored digits confirm batch (`M5a`, attention geometry vs feedforward,
#: seeds 2-11): a 0.2 effect, and the reason the fixed-n interval paid 10 rows.
_DIGITS = (
    0.2889,
    0.2444,
    0.1639,
    0.2167,
    0.225,
    0.1861,
    0.1833,
    0.1972,
    0.2889,
    0.175,
)
#: The stored cifar10 confirm batch (`M5b`, pepita vs gradient): a 0.007 mean
#: under a 0.01 margin, which no interval at this n should claim.
_CIFAR10 = (
    -0.0001,
    0.0166,
    0.0035,
    0.0054,
    0.0107,
    0.0119,
    0.0012,
    0.0038,
    0.0128,
    0.0044,
)
_TOLERANCE = 0.01


def _null_runs(seed: int = 0) -> list[list[float]]:
    """Fixed-seed null sequences: paired diffs with a zero mean."""
    rng = np.random.default_rng(seed)
    return [rng.normal(0.0, _DIFFS_SD, 10).tolist() for _ in range(_RUNS)]


def _skewed_null_runs(seed: int = 7) -> list[list[float]]:
    """A bounded skewed null: the t model's coverage is measured, not assumed.

    The same spread, drawn from a Beta(2, 5) rescaled to a zero mean and the
    null's standard deviation. At the full alpha this null misses 7.65% of the
    runs, which is why the sequence spends half the alpha per look.
    """
    rng = np.random.default_rng(seed)
    scale = _DIFFS_SD / math.sqrt(2 * 5 / ((7**2) * 8))
    return [((rng.beta(2, 5, 10) - 2 / 7) * scale).tolist() for _ in range(_RUNS)]


def _misses(sequence: ConfidenceSequence) -> bool:
    return any(
        lower > 0.0 or upper < 0.0
        for lower, upper in zip(sequence.lower, sequence.upper, strict=True)
    )


def test_the_sequence_covers_at_every_look() -> None:
    """A look that excludes the true mean is the error the union bound pays for."""
    misses = sum(
        _misses(confidence_sequence(diffs, looks=10)) for diffs in _null_runs()
    )
    rate = misses / _RUNS
    assert rate <= _ALPHA + _TOLERANCE, (
        f"the sequence missed {rate:.4f} of the null runs at {_ALPHA}: an early "
        f"stop at this rate is a claim the error control does not buy"
    )


def test_a_skewed_null_covers_after_the_correction() -> None:
    """A bounded skewed null is the correction's own measurement."""
    misses = sum(
        _misses(confidence_sequence(diffs, looks=10)) for diffs in _skewed_null_runs()
    )
    rate = misses / _RUNS
    assert rate <= _ALPHA + _TOLERANCE, (
        f"the sequence missed {rate:.4f} of the skewed null runs: the half-alpha "
        f"correction no longer covers the t model's skew"
    )


def test_the_fixed_n_interval_is_the_same_primitive() -> None:
    """`looks=1` is the fixed-n interval: one look at `n_max`."""
    fixed = confidence_sequence(_DIGITS, looks=1)
    assert fixed.n == (len(_DIGITS),)
    assert fixed.level == pytest.approx(1.0 - _ALPHA / 2.0)
    sequential = confidence_sequence(_DIGITS, looks=10)
    assert sequential.lower[-1] < fixed.lower[0]
    assert sequential.upper[-1] > fixed.upper[0]


def test_a_decisive_effect_stops_before_n_max() -> None:
    """The stored digits batch decides at look 4, not at the tenth row."""
    sequence = confidence_sequence(_DIGITS, looks=10)
    decision = sequence.decided(0.01)
    assert decision is not None
    n, side = decision
    assert side == "claim"
    assert n == 4, f"the stored claim decided at look {n}: the cost model moved"


def test_a_null_claim_never_decides() -> None:
    """A 0.007 mean under a 0.01 margin is not a claim at any look."""
    assert confidence_sequence(_CIFAR10, looks=10).decided(0.01) is None


def test_a_zero_variance_sequence_never_decides() -> None:
    """Constant differences carry no spread, so they carry no decision."""
    sequence = confidence_sequence([0.5] * 10, looks=10)
    assert all(math.isinf(bound) for bound in (*sequence.lower, *sequence.upper))
    assert sequence.decided(0.01) is None


def test_the_declared_look_count_is_the_spending_denominator() -> None:
    """A look count declared before the run cannot be widened after it."""
    ten = confidence_sequence(_DIGITS, looks=10)
    twenty = confidence_sequence(_DIGITS, looks=20)
    assert twenty.level > ten.level
    assert twenty.lower[-1] < ten.lower[-1]
    assert twenty.upper[-1] > ten.upper[-1]


def test_the_sequence_replays() -> None:
    """Same differences, same look count, same interval."""
    assert confidence_sequence(_DIGITS, looks=10) == confidence_sequence(
        _DIGITS, looks=10
    )


def test_a_single_difference_is_refused() -> None:
    """One pair cannot carry a sequence: the spread is undefined."""
    with pytest.raises(ValueError, match="at least 2"):
        confidence_sequence([0.1], looks=1)
