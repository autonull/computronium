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
    "gap_answers",
    "primitive_answers",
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

    @property
    def composed(self) -> bool:
        """Whether a declared family base permits the primitive."""
        return self.status == "composed"

    @property
    def ladders(self) -> bool:
        """Whether the law declares a numeric knob its ladder can sweep."""
        return self.knob is not None


def _base_boxes() -> Iterable[tuple[str, dict[str, object], str]]:
    from computronium.experiment.sec_pilot import BASE_BOXES

    for family, base in BASE_BOXES.items():
        yield family, dict(base.base_coordinate or {}), base.task_id


def primitive_answers() -> tuple[PrimitiveAnswer, ...]:
    """Rung 0 and the law's knob for every declared primitive, no cell.

    A primitive is answered by the first declared family base that composes
    it; when none composes, the answer carries the last rule's refusal. The
    sweep spends no training cell: ``_is_legal`` is composition only.
    """
    from computronium.experiment.sec_ladder import ladder_knob
    from computronium.experiment.sec_loop import _is_legal, screen_coordinate

    answers: list[PrimitiveAnswer] = []
    bases = tuple(_base_boxes())
    for axis in StructuralAxis:
        for primitive in sorted(AXES_REGISTRIES[axis].keys()):
            refusal: str | None = None
            for family, base, task in bases:
                coordinate = screen_coordinate(
                    {**base, axis.value: primitive}, axis.value, primitive
                )
                legal, reason = _is_legal(coordinate, task)
                if not legal:
                    refusal = reason
                    continue
                knob = ladder_knob(
                    f"primitive.{axis.value}.{primitive}",
                    coordinate,
                    axis.value,
                )
                answers.append(
                    PrimitiveAnswer(
                        axis=axis.value,
                        primitive=primitive,
                        family=family,
                        task=task,
                        status="composed",
                        reason=None,
                        knob=None if knob is None else knob[0],
                        knob_axis=None if knob is None else knob[0].partition(".")[0],
                    )
                )
                break
            else:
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
    return tuple(answers)


def gap_answers(
    answers: tuple[PrimitiveAnswer, ...],
) -> tuple[PrimitiveAnswer, ...]:
    """Primitives no declared family base composes: the base box is the gap."""
    return tuple(answer for answer in answers if not answer.composed)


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
