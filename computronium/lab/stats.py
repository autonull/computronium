"""The lab's statistics: a paired contrast and its honest verdict.

A claim needs five paired seeds, a CI that clears the task's margin, and a
p-value below alpha. Anything less is a coordinate. A negative needs the
power gate: the design could have seen the margin and did not.

The arithmetic is not reimplemented here: the bootstrap, the permutation
test, Cohen's dz, the MDE and the paired comparison are the repository's
existing, tested primitives.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = ["MIN_SEEDS", "Contrast", "margin_for", "paired_contrast"]

#: The seed floor a claim is registered at; below it a contrast is a coordinate.
MIN_SEEDS = 5
#: One percentage point of held-out accuracy, unless the task resolves less.
MARGIN = 0.01


@dataclass(frozen=True, slots=True)
class Contrast:
    """One paired effect: its ruler, its interval and what it licenses."""

    label: str
    n: int
    effect: float | None
    lo: float | None
    hi: float | None
    p_value: float | None
    mde: float | None
    verdict: Literal["claim", "coordinate", "negative"]
    floor: float | None = None
    stop: Literal["verdict", "n_max"] = "n_max"

    def to_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "n": self.n,
            "effect": self.effect,
            "lo": self.lo,
            "hi": self.hi,
            "p_value": self.p_value,
            "mde": self.mde,
            "verdict": self.verdict,
            "floor": self.floor,
            "stop": self.stop,
        }


def margin_for(task: str) -> float:
    """The smallest material effect the task's ruler resolves."""
    from computronium.experiment.registry.task_registry import get_task_registry

    resolution = get_task_registry().get(task).resolution
    return max(MARGIN, 1.0 / resolution) if resolution else MARGIN


def floor_for(task: str) -> float | None:
    """The task's chance/majority ruler: an effect is read above it."""
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    bar = primary_pass_bar(get_task_registry().get(task))
    return None if bar is None else float(bar.floor)


def _verdict(
    n: int,
    lo: float | None,
    hi: float | None,
    mde: float | None,
    margin: float,
    alpha: float,
    p_value: float | None,
) -> Literal["claim", "coordinate", "negative"]:
    if n < MIN_SEEDS or lo is None or hi is None:
        return "coordinate"
    if mde is not None and mde <= 0.0:
        # Identical paired differences carry no seed-level noise: the CI is
        # degenerate, so the arm is a single deterministic measurement
        # repeated, not evidence for a claim or a powered negative.
        return "coordinate"
    if lo > margin and (p_value is None or p_value < alpha):
        return "claim"
    if mde is not None and mde <= margin and hi < margin:
        return "negative"
    return "coordinate"


def paired_contrast(
    label: str,
    treatment: Sequence[float],
    control: Sequence[float],
    *,
    margin: float = MARGIN,
    alpha: float = 0.05,
    seed: int = 0,
    floor: float | None = None,
) -> Contrast:
    """The treatment's paired effect against the control, at matched seeds.

    Args:
        label: The axis and level the contrast names.
        treatment: Per-seed metric values for the treatment arm.
        control: Index-matched per-seed values for the control arm.
        margin: The smallest material effect at the task's ruler.
        alpha: The two-sided error rate.
        seed: The resampling seed.
        floor: The task's chance/majority ruler, when the report knows it.

    Returns:
        A :class:`Contrast`; ``verdict`` is the only claim it licenses.

    Raises:
        ValueError: The arms are not index-matched.
    """
    if len(treatment) != len(control):
        msg = (
            f"paired contrast {label!r} needs index-matched arms, "
            f"got {len(treatment)} and {len(control)}"
        )
        raise ValueError(msg)
    import numpy as np

    from computronium.validation.preregistration import paired_comparison
    from computronium.validation.statistics import bootstrap_percentile_ci

    if not treatment:
        return Contrast(
            label=label,
            n=0,
            effect=None,
            lo=None,
            hi=None,
            p_value=None,
            mde=None,
            verdict="coordinate",
        )
    diffs = [float(t) - float(c) for t, c in zip(treatment, control, strict=True)]
    n = len(diffs)
    if n >= MIN_SEEDS:
        comparison = paired_comparison(
            list(treatment),
            list(control),
            seed=seed,
            n_boot=10_000,
            n_permutations=10_000,
        )
        effect = comparison.mean_diff
        lo, hi = comparison.ci_lower, comparison.ci_upper
        p_value: float | None = comparison.p_value
        mde: float | None = comparison.mde
    else:
        lo, hi = bootstrap_percentile_ci(diffs, n_boot=10_000, alpha=alpha, seed=seed)
        effect = float(np.mean(diffs))
        p_value = None
        mde = None
    verdict = _verdict(n, lo, hi, mde, margin, alpha, p_value)
    return Contrast(
        label=label,
        n=n,
        effect=effect,
        lo=lo,
        hi=hi,
        p_value=p_value,
        mde=mde,
        verdict=verdict,
        floor=floor,
        stop="verdict" if verdict != "coordinate" else "n_max",
    )
