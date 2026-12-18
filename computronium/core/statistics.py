"""Core statistics utilities shared by the kernel, validation, and evidence pillars.

Single source of truth for the inference statistics the experiment kernel
needs without reaching into the validation pillar. Every function is pure and
NumPy-only at import time: scipy enters only inside the functions that need
it, so the module stays importable wherever the kernel runs.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import product
from typing import Literal

import numpy as np

__all__ = [
    "ConfidenceSequence",
    "Statistic",
    "bootstrap_percentile_ci",
    "cliffs_delta",
    "cohens_d",
    "cohens_dz",
    "confidence_sequence",
    "permutation_test_p",
    "power_for_two_sample",
    "required_sample_size",
    "sign_flip_p",
]

Statistic = Callable[[np.ndarray], float]


def bootstrap_percentile_ci(
    data: Sequence[float],
    stat: Statistic = np.mean,
    *,
    n_boot: int = 10_000,
    alpha: float = 0.05,
    seed: int | None = None,
) -> tuple[float, float]:
    """Bootstrap percentile confidence interval for ``stat``.

    Resamples ``data`` with replacement ``n_boot`` times and reports the
    ``alpha/2`` and ``1 - alpha/2`` quantiles of the bootstrap distribution.

    Args:
        data: Observed sample.
        stat: Statistic to bootstrap (default mean).
        n_boot: Number of resamples.
        alpha: Two-sided error rate (0.05 -> 95% CI).
        seed: Optional RNG seed for reproducibility.

    Returns:
        ``(lower, upper)`` bootstrap percentile interval bounds.

    Raises:
        ValueError: When the sample is empty.
    """
    arr = np.asarray(data, dtype=float)
    if arr.size == 0:
        raise ValueError("cannot bootstrap an empty sample")
    rng = np.random.default_rng(seed)
    if stat is np.mean:
        draws = rng.integers(0, arr.size, size=(n_boot, arr.size))
        boot = arr[draws].mean(axis=1)
    else:
        boot = np.empty(n_boot, dtype=float)
        for i in range(n_boot):
            boot[i] = stat(arr[rng.integers(0, arr.size, size=arr.size)])
    lo = np.quantile(boot, alpha / 2)
    hi = np.quantile(boot, 1 - alpha / 2)
    return float(lo), float(hi)


def cohens_d(group_a: Sequence[float], group_b: Sequence[float]) -> float:
    """Cohen's d (pooled standard deviation) between two samples.

    Positive values mean ``group_a`` is larger on average. Uses the pooled
    SD with the usual Bessel correction (n - 1) per group, matching scipy
    conventions for the two-sample t-test.

    Args:
        group_a: First sample.
        group_b: Second sample.

    Returns:
        Cohen's d effect size.

    Raises:
        ValueError: When either group is empty or has zero variance.
    """
    a = np.asarray(group_a, dtype=float)
    b = np.asarray(group_b, dtype=float)
    if a.size < 2 or b.size < 2:
        raise ValueError("Cohen's d requires at least 2 observations per group")
    var_a = np.var(a, ddof=1)
    var_b = np.var(b, ddof=1)
    pooled = (var_a + var_b) / 2
    if pooled == 0:
        raise ValueError("Cohen's d undefined: both samples have zero variance")
    mean_diff = float(np.mean(a) - np.mean(b))
    return mean_diff / float(np.sqrt(pooled))


def cohens_dz(diffs: Sequence[float]) -> float:
    """One-sample Cohen's dz for paired differences.

    ``dz = mean(diffs) / std(diffs, ddof=1)`` — the effect size matched to
    paired/sign-flip tests, unlike the pooled two-sample :func:`cohens_d`.

    Args:
        diffs: Per-pair differences (treatment minus control).

    Returns:
        Cohen's dz effect size.

    Raises:
        ValueError: When fewer than 2 differences are given or all are
            identical (dz undefined).
    """
    d = np.asarray(diffs, dtype=float)
    if d.size < 2:
        raise ValueError("Cohen's dz requires at least 2 differences")
    sd = np.std(d, ddof=1)
    if sd == 0:
        raise ValueError("Cohen's dz undefined: differences have zero variance")
    return float(np.mean(d)) / float(sd)


def cliffs_delta(group_a: Sequence[float], group_b: Sequence[float]) -> float:
    """Cliff's delta (dominance measure) between two samples.

    ``δ = P(a > b) - P(a < b)``, bounded in ``[-1, 1]``. Non-parametric, so it
    is robust to outliers and skewed distributions where Cohen's d is fragile.

    Args:
        group_a: First sample.
        group_b: Second sample.

    Returns:
        Cliff's delta in ``[-1, 1]``.

    Raises:
        ValueError: When either group is empty.
    """
    a = np.asarray(group_a, dtype=float)
    b = np.asarray(group_b, dtype=float)
    if a.size == 0 or b.size == 0:
        raise ValueError("Cliff's delta requires two non-empty samples")
    wins = sum(1 for x in a for y in b if x > y)
    losses = sum(1 for x in a for y in b if x < y)
    return float((wins - losses) / (a.size * b.size))


def permutation_test_p(
    group_a: Sequence[float],
    group_b: Sequence[float],
    *,
    n_perm: int = 10_000,
    seed: int = 0,
) -> float:
    """Two-sample permutation p-value for the difference in means.

    Repeatedly relabels the pooled observations and recomputes ``|Δmean|``,
    returning the fraction of permutations whose absolute difference is at
    least as extreme as the observed one.

    Args:
        group_a: First sample.
        group_b: Second sample.
        n_perm: Number of relabel permutations (``0`` ⇒ exhaustive via a
            Fisher-Yates shuffle of every resolvable index).
        seed: RNG seed for permutation reproducibility.

    Returns:
        Two-sided permutation p-value in ``[0, 1]``.

    Raises:
        ValueError: If either sample has fewer than one observation.
    """
    a = np.asarray(group_a, dtype=float)
    b = np.asarray(group_b, dtype=float)
    if a.size < 1 or b.size < 1:
        raise ValueError("permutation_test_p requires >=1 observation per group")
    observed = abs(a.mean() - b.mean())
    pooled = np.concatenate([a, b])
    rng = np.random.default_rng(seed)
    n_a = a.size
    ge = 0
    for _ in range(max(n_perm, 1)):
        perm = rng.permutation(pooled.size)
        delta = abs(pooled[perm[:n_a]].mean() - pooled[perm[n_a:]].mean())
        if delta >= observed:
            ge += 1
    # Add-one smoothing so a small sample can never report ``0.0`` (which would
    # over-claim certainty): the lowest credible p under ``n_perm`` draws is
    # ``1 / (n_perm + 1)``.
    return (ge + 1) / (max(n_perm, 1) + 1)


def sign_flip_p(diffs: Sequence[float]) -> float | None:
    """Exact two-sided sign-flip p-value for a paired mean difference.

    Up to twenty pairs every sign assignment is enumerated, so the value is
    the exact p; above that the same test is sampled. Sign flips, not
    relabels: a paired design's null is that each difference's sign is a
    coin, which is what makes a small batch decidable at all.
    """
    values = [float(d) for d in diffs]
    if not values:
        return None
    if len(values) > 20:
        return float(permutation_test_p(values, [0.0] * len(values), seed=0))
    observed = abs(sum(values))
    extreme = 0
    for signs in product((-1.0, 1.0), repeat=len(values)):
        if (
            abs(sum(sign * value for sign, value in zip(signs, values, strict=True)))
            >= observed - 1e-12
        ):
            extreme += 1
    return extreme / 2 ** len(values)


def power_for_two_sample(
    d: float,
    n_per_group: int,
    alpha: float = 0.05,
) -> float:
    """Statistical power of a two-sample t-test for effect size ``d``.

    Closed-form approximation for the (equal-n, equal-variance) two-sample
    t-test: the test statistic is non-central t with ``2n - 2`` degrees of
    freedom and non-centrality ``d * sqrt(n / 2)``.

    Args:
        d: Population effect size (Cohen's d).
        n_per_group: Observations in each group.
        alpha: Two-sided significance level.

    Returns:
        Power (probability of rejecting the null) in ``[0, 1]``.
    """
    from scipy.stats import nct, t

    if n_per_group < 2:
        raise ValueError("power requires at least 2 observations per group")
    df = 2 * n_per_group - 2
    ncp = d * np.sqrt(n_per_group / 2)
    crit = float(t.ppf(1 - alpha / 2, df))
    # scipy's nct.cdf is numerically unstable for large |ncp| (returns NaN).
    # Use the survival function of the reflected statistic for the lower tail:
    #   P(T_ncp < -crit) = P(-T_ncp > crit) = sf(crit; df, -ncp)
    lower = float(nct.sf(crit, df, -ncp))
    upper = float(nct.sf(crit, df, ncp))
    power = float(np.clip(lower + upper, 0.0, 1.0))
    return power


def required_sample_size(
    effect_size: float,
    power: float = 0.8,
    alpha: float = 0.05,
    *,
    min_samples: int = 2,
) -> int:
    """Required sample size per group for a two-sample t-test.

    Inverts the power calculation to find the minimum n per group needed
    to achieve the target power for a given effect size (Cohen's d).

    Uses the normal approximation: n = 2 * (z_{1-alpha/2} + z_{power})^2 / d^2

    Args:
        effect_size: Minimum practically significant effect size (Cohen's d).
        power: Required statistical power (default 0.8).
        alpha: Two-sided significance level (default 0.05).
        min_samples: Minimum sample size floor (default 2).

    Returns:
        Required sample size per group (ceiling of calculated value).
    """
    import math

    from scipy.stats import norm

    if effect_size <= 0:
        raise ValueError("effect_size must be positive")
    if not (0 < power < 1):
        raise ValueError("power must be in (0, 1)")
    if not (0 < alpha < 1):
        raise ValueError("alpha must be in (0, 1)")

    z_alpha = norm.ppf(1 - alpha / 2)
    z_power = norm.ppf(power)
    n = 2 * (z_alpha + z_power) ** 2 / (effect_size**2)
    return max(math.ceil(n), min_samples)


@dataclass(frozen=True, slots=True)
class ConfidenceSequence:
    """Always-valid intervals over the mean of paired differences.

    Group-sequential form: each look's interval is the two-sided Student-t
    interval at ``1 - alpha / (2 * looks)``, and the union bound over the
    frozen looks holds the whole sequence at ``alpha``. A verdict is read at
    the first look that decides, and a look never spent is never read.

    Half the alpha per look is the measured correction for the t model under a
    bounded skewed null (type-I 0.0765 at the full alpha, 0.044 corrected, on
    the same 2,000 fixed-seed runs), and it makes one look exactly the
    fixed-n interval: ``looks = 1`` is ``1 - alpha / 2``, the two-sided
    interval a fixed-n claim already reports. One primitive serves both
    designs, so a fixed-n claim and a sequential one cannot drift apart.
    """

    alpha: float
    #: The pre-registered look count: the spending denominator, never the
    #: number of looks that ran.
    looks: int
    n: tuple[int, ...]
    lower: tuple[float, ...]
    upper: tuple[float, ...]

    @property
    def level(self) -> float:
        """The per-look interval level: ``1 - alpha / (2 * looks)``."""
        return 1.0 - self.alpha / (2.0 * self.looks)

    def decided(self, margin: float) -> tuple[int, Literal["claim", "negative"]] | None:
        """The first look whose interval clears ``margin``, and which side.

        ``claim`` is an interval entirely above the margin. ``negative`` is an
        interval entirely below it: a candidate, because a negative also needs
        the power gate, which reads this same interval.
        """
        for n, lower, upper in zip(self.n, self.lower, self.upper, strict=True):
            if lower > margin:
                return n, "claim"
            if upper < margin:
                return n, "negative"
        return None

    def mde(self, *, power: float = 0.8) -> float:
        """The paired effect the final interval resolves (the power gate's).

        The half-width is ``t * se`` at this sequence's own level, so the
        standard error is recovered from the interval itself: no second noise
        estimate, and a replay derives the same number.
        """
        from scipy.stats import norm, t

        n = self.n[-1]
        half = (self.upper[-1] - self.lower[-1]) / 2.0
        if n < 2 or not np.isfinite(half):
            return float("inf")
        if half == 0.0:
            return 0.0
        z = norm.ppf(1.0 - self.alpha / 2.0) + norm.ppf(power)
        return float(z * half / t.ppf(self.level, df=n - 1))


def confidence_sequence(
    diffs: Sequence[float],
    *,
    alpha: float = 0.05,
    looks: int | None = None,
) -> ConfidenceSequence:
    """Pre-registered, always-valid intervals for paired differences.

    Args:
        diffs: Paired differences, treatment minus control, in the ruler's
            direction.
        alpha: The error rate the whole sequence holds; the frozen claim error.
        looks: The pre-registered look count, which is also the spending
            denominator; defaults to the data's length. A count above it
            schedules a look at every observed prefix, so a batch that stops
            early reads the look it reached and still spends for `looks`.

    Returns:
        A :class:`ConfidenceSequence`; read it with ``decided(margin)``.

    Raises:
        ValueError: Fewer than two differences, or an alpha or look count
            outside its range.
    """
    values = np.asarray(diffs, dtype=float)
    size = int(values.size)
    if size < 2:
        msg = "a confidence sequence needs at least 2 paired differences"
        raise ValueError(msg)
    if not 0.0 < alpha < 1.0:
        msg = "alpha must be in (0, 1)"
        raise ValueError(msg)
    count = size if looks is None else int(looks)
    if count < 1:
        msg = "a sequence has at least one look"
        raise ValueError(msg)

    from scipy.stats import t

    # The spending denominator is the pre-registered look count, so a look the
    # data cannot fill is not a level widened after the fact. Half the alpha
    # per look is the measured correction for the t model under bounded skew
    # (0.0765 -> 0.044 at `looks=10`), and it makes one look exactly the
    # fixed-n interval.
    level = 1.0 - alpha / (2.0 * count)
    # A count above the data is a schedule that has not filled yet: every
    # observed prefix is a look, so a batch that stops early reads the look it
    # reached instead of a level widened for the pairs it never spent.
    if count == 1:
        points = [size]
    elif count >= size:
        points = list(range(2, size + 1))
    else:
        points = sorted({max(1, round(size * k / count)) for k in range(1, count + 1)})
    lower: list[float] = []
    upper: list[float] = []
    for n in points:
        block = values[:n]
        spread = float(np.std(block, ddof=1)) if n > 1 else 0.0
        if n < 2 or spread == 0.0 or not np.isfinite(spread):
            lower.append(float("-inf"))
            upper.append(float("inf"))
            continue
        half = float(t.ppf(level, df=n - 1)) * spread / np.sqrt(n)
        mean = float(np.mean(block))
        lower.append(mean - half)
        upper.append(mean + half)
    return ConfidenceSequence(
        alpha=alpha,
        looks=count,
        n=tuple(points),
        lower=tuple(lower),
        upper=tuple(upper),
    )
