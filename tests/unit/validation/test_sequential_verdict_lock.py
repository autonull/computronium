"""Lock: one boundary answers the verdict, the power gate and the stop.

`SequentialComparison` is the reader between a paired difference and a
verdict. Its interval, its `n` and its `stop_reason` come from the frozen
schedule, and `resolves` reads the same boundary's width — so a claim read
at look 4 and a power gate read at `n_max` cannot describe two instruments.

A fixed-n claim (`looks=1`) is read once at the data's length and says
`n_max`; a sequential one stops at the look that decided and says
`sequential`.
"""

from __future__ import annotations

import pytest

from computronium.core.statistics import confidence_sequence
from computronium.validation.preregistration import sequential_comparison

_MARGIN = 0.01
#: A decisive paired difference: the stored digits confirm batch's shape.
_DECIDES = (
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
#: A null at the same spread: an interval that straddles the margin.
_STRADDLES = (0.05, -0.04, 0.03, -0.05, 0.02, -0.03, 0.04, -0.02, 0.01, -0.01)


def test_a_sequential_read_stops_at_the_deciding_look() -> None:
    """The decisive effect stops before the tenth pair and says so."""
    comparison = sequential_comparison(_DECIDES, looks=10, margin=_MARGIN)
    assert comparison.stop_reason == "sequential"
    assert 2 <= comparison.n < 10
    assert comparison.ci_lower > _MARGIN


def test_a_fixed_n_read_runs_its_whole_schedule() -> None:
    """`looks=1` reads the data's length and is never an early stop."""
    comparison = sequential_comparison(_DECIDES, looks=1, margin=_MARGIN)
    assert comparison.stop_reason == "n_max"
    assert comparison.n == len(_DECIDES)


def test_the_fixed_n_interval_is_the_sequence_at_one_look() -> None:
    """A fixed-n claim and a one-look sequence are one primitive."""
    comparison = sequential_comparison(_DECIDES, looks=1, margin=_MARGIN)
    boundary = confidence_sequence(_DECIDES, looks=1)
    assert comparison.ci_lower == boundary.lower[0]
    assert comparison.ci_upper == boundary.upper[0]


def test_a_null_stops_only_when_its_interval_clears() -> None:
    """A straddling interval spends the whole schedule and reads `n_max`."""
    comparison = sequential_comparison(_STRADDLES, looks=10, margin=_MARGIN)
    assert comparison.stop_reason == "n_max"
    assert comparison.n == len(_STRADDLES)
    assert comparison.decided(_MARGIN) is None
    assert comparison.ci_lower < _MARGIN < comparison.ci_upper


def test_resolves_is_the_boundary_width() -> None:
    """The power gate is `mde <= margin`, read from the same boundary."""
    comparison = sequential_comparison(_STRADDLES, looks=10, margin=_MARGIN)
    for margin in (0.0, comparison.mde / 2.0, comparison.mde, 10.0):
        assert comparison.resolves(margin) == (comparison.mde <= margin)
    assert not comparison.resolves(_MARGIN), "a null at this spread is unresolved"
    assert comparison.resolves(10.0)


def test_a_stopped_interval_is_the_look_it_reached() -> None:
    """A stopped read reports its own look, not the schedule's last one."""
    comparison = sequential_comparison(_DECIDES, looks=10, margin=_MARGIN)
    boundary = comparison.boundary
    index = boundary.n.index(comparison.n)
    assert (comparison.ci_lower, comparison.ci_upper) == (
        boundary.lower[index],
        boundary.upper[index],
    )
    assert comparison.n < boundary.n[-1]


def test_a_sequence_below_two_pairs_is_refused() -> None:
    """One pair carries no spread, so it carries no interval."""
    with pytest.raises(ValueError, match="at least 2"):
        sequential_comparison((0.3,), looks=10, margin=_MARGIN)
