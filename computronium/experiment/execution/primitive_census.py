"""One sweep over every declared primitive: rung 0, its knob, its ceiling.

TODO118 P2: the ladder must answer all primitives, not a selected one. Each
declared axis primitive is asked for a cell in each declared family base box:
the space's own validator decides legality, the law's ``reads`` decides the
knob, and :func:`computronium.ontology.system.stability_ceiling` decides
whether a stability knob has a measured ceiling. A primitive with no legal
family base is a **gap** with the rule that refused it, not a silent skip.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
from computronium.ontology.system import stability_ceiling

if TYPE_CHECKING:
    from collections.abc import Iterable

__all__ = [
    "NUMERIC_KNOBS",
    "PrimitiveAnswer",
    "base_boxes",
    "gap_answers",
    "hpo_gaps",
    "primitive_answers",
    "single_family",
    "stability_gaps",
]

#: A dynamics knob that scales a settle step; a stability axis when numeric.
NUMERIC_KNOBS: Final[frozenset[str]] = frozenset({
    "step_size",
    "beta",
    "max_steps",
})


@dataclass(frozen=True, slots=True)
class PrimitiveAnswer:
    """Rung 0's answer for one declared primitive, in its first legal base."""

    axis: str
    primitive: str
    family: str | None
    task: str | None
    status: Literal["composed", "refused"]
    reason: str | None
    knob: str | None
    knob_axis: str | None
    families: tuple[str, ...] = ()
    sweepable: bool = False

    @property
    def composed(self) -> bool:
        """Whether a declared family base permits the primitive."""
        return self.status == "composed"

    @property
    def ladders(self) -> bool:
        """Whether the law declares a numeric knob its ladder can sweep."""
        return self.knob is not None

    @property
    def versatile(self) -> bool:
        """Whether the primitive composes in at least two declared families."""
        return len(self.families) >= 2


def base_boxes() -> Iterable[tuple[str, dict[str, object], str]]:
    from computronium.experiment.sec_pilot import BASE_BOXES

    for family, base in BASE_BOXES.items():
        yield family, dict(base.base_coordinate or {}), base.task_id


def primitive_answers() -> tuple[PrimitiveAnswer, ...]:
    """Rung 0 and the law's knob for every declared primitive, no cell.

    A primitive is answered by the first declared family base that composes
    it; when none composes, the answer carries the last rule's refusal. The
    sweep spends no training cell: ``_is_legal`` is composition only.
    """
    from computronium.experiment.kernel.compose import harvest_schema
    from computronium.experiment.sec_ladder import ladder_knob
    from computronium.experiment.sec_loop import _is_legal, screen_coordinate

    specs = harvest_schema().by_name()
    answers: list[PrimitiveAnswer] = []
    bases = tuple(base_boxes())
    for axis in StructuralAxis:
        for primitive in sorted(AXES_REGISTRIES[axis].keys()):
            refusal: str | None = None
            families: list[str] = []
            first: tuple[str, str, str | None] | None = None
            for family, base, task in bases:
                coordinate = screen_coordinate(
                    {**base, axis.value: primitive}, axis.value, primitive
                )
                legal, reason = _is_legal(coordinate, task)
                if not legal:
                    refusal = reason
                    continue
                families.append(family)
                if first is None:
                    knob = ladder_knob(
                        f"primitive.{axis.value}.{primitive}",
                        coordinate,
                        axis.value,
                    )
                    first = (family, task, None if knob is None else knob[0])
            if first is None:
                answers.append(
                    PrimitiveAnswer(
                        axis=axis.value,
                        primitive=primitive,
                        family=None,
                        task=None,
                        status="refused",
                        reason=refusal,
                        knob=None,
                        knob_axis=None,
                    )
                )
                continue
            family, task, knob = first
            spec = specs.get(knob or "")
            domain = None if spec is None else spec.domain
            sweepable = domain is not None and (
                domain.members is not None
                or domain.lo is not None
                or domain.hi is not None
            )
            answers.append(
                PrimitiveAnswer(
                    axis=axis.value,
                    primitive=primitive,
                    family=family,
                    task=task,
                    status="composed",
                    reason=None,
                    knob=knob,
                    knob_axis=None if knob is None else knob.partition(".")[0],
                    families=tuple(families),
                    sweepable=sweepable,
                )
            )
    return tuple(answers)


def gap_answers(
    answers: tuple[PrimitiveAnswer, ...],
) -> tuple[PrimitiveAnswer, ...]:
    """Primitives no declared family base composes: the base box is the gap."""
    return tuple(answer for answer in answers if not answer.composed)


def single_family(
    answers: tuple[PrimitiveAnswer, ...],
) -> tuple[tuple[str, str], ...]:
    """Laddered primitives with only one declared family: the versatility gap.

    A hyperparameter can be optimized on one family and will not generalize: a
    primitive that composes in two or more declared families is versatile.
    """
    return tuple(
        sorted(
            (answer.axis, answer.primitive)
            for answer in answers
            if answer.ladders and not answer.versatile
        )
    )


def hpo_gaps(
    answers: tuple[PrimitiveAnswer, ...],
) -> tuple[tuple[str, str, str], ...]:
    """Laddered primitives whose knob has no declared sweep domain.

    A knob with no domain cannot be optimized: it is a readiness gap (axis,
    primitive, knob), never a silent constant.
    """
    gaps: list[tuple[str, str, str]] = []
    for answer in answers:
        if answer.ladders and not answer.sweepable and answer.knob is not None:
            gaps.append((answer.axis, answer.primitive, answer.knob))
    return tuple(gaps)


def stability_gaps(
    answers: tuple[PrimitiveAnswer, ...],
) -> tuple[tuple[str, str], ...]:
    """Numeric dynamics knobs with no measured ceiling: the pilot is the gap.

    The answer's knob is the law's own; a numeric dynamics knob with no
    ``STABILITY_CEILINGS`` row is named here, never given an invented bound.
    """
    gaps: set[tuple[str, str]] = set()
    for answer in answers:
        if answer.axis != StructuralAxis.DYNAMICS.value or answer.knob is None:
            continue
        axis, _, name = answer.knob.partition(".")
        if axis != StructuralAxis.DYNAMICS.value or name not in NUMERIC_KNOBS:
            continue
        if stability_ceiling(answer.primitive, name) is None:
            gaps.add((answer.primitive, name))
    return tuple(sorted(gaps))
