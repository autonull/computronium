"""Systems: reference system, built-in lists, legality and the ruler.

A system is an ``experiment.schema.Coordinate`` — imported, never recopied.
Legality comes from ``search_space.task_refusal`` and every option from the
harvested registries; there is no second table here. The task's starting
system is the base choices adjusted to the task's shapes; when legality
refuses it, the first legal system in registry order is the reference.
"""

from __future__ import annotations

import inspect
from dataclasses import replace
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import DEFAULT_AXES, Coordinate

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

__all__ = [
    "AXES",
    "arm",
    "coordinate_for",
    "declared_step_size",
    "every_option_systems",
    "levels_for_task",
    "one_axis_systems",
    "reference_system",
    "refusal_for",
    "ruler_for",
    "three_point_systems",
]

#: The six axes, in the base box's order.
AXES: tuple[str, ...] = tuple(DEFAULT_AXES)


def levels_for_task(task: str, limit: int = 0) -> dict[str, list[str]]:
    """Every available primitive per axis, optionally capped per axis.

    The registries are the one source for what exists; the task names the
    context, never a filter — an inapplicable primitive is measured and
    recorded as a refused row.
    """
    _ = task
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
    from computronium.experiment.schema.seed_registries import seed_all_registries

    seed_all_registries()
    levels: dict[str, list[str]] = {}
    for axis in StructuralAxis:
        names = sorted(
            name for name, spec in AXES_REGISTRIES[axis].items() if spec.available
        )
        levels[axis.value] = names[:limit] if limit else names
    return levels


def coordinate_for(
    axes: Mapping[str, str], task: str, *, device: str = "auto"
) -> Coordinate:
    """A system from six choices, at the task-adjusted starting params."""
    from computronium.experiment.kernel.evaluate import task_shape
    from computronium.experiment.kernel.search_space import _params_for

    selection = {axis: str(axes[axis]) for axis in AXES}
    params = _params_for(selection, task_id=task, shape=task_shape(task, device))
    return Coordinate(**selection, params=params)  # type: ignore[arg-type]


def declared_step_size(primitive: str) -> float | None:
    """The update rule's own declared step size, from its config factory."""
    from computronium.ontology.update import ParameterUpdateConfig

    factory = getattr(ParameterUpdateConfig, primitive, None)
    if not callable(factory):
        return None
    parameter = inspect.signature(factory).parameters.get("step_size")
    if parameter is None or not isinstance(parameter.default, int | float):
        return None
    return float(parameter.default)


def arm(reference: Coordinate, axis: str, value: str) -> Coordinate:
    """One axis moved, at the moved primitive's own declared knobs."""
    if axis not in AXES:
        msg = f"unknown axis {axis!r}; the axes are {AXES}"
        raise KeyError(msg)
    params = dict(reference.params)
    if axis == "update":
        step = declared_step_size(value)
        if step is not None:
            params["update.step_size"] = step
    return replace(reference, **{axis: value}, params=params)  # type: ignore[arg-type]


def _star(task: str, reference: Coordinate, *, device: str) -> list[Coordinate]:
    systems = [reference]
    seen = {reference.cell_key()}
    for axis, values in levels_for_task(task).items():
        for value in values:
            if value == getattr(reference, axis):
                continue
            moved = arm(reference, axis, value)
            if moved.cell_key() not in seen:
                seen.add(moved.cell_key())
                systems.append(moved)
    _ = device
    return systems


def refusal_for(
    coordinate: Coordinate, task: str, *, device: str = "auto"
) -> str | None:
    """The declared legality refusal for this system on this task, else ``None``."""
    from computronium.experiment.kernel.evaluate import task_shape
    from computronium.experiment.kernel.search_space import task_refusal

    return task_refusal(coordinate, task_shape(task, device), task)


def reference_system(task: str, *, device: str = "auto") -> Coordinate:
    """The task's starting system, else its first legal repair in registry order.

    The one-axis star covers most tasks. A task whose batch layout and credit
    agree only with a companion geometry needs a two-axis repair; the repair
    prefers the base digital substrate and moves the other axes in registry
    order, so its first legal cell is deterministic.
    """
    base = coordinate_for(dict(DEFAULT_AXES), task, device=device)
    for candidate in _star(task, base, device=device):
        if refusal_for(candidate, task, device=device) is None:
            return candidate
    from itertools import combinations, product

    repair_axes = [axis for axis in AXES if axis != "substrate"] + ["substrate"]
    levels = levels_for_task(task)
    for moved in combinations(repair_axes, 2):
        choices = [
            [value for value in levels[axis] if value != getattr(base, axis)]
            for axis in moved
        ]
        if any(not values for values in choices):
            continue
        for values in product(*choices):
            candidate = base
            for axis, value in zip(moved, values, strict=True):
                candidate = arm(candidate, axis, value)
            if refusal_for(candidate, task, device=device) is None:
                return candidate
    return base


def one_axis_systems(
    task: str,
    reference: Coordinate | None = None,
    *,
    legal_only: bool = False,
    device: str = "auto",
) -> list[Coordinate]:
    """The reference and each legal single-axis change from it, in registry order."""
    ref = reference_system(task, device=device) if reference is None else reference
    systems = _star(task, ref, device=device)
    if not legal_only:
        return systems
    return [s for s in systems if refusal_for(s, task, device=device) is None]


def every_option_systems(
    task: str, reference: Coordinate | None = None, *, device: str = "auto"
) -> list[Coordinate]:
    """One system per choice on each axis, at the starting system's settings."""
    ref = reference_system(task, device=device) if reference is None else reference
    return _star(task, ref, device=device)


def ruler_for(task: str) -> tuple[str, str, float | None]:
    """The task's primary metric, its direction and its pass mark."""
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    try:
        spec = get_task_registry().get(task)
    except Exception:  # ruff: ignore[blind-except] - an unknown task is an error row, not a crash
        return "", "maximize", None
    bar = primary_pass_bar(spec)
    if bar is not None:
        return bar.metric_key, bar.direction, bar.value
    objective = next(
        (o for o in spec.objectives if o.name == spec.primary_objective), None
    )
    if objective is None or objective.payload_key is None:
        return "val_acc", "maximize", None
    return objective.payload_key, objective.direction, None


def three_point_systems(
    task: str,
    axis: str,
    reference: Coordinate | None = None,
    *,
    device: str = "auto",
) -> list[Coordinate]:
    """The reference plus three points across one axis's declared main setting.

    The setting is the axis's declared primary knob; a walk over a setting
    the sampled system does not read would measure the starting point
    three times, so it collapses to the reference alone.
    """
    import math

    from computronium.experiment.schema.axis import Scale, StructuralAxis
    from computronium.experiment.schema.harvest import harvest_schema

    if axis not in AXES:
        msg = f"unknown axis {axis!r}; the axes are {AXES}"
        raise KeyError(msg)
    ref = reference_system(task, device=device) if reference is None else reference
    schema = harvest_schema()
    spec = schema.primary(StructuralAxis(axis))
    if spec is None or spec.domain.lo is None or spec.domain.hi is None:
        return [ref]
    if spec.domain.members is not None:
        return [ref]
    key = f"{axis}.{spec.name}"
    active_keys = {f"{s.axis_name}.{s.name}" for s in schema.active(ref).specs}
    if key not in active_keys:
        return [ref]
    lo, hi = float(spec.domain.lo), float(spec.domain.hi)
    mid = (
        math.sqrt(lo * hi)
        if spec.domain.scale is Scale.LOG and lo > 0
        else (lo + hi) / 2
    )
    systems = [ref]
    for point in (lo, mid, hi):
        candidate = replace(ref, params={**ref.params, key: point})
        if all(candidate.cell_key() != held.cell_key() for held in systems):
            systems.append(candidate)
    return systems


def dedup(systems: Sequence[Coordinate]) -> list[Coordinate]:
    """Systems by identity, first occurrence kept, order preserved."""
    seen: set[str] = set()
    unique: list[Coordinate] = []
    for system in systems:
        key = system.cell_key()
        if key not in seen:
            seen.add(key)
            unique.append(system)
    return unique
