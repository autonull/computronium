"""The discovery half: turn a pooled pattern into a pre-registered pair.

A pattern is a coordinate-level statement about one axis; a discovery is the
same move crossed with a second axis, committed before its seeds and replicated
on a second task family. The proposal is fitted over the store, never a frozen
CSV, and it refuses to write when the control it would contrast against is
unclean or saturated.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from computronium.lab.cell import CellResult
    from computronium.lab.patterns import Pattern
    from computronium.lab.registration import Registration
    from computronium.lab.space import Box

__all__ = ["Proposal", "propose"]

#: The second axis a pattern is crossed with, and its treatment value.
CROSSING = {"substrate": ("geometry", "attention"), "default": ("substrate", "analog")}


@dataclass(frozen=True, slots=True)
class Proposal:
    """One pre-registered interaction, with the pattern and tasks it came from."""

    registration: Registration
    pattern: Pattern
    task: str
    replicate: str
    rationale: str


def _split(label: str) -> tuple[str, str] | None:
    axis, _, value = label.partition("=")
    return (axis, value) if axis and value else None


def _task_effects(pattern: Pattern) -> list[tuple[str, float]]:
    return sorted(
        ((effect.task, effect.effect) for effect in pattern.effects),
        key=lambda item: abs(item[1]),
        reverse=True,
    )


def _cause(
    pattern: Pattern,
    tasks: Sequence[str],
    skipped: Sequence[tuple[str, str]],
    results: Sequence[CellResult] = (),
) -> str:
    """Why the pattern is not a population: the reason each task was skipped.

    ``patterns`` already names it; a refusal that repeats the verdict
    ("single-task") makes the reader ask the pool for the cause it computed
    (TODO127 2f). A task the pool did not skip wholesale still names why it
    carries no effect here: its cells for this move, by status (TODO127 I6:
    copy_task's attention cells timed out, so no paired row exists).
    """
    carried = {effect.task for effect in pattern.effects}
    reasons = [
        f"{task}: {reason}"
        for task, reason in skipped
        if task in tasks and task not in carried
    ]
    if reasons:
        return "; ".join(reasons)
    split = _split(pattern.label)
    if split is not None and results:
        axis, value = split
        for task in tasks:
            if task in carried:
                continue
            statuses = sorted(
                result.status
                for result in results
                if result.spec.task == task
                and getattr(result.spec.box, axis, "") == value
            )
            if statuses:
                reasons.append(f"{task}: {axis}={value} cells {statuses}")
    return "; ".join(reasons) or f"{len(carried)} task(s) carried an effect"


def propose(
    results: Sequence[CellResult],
    found: Sequence[Pattern],
    tasks: Sequence[str],
    metric: str | None = None,
    *,
    top: int = 3,
    skipped: Sequence[tuple[str, str]] = (),
    references: Mapping[str, Box] | None = None,
) -> tuple[list[Proposal], list[str]]:
    """The highest-value interactions the store can license, and the refusals.

    A proposal needs a consistent pattern, a clean control on its task and on
    a second task family, and a second axis to cross. Anything less is not
    written: a proposal that cannot name both is a coordinate. The control
    is each task's own reference: a task whose stored cells were measured
    against its tuned box has no row for the declared default, so one
    shared default reads every tuned control as unclean (TODO127 I6).

    ``metric`` overrides every task's ruler; by default each task is read on
    the ruler its cells name, so a mixed-ruler store proposes too. The
    registration is written on the ruler of the task it will run.
    """
    from computronium.lab.registration import MIN_SEEDS, Registration
    from computronium.lab.report import direction_for, reference_clean, ruler_for
    from computronium.lab.space import Box, arm
    from computronium.lab.stats import margin_for

    declared = references or {}
    clean = [
        task
        for task in tasks
        if reference_clean(results, task, declared.get(task, Box()), metric)
    ]
    proposals: list[Proposal] = []
    refusals: list[str] = []
    for pattern in sorted(found, key=lambda item: abs(item.pooled), reverse=True):
        if pattern.verdict == "single-task":
            refusals.append(
                f"{pattern.label}: one task is not a population — "
                f"{_cause(pattern, tasks, skipped, results)}"
            )
            continue
        if pattern.verdict != "consistent":
            refusals.append(
                f"{pattern.label}: {pattern.verdict}, not a consistent effect"
            )
            continue
        split = _split(pattern.label)
        if split is None:
            refusals.append(f"{pattern.label}: the label names no axis")
            continue
        axis, value = split
        second_axis, second_value = (
            CROSSING[axis] if axis in CROSSING else CROSSING["default"]
        )
        if second_axis == axis:
            refusals.append(f"{pattern.label}: the crossing axis is the same axis")
            continue
        effects = [task for task, _ in _task_effects(pattern) if task in clean]
        if len(effects) < 2:
            refusals.append(
                f"{pattern.label}: needs two tasks with a clean control, "
                f"has {effects or 'none'}"
            )
            continue
        task, replicate = effects[0], effects[1]
        reference = declared.get(task, Box())
        treatment = arm(reference, axis, value).move(second_axis, second_value)
        if treatment == reference:
            refusals.append(f"{pattern.label}: the treatment is the control")
            continue
        registration = Registration(
            claim=(
                f"{axis}={value} x {second_axis}={second_value} against the "
                f"digital feedforward control, replicated on {replicate}"
            ),
            task=task,
            kind="mechanism",
            metric=metric or ruler_for(results, task, None),
            direction=direction_for(task),
            margin=margin_for(task),
            n_max=MIN_SEEDS,
            alpha=0.05,
            reference=reference.to_dict(),
            treatment=treatment.to_dict(),
            replicate=replicate,
        )
        proposals.append(
            Proposal(
                registration=registration,
                pattern=pattern,
                task=task,
                replicate=replicate,
                rationale=(
                    f"{pattern.label} pools {pattern.pooled:+.4f} "
                    f"material effect(s) (I^2={pattern.i2:.2f}) across "
                    f"{len(pattern.effects)} tasks; "
                    f"crossing it with {second_axis}={second_value} asks for the "
                    "interaction, not the coordinate"
                ),
            )
        )
        if len(proposals) >= top:
            break
    return proposals, refusals
