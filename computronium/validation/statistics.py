"""Pure inference statistics for the experiment reporter (architecture §7.1).

Implements the small, dependency-free statistics surface the reporter and the
nightly gate need: bootstrap confidence intervals (percentile + bias-corrected
and accelerated BCa), two-sample effect sizes (Cohen's d, Cliff's δ),
Benjamini-Hochberg FDR control, a two-sample power estimate, and a
group-sequential seed-stopping decision for paired per-seed effects.

The shared primitives — bootstrap percentile intervals, paired and unpaired
effect sizes, permutation tests, and power — live in
``computronium.core.statistics`` and are re-exported here so the validation
pillar and the kernel cannot drift apart. Every function is pure and
NumPy-only so the module stays trivially testable and runs anywhere
(including the overnight smoke rail). Hypothesis-based property tests and
golden values live in ``tests/unit/validation/``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from typing import TYPE_CHECKING

import numpy as np

from computronium.core.statistics import (
    Statistic,
    bootstrap_percentile_ci,
    cliffs_delta,
    cohens_d,
    cohens_dz,
    permutation_test_p,
    power_for_two_sample,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = [
    "SequentialDecision",
    "SequentialState",
    "Statistic",
    "benjamini_hochberg",
    "bootstrap_bca_ci",
    "bootstrap_ci",
    "bootstrap_percentile_ci",
    "cliffs_delta",
    "cohens_d",
    "cohens_dz",
    "fisher_exact_p_one_sided",
    "permutation_test_p",
    "power_for_two_sample",
    "sequential_decision",
    "spearman_rho",
]


def bootstrap_bca_ci(  # ruff: ignore[too-many-locals]
    data: Sequence[float],
    stat: Statistic = np.mean,
    *,
    n_boot: int = 10_000,
    alpha: float = 0.05,
    seed: int | None = None,
) -> tuple[float, float]:
    """Bias-corrected and accelerated (BCa) bootstrap confidence interval.

    BCa corrects the percentile interval for both median bias (via the bias
    correction ``z0``) and skew (via the acceleration ``a`` estimated from
    leave-one-out jackknife). Preferred over the plain percentile interval for
    skewed statistics such as ratios and time measurements.

    Args:
        data: Observed sample.
        stat: Statistic to bootstrap.
        n_boot: Number of resamples.
        alpha: Two-sided error rate.
        seed: Optional RNG seed for reproducibility.

    Returns:
        ``(lower, upper)`` BCa interval bounds.
    """
    arr = np.asarray(data, dtype=float)
    n = arr.size
    if n == 0:
        raise ValueError(  # descriptive message is the public API
            "cannot bootstrap an empty sample"
        )
    rng = np.random.default_rng(seed)
    boot = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        resample = arr[rng.integers(0, n, size=n)]
        boot[i] = stat(resample)

    observed = stat(arr)
    theta_hat = np.asarray(observed, dtype=float)
    if not np.isfinite(theta_hat) or boot.size == 0:
        raise ValueError(  # descriptive message is the public API
            f"statistic returned non-finite value {observed!r}"
        )

    from scipy.stats import norm

    z0 = norm.ppf((np.sum(boot < observed) + np.sum(boot == observed) / 2) / n_boot)
    z0 = float(np.clip(z0, -10, 10))

    jack = np.empty(n, dtype=float)
    for i in range(n):
        leave_out = np.delete(arr, i)
        jack[i] = stat(leave_out)
    mean_jack = np.mean(jack)
    num = np.sum((mean_jack - jack) ** 3)
    den = np.sum((mean_jack - jack) ** 2)
    a = 0.0 if den == 0 else float(num / (6 * den**1.5))
    a = float(np.clip(a, -0.5, 0.5))

    z_alpha = float(norm.ppf(alpha / 2))
    z_1_minus = -z_alpha

    def _adjust(z0z: float) -> float:
        num = z0 + z0z
        den = 1 - a * (z0 + z0z)
        return float(norm.cdf(z0 + num / den))

    lo_q = _adjust(z_alpha)
    hi_q = _adjust(z_1_minus)
    return float(np.quantile(boot, lo_q)), float(np.quantile(boot, hi_q))


def bootstrap_ci(
    data: Sequence[float],
    stat: Statistic = np.mean,
    *,
    n_boot: int = 10_000,
    alpha: float = 0.05,
    method: str = "percentile",
    seed: int | None = None,
) -> tuple[float, float]:
    """Dispatch to the requested bootstrap interval method.

    Args:
        data: Observed sample.
        stat: Statistic to bootstrap.
        n_boot: Number of resamples.
        alpha: Two-sided error rate.
        method: ``"percentile"`` or ``"bca"``.
        seed: Optional RNG seed.

    Returns:
        ``(lower, upper)`` interval bounds.

    Raises:
        ValueError: For an unknown ``method``.
    """
    if method == "percentile":
        return bootstrap_percentile_ci(
            data, stat, n_boot=n_boot, alpha=alpha, seed=seed
        )
    if method == "bca":
        return bootstrap_bca_ci(data, stat, n_boot=n_boot, alpha=alpha, seed=seed)
    raise ValueError(  # descriptive message is the public API
        f"unknown bootstrap method {method!r} (use 'percentile'|'bca')"
    )


def benjamini_hochberg(p_values: Sequence[float]) -> list[float]:
    """Apply Benjamini-Hochberg FDR control to a list of p-values.

    Returns the q-values (adjusted p-values) in the same order as the input.
    A comparison is significant at FDR ``q`` when ``q_value <= q``.

    Args:
        p_values: Raw p-values (one per comparison).

    Returns:
        Adjusted q-values, same order as input.

    Raises:
        ValueError: For negative or out-of-range p-values.
    """
    ps = np.asarray(p_values, dtype=float)
    if np.any((ps < 0) | (ps > 1)):
        raise ValueError(  # descriptive message is the public API
            "p-values must lie in [0, 1]"
        )
    n = ps.size
    if n == 0:
        return []
    order = np.argsort(ps, kind="stable")
    ranked = np.arange(1, n + 1)
    adjusted = ps[order] * n / ranked
    # Enforce monotonicity from the largest p-value down.
    for i in range(n - 2, -1, -1):
        adjusted[i] = min(adjusted[i], adjusted[i + 1])
    q = np.empty_like(adjusted)
    q[order] = np.minimum(adjusted, 1.0)
    return q.tolist()


def fisher_exact_p_one_sided(
    failures_treatment: int, failures_control: int, arm_size: int
) -> float:
    """Exact one-sided Fisher p-value that the control fails more often.

    Conditional on the observed total failure count, the control's failure
    count follows a hypergeometric distribution; the p-value is the
    probability of drawing at least ``failures_control`` failures into the
    control arm. Exact rational arithmetic (no scipy dependency).

    Args:
        failures_treatment: Seeds in the treatment arm failing the event.
        failures_control: Seeds in the control arm failing the event.
        arm_size: Per-arm seed count.

    Returns:
        P(control failures >= observed | margins), in [0, 1].
    """
    if not 0 <= failures_treatment <= arm_size or not 0 <= failures_control <= arm_size:
        raise ValueError("failure counts must lie within [0, arm_size]")
    total_failures = failures_treatment + failures_control
    total = 2 * arm_size
    p = Fraction(0)
    for k in range(failures_control, min(total_failures, arm_size) + 1):
        if total_failures - k > arm_size:
            continue
        p += Fraction(
            math.comb(total_failures, k)
            * math.comb(total - total_failures, arm_size - k),
            math.comb(total, arm_size),
        )
    return float(p)


def _average_ranks(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="stable")
    ranks = np.empty(values.size, dtype=float)
    sorted_vals = values[order]
    i = 0
    while i < values.size:
        j = i
        while j + 1 < values.size and sorted_vals[j + 1] == sorted_vals[i]:
            j += 1
        ranks[order[i : j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return ranks


def spearman_rho(a: Sequence[float], b: Sequence[float]) -> float:
    """Spearman rank correlation with average ranks for ties.

    Constant inputs (zero rank variance) return 0.0 rather than NaN — the
    TODO25 surrogate comparison degenerates to "no measured association"
    under saturation, not an error.
    """
    if len(a) != len(b):
        raise ValueError("spearman_rho requires equal-length inputs")
    if len(a) < 2:
        raise ValueError("spearman_rho requires at least 2 points")
    ra, rb = (
        _average_ranks(np.asarray(a, dtype=float)),
        _average_ranks(np.asarray(b, dtype=float)),
    )
    da, db = ra - ra.mean(), rb - rb.mean()
    denom = float(np.sqrt((da**2).sum() * (db**2).sum()))
    if denom == 0.0:
        return 0.0
    return float((da * db).sum() / denom)


class SequentialState(StrEnum):
    """Where a sequential seed decision stopped."""

    CONTINUE = "continue"
    POSITIVE = "positive"
    NEGATIVE = "negative"
    EQUIVALENT = "equivalent"
    UNDECIDED = "undecided"


@dataclass(frozen=True, slots=True)
class SequentialDecision:
    """One sequential look's verdict over paired per-seed effects.

    ``lower``/``upper`` are the Bonferroni-adjusted interval at this look:
    alpha is split across the planned looks, so the family of intervals
    covers simultaneously at level ``alpha`` whichever look stops.
    """

    state: SequentialState
    look: int
    n: int
    mean: float
    lower: float
    upper: float


def _validate_sequential_box(
    arr: np.ndarray, margin: float, alpha: float, max_looks: int, look_size: int
) -> None:
    """Refuse a sequential box whose level or looks cannot be judged."""
    if arr.size == 0:
        raise ValueError(
            "sequential_decision requires at least one effect"
        )  # descriptive message is the public API
    if not np.all(np.isfinite(arr)):
        raise ValueError(
            "sequential_decision requires finite effects"
        )  # descriptive message is the public API
    if margin <= 0:
        raise ValueError(
            "sequential_decision requires a positive margin"
        )  # descriptive message is the public API
    if not 0.0 < alpha < 1.0:
        raise ValueError(
            "sequential_decision requires alpha in (0, 1)"
        )  # descriptive message is the public API
    if max_looks < 1:
        raise ValueError(
            "sequential_decision requires at least one look"
        )  # descriptive message is the public API
    if look_size < 2:
        raise ValueError(
            "sequential_decision requires look_size >= 2"
        )  # descriptive message is the public API
    if arr.size < look_size:
        raise ValueError(
            "sequential_decision requires at least look_size effects"
        )  # descriptive message is the public API


def _look_state(
    lower: float, upper: float, margin: float, look: int, max_looks: int
) -> SequentialState:
    """One look's verdict, in precedence order (see ``sequential_decision``)."""
    if lower > 0.0:
        return SequentialState.POSITIVE
    if upper < 0.0:
        return SequentialState.NEGATIVE
    if lower >= -margin and upper <= margin:
        return SequentialState.EQUIVALENT
    return SequentialState.CONTINUE if look < max_looks else SequentialState.UNDECIDED


def sequential_decision(
    diffs: Sequence[float],
    *,
    margin: float,
    alpha: float = 0.05,
    max_looks: int = 5,
    look_size: int = 2,
) -> SequentialDecision:
    """Stop or continue seed replication at planned looks (group-sequential).

    Paired per-seed effects are judged at looks of ``look_size`` new seeds,
    up to ``max_looks`` looks. Each look's t-interval uses
    ``alpha / max_looks``, so peeking at the planned looks keeps the
    family-wise level at ``alpha``; the fixed-count alternative decided in
    advance needed no correction, and this is its price.

    Per look, in precedence order: interval above 0 is ``positive`` (stop),
    below 0 is ``negative`` (stop), inside ``(-margin, margin)`` is
    ``equivalent`` (stop). An inconclusive look is ``continue`` while
    planned looks remain — including when the supplied effects run out at
    that look, which is the caller's cue to measure the next block — and
    ``undecided`` once the planned looks are exhausted.

    Args:
        diffs: Paired per-seed effects in measurement order.
        margin: Equivalence band half-width, in effect units.
        alpha: Family-wise two-sided level across the planned looks.
        max_looks: Planned look count the alpha split is computed over.
        look_size: New seeds per look (at least 2, for a t-interval).

    Returns:
        The stopping decision and the interval it was taken on.

    Raises:
        ValueError: For a non-positive margin, alpha outside (0, 1),
            ``max_looks`` below 1, ``look_size`` below 2, fewer than
            ``look_size`` effects, or a non-finite effect.
    """
    arr = np.asarray(diffs, dtype=float)
    _validate_sequential_box(arr, margin, alpha, max_looks, look_size)

    from scipy.stats import t as t_dist

    looks_available = min(max_looks, arr.size // look_size)
    decision: SequentialDecision | None = None
    for look in range(1, looks_available + 1):
        sample = arr[: look * look_size]
        mean = float(sample.mean())
        se = float(sample.std(ddof=1) / math.sqrt(sample.size))
        crit = float(t_dist.ppf(1 - alpha / (2 * max_looks), df=sample.size - 1))
        lower, upper = mean - crit * se, mean + crit * se
        state = _look_state(lower, upper, margin, look, max_looks)
        decision = SequentialDecision(
            state=state,
            look=look,
            n=int(sample.size),
            mean=mean,
            lower=float(lower),
            upper=float(upper),
        )
        if state is not SequentialState.CONTINUE:
            return decision
    if decision is None:  # unreachable: look_size <= arr.size guarantees one look
        raise RuntimeError("sequential_decision evaluated no look")
    return decision
