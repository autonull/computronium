"""The digital substrate's population: active, declared gaps and other substrates.

The experiment population is the digital substrate's active primitives. Two
declared plasticity gaps (rows an axis marks unavailable) and the nine other
substrate values stay outside the result budget but inside the rung-0
contracts and the all-substrate coverage gate. One classification serves both
gates and every probe.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from computronium.primitives.protocol import PrimitiveSpec

__all__ = [
    "DigitalRow",
    "DigitalStatus",
    "active_digital_values",
    "digital_population",
]

DigitalStatus = Literal["active", "declared_gap", "other_substrate"]


@dataclass(frozen=True, slots=True)
class DigitalRow:
    """One registered primitive, classified against the digital population."""

    spec: PrimitiveSpec
    status: DigitalStatus
    axis: str
    name: str


def digital_population() -> tuple[DigitalRow, ...]:
    """Every registered primitive, classified as active digital, gap or other."""
    from computronium.acceleration.spec import axis_segment
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
    from computronium.primitives.registry import list_primitives

    rows: list[DigitalRow] = []
    for spec in sorted(list_primitives(), key=lambda item: item.id):
        axis = axis_segment(spec.axis)
        name = spec.id.rsplit(".", 1)[-1]
        if axis == "substrate" and name != "digital":
            status: DigitalStatus = "other_substrate"
        else:
            row = AXES_REGISTRIES[StructuralAxis(axis)].get(name)
            status = (
                "declared_gap" if row is not None and not row.available else "active"
            )
        rows.append(DigitalRow(spec=spec, status=status, axis=axis, name=name))
    return tuple(rows)


def active_digital_values() -> tuple[tuple[str, str], ...]:
    """The ``(axis, value)`` pairs of every active digital primitive."""
    return tuple(
        (row.axis, row.name) for row in digital_population() if row.status == "active"
    )
