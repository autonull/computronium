"""The knob each axis declares: the ladder reads the schema, not a table.

A factory's first float is a positional accident, not a declaration: measured
2026-12-07, ``credit.beta`` was inactive for six primitives (30 illegal rows)
and ``gamma`` was not a schema parameter at all (10 inert cells), so forty
cells measured the box they started at (TODO127 D18). The axis declares its
primary knob once, with the range the ladder walks, and the lab keeps no
second table of ranges.

A knob is read by the primitive that declares it, so availability is two
declarations and both must hold: the schema's predicate over the coordinate,
and the primitive's own row accepting the name. A knob the row does not take
is never laddered: that is the 40 inert cells by construction.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.experiment.schema.axis import Scale

if TYPE_CHECKING:
    from computronium.experiment.schema.axis import (
        HyperparameterSpec,
        StructuralAxis,
    )
    from computronium.experiment.schema.harvest import HarvestedSchema
    from computronium.lab.search import Knob
    from computronium.lab.space import Box

__all__ = ["clamp", "declared", "domain", "key_for", "reads"]


def _schema() -> HarvestedSchema:
    from computronium.experiment.schema.harvest import harvest_schema

    return harvest_schema()


def _axis(name: str) -> StructuralAxis:
    from computronium.experiment.schema.axis import StructuralAxis

    return StructuralAxis(name)


def _spec(key: str) -> HyperparameterSpec | None:
    return _schema().by_name().get(key)


def key_for(axis: str) -> str | None:
    """The knob the axis declares, or ``None`` when it declares none."""
    spec = _schema().primary(_axis(axis))
    return None if spec is None else f"{spec.axis_name}.{spec.name}"


def declared() -> dict[str, Knob]:
    """Every declared knob, keyed as a box keys it: ``"{axis}.{name}"``."""
    from computronium.lab.search import Knob

    table: dict[str, Knob] = {}
    for axis in _schema().axis_kind_order:
        spec = _schema().primary(axis)
        if spec is None or spec.domain.members is not None:
            continue
        lo, hi = spec.domain.lo, spec.domain.hi
        if lo is None or hi is None:
            continue
        table[f"{spec.axis_name}.{spec.name}"] = Knob(
            float(lo), float(hi), spec.domain.scale is Scale.LOG
        )
    return table


def domain(key: str) -> tuple[float, float, bool] | None:
    """The knob's declared range, or ``None`` when it declares no numbers."""
    spec = _spec(key)
    if spec is None or spec.domain.members is not None:
        return None
    lo, hi = spec.domain.lo, spec.domain.hi
    if lo is None or hi is None:
        return None
    return float(lo), float(hi), spec.domain.scale is Scale.LOG


def clamp(key: str, lo: float, hi: float) -> tuple[float, float]:
    """A ladder's span, clamped to the knob's declared range.

    A ladder point outside the declared range is a point the ontology refuses,
    so the span is the declaration's, not the ladder's (TODO127 D19: a
    ``sparse.sparsity`` point at 5.0 composed and failed inside training as a
    ``runtime_error`` instead of being refused as illegal).
    """
    bounds = domain(key)
    if bounds is None:
        return lo, hi
    return max(lo, bounds[0]), min(hi, bounds[1])


def reads(key: str, box: Box) -> bool:
    """Whether the box's own selection reads the declared knob.

    The schema's predicate says which primitives on the axis take the knob;
    the primitive's row says which names it accepts. A knob either side
    excludes is not laddered for this box.
    """
    from computronium.experiment.legality.dsl import CoordinateContext, evaluate
    from computronium.experiment.schema.axis import get_axis_spec
    from computronium.experiment.schema.coordinate import Coordinate

    spec = _spec(key)
    if spec is None:
        return False
    row = get_axis_spec(_axis(spec.axis_name), getattr(box, spec.axis_name))
    if row is None or spec.name not in row.accepted_params:
        return False
    if spec.availability is None:
        return True
    coordinate = Coordinate(**box.structural(), params=box.params_dict())
    return evaluate(spec.availability, CoordinateContext(coordinate))
