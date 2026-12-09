"""Cross-task patterns: does one axis's effect hold, or depend on the task?

One task gives a coordinate. Several tasks at matched boxes give a *pattern*:
a fixed-effect pool of the per-task paired effects, with Cochran's Q and I^2
as the heterogeneity ruler. A high I^2 says the axis's advantage is
task-dependent, which is the finding — not noise to average away.

Each task is read on its own ruler and its effect is divided by its own
margin, so the pool's unit is one material effect and a store that mixes
rulers still pools.

This layer reads the store; it never runs a cell and never claims. A claim
stays the pre-registered paired contrast at one task (``stats.paired_contrast``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from computronium.lab.cell import CellResult
    from computronium.lab.space import Box

__all__ = ["Pattern", "TaskEffect", "patterns", "pool", "render"]

PatternVerdict = Literal["consistent", "task-dependent", "single-task"]

#: I^2 above this is read as task-dependent; it is the standard rough ruler,
#: not a significance test (the Q p-value is reported alongside).
I2_THRESHOLD = 0.5


class _Homogeneity(Protocol):
    """The part of statsmodels' homogeneity result this lab reads."""

    pvalue: float


class _Combined(Protocol):
    """The fixed-effect surface of statsmodels' ``CombineResults``."""

    mean_effect_fe: float
    sd_eff_w_fe: float
    q: float
    i2: float

    def test_homogeneity(self) -> _Homogeneity: ...


@dataclass(frozen=True, slots=True)
class TaskEffect:
    """One task's paired effect for one axis value."""

    task: str
    n: int
    effect: float
    lo: float
    hi: float


@dataclass(frozen=True, slots=True)
class Pattern:
    """One axis value across tasks: its pooled effect and heterogeneity.

    The pooled effect and its interval are in units of each task's margin,
    so a task measured on ``val_acc`` and one on ``mean_reward`` pool into
    one material-effect statement.
    """

    label: str
    effects: tuple[TaskEffect, ...]
    pooled: float
    lo: float
    hi: float
    q: float
    df: int
    p_heterogeneity: float
    i2: float
    verdict: PatternVerdict

    def to_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "pooled": self.pooled,
            "lo": self.lo,
            "hi": self.hi,
            "q": self.q,
            "df": self.df,
            "p_heterogeneity": self.p_heterogeneity,
            "i2": self.i2,
            "verdict": self.verdict,
            "tasks": [
                {
                    "task": effect.task,
                    "n": effect.n,
                    "effect": effect.effect,
                    "lo": effect.lo,
                    "hi": effect.hi,
                }
                for effect in self.effects
            ],
        }


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _variance(values: Sequence[float]) -> float:
    """Unbiased per-seed variance; zero is clamped for the weight."""
    if len(values) < 2:
        return 0.0
    mean = _mean(values)
    return sum((value - mean) ** 2 for value in values) / (len(values) - 1)


def pool(
    label: str,
    effects: Sequence[TaskEffect],
    differences: Mapping[str, Sequence[float]],
    *,
    alpha: float = 0.05,
) -> Pattern:
    """Pool per-task effects by inverse variance; test heterogeneity.

    The pooled interval is a fixed-effect t interval on the within-task
    degrees of freedom. Cochran's Q asks whether the task effects differ by
    more than their own noise; I^2 is the share of that spread Q cannot
    explain. A single task is not a pattern: it is returned as ``single-task``.

    The pooling itself is ``statsmodels``' ``combine_effects`` (R7, the one
    statistics implementation); the lab keeps only its interval policy —
    the t critical value on within-task degrees of freedom — and the
    zero-variance drop above it. Verified against the hand-rolled pool it
    replaced: pooled, Q, p and I^2 identical to ~1e-16 (summation order),
    with I^2 clamped at zero as before.
    """
    import numpy as np
    from scipy import stats
    from statsmodels.stats.meta_analysis import combine_effects

    if not effects:
        msg = f"pattern {label!r} has no task effects"
        raise ValueError(msg)
    if len(effects) == 1:
        only = effects[0]
        return Pattern(
            label=label,
            effects=tuple(effects),
            pooled=only.effect,
            lo=only.lo,
            hi=only.hi,
            q=0.0,
            df=0,
            p_heterogeneity=1.0,
            i2=0.0,
            verdict="single-task",
        )
    weights: list[float] = []
    informative: list[TaskEffect] = []
    for effect in effects:
        variance = _variance(differences[effect.task]) / max(1, effect.n)
        if variance <= 0.0:
            # Identical paired differences carry no noise estimate, so an
            # inverse-variance pool cannot weight them. Including them would
            # let a degenerate arm dominate Q and call any spread
            # "task-dependent"; dropping them is the honest reading.
            continue
        informative.append(effect)
        weights.append(1.0 / variance)
    if len(informative) < 2:
        only = informative[0] if informative else effects[0]
        return Pattern(
            label=label,
            effects=tuple(effects),
            pooled=only.effect,
            lo=only.lo,
            hi=only.hi,
            q=0.0,
            df=0,
            p_heterogeneity=1.0,
            i2=0.0,
            verdict="single-task",
        )
    variances = [1.0 / weight for weight in weights]
    combined = cast(
        "_Combined",
        combine_effects(
            np.array([effect.effect for effect in informative]),
            np.array(variances),
            alpha=alpha,
        ),
    )
    pooled = float(combined.mean_effect_fe)
    se = float(combined.sd_eff_w_fe)
    q = float(combined.q)
    p_heterogeneity = float(combined.test_homogeneity().pvalue)
    df = sum(effect.n for effect in informative) - len(informative)
    critical = float(stats.t.ppf(1.0 - alpha / 2.0, max(1, df)))
    i2 = max(0.0, float(combined.i2))
    verdict: PatternVerdict = (
        "task-dependent"
        if i2 > I2_THRESHOLD or p_heterogeneity < alpha
        else "consistent"
    )
    return Pattern(
        label=label,
        effects=tuple(effects),
        pooled=pooled,
        lo=pooled - critical * se,
        hi=pooled + critical * se,
        q=q,
        df=len(informative) - 1,
        p_heterogeneity=p_heterogeneity,
        i2=i2,
        verdict=verdict,
    )


def patterns(
    results: Iterable[CellResult],
    tasks: Sequence[str],
    references: Mapping[str, Box],
    metric: str | None = None,
    *,
    alpha: float = 0.05,
) -> tuple[list[Pattern], tuple[tuple[str, str], ...]]:
    """Every axis value measured on at least one task, pooled across tasks.

    Each task is read on its own ruler (``val_acc`` beside ``mean_reward``)
    and its effect is divided by its own margin, so the pool's unit is one
    material effect and a mixed-ruler store pools instead of emptying. A
    caller's ``metric`` overrides every task's ruler.

    A task whose control sits at the ruler's ceiling is skipped, and says why:
    an effect measured against a saturated control can only be ≤ 0, so pooling
    it would bias every move downward and read as noise. That is a task
    defect for the design, not a property of the axis (measured 2026-12-07:
    xor's reference reaches 1.0000 at its floor, so all six moves measure
    0.0000 there).

    Returns:
        The pooled patterns and the ``(task, reason)`` pairs that were skipped.
    """
    from computronium.lab.report import paired_differences, ruler_for
    from computronium.lab.stats import floor_for, margin_for

    stored = list(results)
    by_label: dict[str, list[TaskEffect]] = {}
    differences: dict[str, dict[str, list[float]]] = {}
    skipped: list[tuple[str, str]] = []
    for task in tasks:
        reference = references.get(task)
        if reference is None:
            skipped.append((task, "no reference box recorded"))
            continue
        ruler = ruler_for(stored, task, metric)
        diffs = paired_differences(stored, task, reference, ruler)
        if not diffs:
            skipped.append((task, "no paired treatment against its reference"))
            continue
        control = _control_values(stored, task, reference, ruler)
        margin = margin_for(task)
        ceiling = _ceiling(ruler)
        if control and ceiling is not None and _mean(control) + margin >= ceiling:
            skipped.append((
                task,
                f"control at the ceiling ({_mean(control):.4f}); "
                "no headroom for a positive effect",
            ))
            continue
        if floor_for(task) is None:
            skipped.append((task, "the task declares no bar"))
            continue
        for label, values in diffs.items():
            if len(values) < 2:
                continue
            material = [value / margin for value in values]
            mean = _mean(material)
            critical = 2.776 if len(material) < 5 else 1.96
            se = math.sqrt(_variance(material) / len(material))
            by_label.setdefault(label, []).append(
                TaskEffect(
                    task=task,
                    n=len(material),
                    effect=mean,
                    lo=mean - critical * se,
                    hi=mean + critical * se,
                )
            )
            differences.setdefault(label, {})[task] = material
    found = [
        pool(label, effects, differences[label], alpha=alpha)
        for label, effects in sorted(by_label.items())
    ]
    return found, tuple(skipped)


def _control_values(
    results: Sequence[CellResult], task: str, reference: Box, metric: str
) -> list[float]:
    key = reference.key()
    return [
        value
        for result in results
        if result.spec.task == task
        and result.spec.box.key() == key
        and (value := result.score(metric)) is not None
    ]


#: The rulers whose ceiling is 1.0 by construction, so headroom is measurable.
_CEILING_ONE = frozenset({"val_acc", "accuracy"})


def _ceiling(metric: str) -> float | None:
    """The ruler's ceiling when it is declared; ``None`` when unbounded."""
    return 1.0 if metric in _CEILING_ONE else None


def render(
    patterns_: Sequence[Pattern],
    tasks: Sequence[str],
    skipped: Sequence[tuple[str, str]] = (),
) -> str:
    """The cross-task pattern table: one row per move, one column per task."""
    lines = [
        "# Patterns across tasks: each task's own ruler",
        "",
        f"- tasks: {', '.join(tasks)}",
        "- unit: one material effect (each task's effect / its margin)",
        f"- pooling: inverse-variance fixed effect; heterogeneity: "
        f"Cochran's Q, I^2 > {I2_THRESHOLD:.1f} is task-dependent",
        "- a pattern is a coordinate-level statement, not a claim",
        "",
        "| move | " + " | ".join(tasks) + " | pooled | 95% CI | I^2 | p | verdict |",
        "|---|" + "---:|" * len(tasks) + "---:|---|---:|---:|---|",
    ]
    for pattern in patterns_:
        cells = []
        for task in tasks:
            effect = next((e for e in pattern.effects if e.task == task), None)
            cells.append("—" if effect is None else f"{effect.effect:+.4f}")
        lines.append(
            f"| {pattern.label} | " + " | ".join(cells) + f" | {pattern.pooled:+.4f} | "
            f"[{pattern.lo:+.4f}, {pattern.hi:+.4f}] | "
            f"{pattern.i2:.2f} | {pattern.p_heterogeneity:.3f} | {pattern.verdict} |"
        )
    if not patterns_:
        lines.append("| (none) |" + " — |" * len(tasks) + " — | — | — | — | — |")
    if skipped:
        lines += ["", "## Tasks not pooled", "", "| task | why |", "|---|---|"]
        lines += [f"| {task} | {reason} |" for task, reason in skipped]
    return "\n".join(lines) + "\n"
