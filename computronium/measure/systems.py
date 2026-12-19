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
    "companion_repair",
    "companion_systems",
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
    elif axis == "geometry":
        from computronium.experiment.kernel.search_space import _readable_geometry_keys

        params = _readable_geometry_keys(params, value)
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
    """The declared legality refusal for this system on this task, else ``None``.

    The shape rules come from ``task_refusal`` and the cross-axis declarations
    from ``compose_configs`` (``SystemConfig.validate``), so the planner and
    the report refuse the same box the composer refuses at run time. A graph
    geometry reads the task's connectivity, so it composes against the task's
    own instance, not the shape alone.
    """
    from computronium.experiment.kernel.compose import compose_configs
    from computronium.experiment.kernel.evaluate import task_instance, task_shape
    from computronium.experiment.kernel.search_space import task_refusal

    shape = task_shape(task, device)
    refusal = task_refusal(coordinate, shape, task)
    if refusal is not None:
        return refusal
    geometry = {
        key.split(".", 1)[1]: value
        for key, value in coordinate.params.items()
        if key.startswith("geometry.")
    }
    instance = task_instance(task, device) if coordinate.geometry == "graph" else None
    try:
        compose_configs(
            coordinate=coordinate,
            geometry=geometry,
            input_shape=shape.input_shape,
            output_dim=shape.output_dim,
            param_budget=0,
            task=instance,
        )
    except (ValueError, TypeError, KeyError) as exc:
        return f"compose {type(exc).__name__}: {exc}"
    return None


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


def _repair_plan(
    reference: Coordinate,
    levels: Mapping[str, list[str]],
    axis: str,
    value: str,
    extra: tuple[str, ...],
) -> tuple[tuple[str, ...], list[list[str]]] | None:
    moved = tuple(a for a in AXES if a == axis or a in extra)
    choices: list[list[str]] = []
    for a in moved:
        if a == axis:
            choices.append([value])
            continue
        alternatives = [v for v in levels.get(a, []) if v != getattr(reference, a)]
        if not alternatives:
            return None
        choices.append(alternatives)
    return moved, choices


def _apply_moves(
    reference: Coordinate, moved: Sequence[str], values: Sequence[str]
) -> Coordinate:
    candidate = reference
    for a, chosen in zip(moved, values, strict=True):
        candidate = arm(candidate, a, chosen)
    return candidate


def companion_repair(
    task: str,
    axis: str,
    value: str,
    reference: Coordinate | None = None,
    *,
    device: str = "auto",
) -> Coordinate | None:
    """The first legal cell that sets one axis value the one-axis star misses.

    The target axis is held at ``value``; companion axes move only as many as
    needed, non-substrate axes in registry order before the substrate, so the
    digital base stays in place when it can. Returns ``None`` when no companion
    repair is legal or the value is not declared for the task.
    """
    from itertools import combinations, product

    if axis not in AXES:
        msg = f"unknown axis {axis!r}; the axes are {AXES}"
        raise KeyError(msg)
    ref = reference_system(task, device=device) if reference is None else reference
    levels = levels_for_task(task)
    if value not in levels.get(axis, []):
        return None
    ordered = [a for a in AXES if a not in {axis, "substrate"}]
    if axis != "substrate":
        ordered.append("substrate")
    for extra_count in range(len(ordered) + 1):
        for extra in combinations(ordered, extra_count):
            plan = _repair_plan(ref, levels, axis, value, extra)
            if plan is None:
                continue
            moved, choices = plan
            for values in product(*choices):
                candidate = _apply_moves(ref, moved, values)
                if refusal_for(candidate, task, device=device) is None:
                    return candidate
    return None


def companion_systems(
    task: str,
    reference: Coordinate | None = None,
    *,
    targets: Sequence[tuple[str, str]] | None = None,
    device: str = "auto",
) -> list[Coordinate]:
    """One legal companion repair per axis value the one-axis star cannot reach.

    A value counts as reached only when a legal one-axis cell sets it. A
    ``targets`` list restricts the search to named axis values; the default is
    every declared value the star cannot reach. The repairs are deduplicated by
    cell key; a single cell can cover more than one missed value
    (``dynamics=pc_alm`` and ``credit=pc_alm`` share one).
    """
    ref = reference_system(task, device=device) if reference is None else reference
    levels = levels_for_task(task)
    present = {
        (axis, str(getattr(system, axis)))
        for system in _star(task, ref, device=device)
        if refusal_for(system, task, device=device) is None
        for axis in AXES
    }
    candidates = (
        [(axis, value) for axis in AXES for value in levels.get(axis, [])]
        if targets is None
        else [(str(axis), str(value)) for axis, value in targets]
    )
    repairs: list[Coordinate] = []
    seen: set[str] = set()
    for axis, value in candidates:
        if (axis, value) in present:
            continue
        candidate = companion_repair(task, axis, value, ref, device=device)
        if candidate is None:
            continue
        key = candidate.cell_key()
        if key in seen:
            continue
        seen.add(key)
        repairs.append(candidate)
    return repairs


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
