"""One box, one coordinate: the claim, pilot and census read the same fields.

A declared box is a flat mapping: the six structural axes, the schedule fields
and dotted parameter keys. The claim runner and the fidelity pilot must build
the same coordinate from it, and the census must hand the next pilot a box
that the claim can read back. This module is that single conversion.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Final, Literal

from computronium.experiment.schema.axis import StructuralAxis
from computronium.experiment.sec_loop import _coordinate
from computronium.experiment.sec_pilot import base_schedule

if TYPE_CHECKING:
    from collections.abc import Mapping

    from computronium.experiment.schema.coordinate import Coordinate, Schedule
    from computronium.experiment.schema.record import Record

__all__ = [
    "AXIS_NAMES",
    "BoxComposition",
    "box_from_record",
    "compose_box",
    "coordinate_for_box",
    "params_from_box",
    "refuse_phantom_box",
    "refuse_phantom_knob",
    "schedule_for_box",
]

AXIS_NAMES: Final = (
    "substrate",
    "geometry",
    "dynamics",
    "plasticity",
    "credit",
    "update",
)
SCHEDULE_FIELDS: Final = (
    "fidelity",
    "n_seeds",
    "epochs",
    "batch_limit",
    "batch_size",
    "steps_per_task",
    "budget_id",
    "task_id",
    "param_budget",
    "device",
    "precision",
    "num_workers",
)


def params_from_box(box: Mapping[str, Any]) -> dict[str, Any]:
    """The dotted parameter keys a flat box declares."""
    return {
        key: value
        for key, value in box.items()
        if "." in key and key.partition(".")[0] in AXIS_NAMES
    }


def coordinate_for_box(
    box: Mapping[str, Any], *, overrides: Mapping[str, Any] | None = None
) -> Coordinate:
    """The coordinate a declared box names, with optional knob overrides."""
    from computronium.experiment.kernel.evaluate import task_shape

    task = str(box["task_id"])
    coordinate = _coordinate(
        {axis: str(box[axis]) for axis in AXIS_NAMES},
        task_id=task,
        shape=task_shape(task),
    )
    return replace(
        coordinate,
        params={**params_from_box(box), **({} if overrides is None else overrides)},
    )


def schedule_for_box(box: Mapping[str, Any], device: str) -> Schedule:
    """The schedule a declared box names, at one seed."""
    task = str(box["task_id"])
    base = base_schedule(task, device)
    if base is None:
        msg = f"{task} has no base box"
        raise ValueError(msg)
    return replace(
        base,
        fidelity=str(box["fidelity"]),
        epochs=int(box["epochs"]),
        seed=0,
        n_seeds=1,
        batch_limit=int(box["batch_limit"]),
        param_budget=int(box["param_budget"]),
        budget_id=str(box["budget_id"]),
    )


@dataclass(frozen=True, slots=True)
class BoxComposition:
    """What rung 0 answered for a hand-declared box.

    ``status`` is the space's own judgment: ``composed`` means the box names
    a cell the declared space permits, ``refused`` carries the space's message.
    ``derived`` names the knobs composition supplied from another axis,
    ``dropped`` the box keys the selected primitive does not accept, and
    ``unknown`` the keys no active spec carries.
    """

    coordinate: Coordinate
    schedule: Schedule
    status: Literal["composed", "refused"]
    reason: str | None
    derived: tuple[tuple[str, str, object], ...]
    dropped: tuple[str, ...]
    unknown: tuple[str, ...]

    @property
    def composed(self) -> bool:
        """Whether the space permits the box."""
        return self.status == "composed"


def compose_box(  # ruff: ignore[too-many-return-statements]
    box: Mapping[str, Any], *, device: str | None = None
) -> BoxComposition:
    """Compose a hand-declared box, or refuse it with the space's message.

    Rung 0 is composition, not a probe script: the pairing rule is the
    declared space's (``void_refusal``, then ``SystemConfig.validate`` via
    ``_compose_rejection``). A box key no active spec carries is refused;
    a key the *selected* primitive filters (``for_axis``) is reported in
    ``dropped`` and composition proceeds — a family base box carries its
    structural params, and refusing them would refuse the family.
    """
    from computronium.experiment.kernel.compose import (
        compose_configs,
        derived_params,
    )
    from computronium.experiment.kernel.evaluate import task_shape
    from computronium.experiment.kernel.search_space import (
        _compose_rejection,
        compiled_void_rules,
        void_refusal,
    )
    from computronium.experiment.schema.harvest import (
        InactiveHyperparameterError,
        harvest_schema,
    )
    from computronium.experiment.schema.seed_registries import (
        ensure_registries_seeded,
    )

    # The declared space is a registry, and a registry is only the space once
    # it is seeded: an unseeded process would answer "no rule" for a pair the
    # space refuses (TODO117 P2).
    ensure_registries_seeded()
    coordinate = coordinate_for_box(box)
    schedule = schedule_for_box(box, device or str(box.get("device") or "auto"))
    task = schedule.task_id
    pairing = void_refusal(compiled_void_rules(), coordinate, task)
    if pairing is not None:
        return _refused(coordinate, schedule, pairing, ())
    try:
        active = harvest_schema().active(coordinate)
    except InactiveHyperparameterError as exc:
        return _refused(coordinate, schedule, str(exc), ())
    derived = tuple(
        (target, source, _source_value(active.values, target, source))
        for target, source in derived_params(coordinate).items()
    )
    retired = tuple(
        qualified
        for axis in StructuralAxis
        for qualified in active.retired_for_axis(axis, coordinate.params)
    )
    filtered = tuple(
        qualified
        for axis in StructuralAxis
        for name in active.dropped_for_axis(axis, getattr(coordinate, axis.value))
        if (qualified := f"{axis.value}.{name}") in coordinate.params
    )
    if retired:
        return _refused(
            coordinate,
            schedule,
            f"box names parameters no axis primitive declares: {', '.join(retired)}",
            derived,
            dropped=filtered,
            unknown=retired,
        )
    shape = task_shape(task)
    param_budget = int(schedule.param_budget)
    rejection = _compose_rejection(
        coordinate, task, task_shape, param_budget, dry_run=False
    )
    if rejection is not None:
        return _refused(coordinate, schedule, rejection, derived)
    geometry_explicit = {
        key.split(".", 1)[1]: value
        for key, value in coordinate.params.items()
        if key.startswith("geometry.")
    }
    try:
        # The task owns the data a topology may read (a graph cell's
        # ``edge_index``); composing without it refuses every graph cell even
        # though the space declared the cell legal. The same task instance the
        # admission gate uses is the one source of that data (TODO118 P3).
        from computronium.experiment.kernel.evaluate import _task

        compose_configs(
            coordinate=coordinate,
            geometry=geometry_explicit,
            input_shape=shape.input_shape,
            output_dim=shape.output_dim,
            param_budget=param_budget,
            task=_task(task, "cpu"),
        )
    except (ValueError, TypeError) as exc:
        return _refused(coordinate, schedule, f"compose: {exc}", derived)
    return BoxComposition(
        coordinate=coordinate,
        schedule=schedule,
        status="composed",
        reason=None,
        derived=derived,
        dropped=filtered,
        unknown=retired,
    )


def _source_value(values: Mapping[str, Any], target: str, source: str) -> object:
    """The value a derived knob takes, from its source's declaration."""
    return values.get(source, values.get(target))


def _refused(
    coordinate: Coordinate,
    schedule: Schedule,
    reason: str,
    derived: tuple[tuple[str, str, object], ...],
    *,
    dropped: tuple[str, ...] = (),
    unknown: tuple[str, ...] = (),
) -> BoxComposition:
    return BoxComposition(
        coordinate=coordinate,
        schedule=schedule,
        status="refused",
        reason=reason,
        derived=derived,
        dropped=dropped,
        unknown=unknown,
    )


def box_from_record(record: Record) -> dict[str, Any]:
    """The flat box a stored cell ran, ready for a pilot or a claim."""
    schedule = record.schedule
    box: dict[str, Any] = {axis: getattr(record, axis) for axis in AXIS_NAMES}
    box.update({field: getattr(schedule, field) for field in SCHEDULE_FIELDS})
    box.update(record.params)
    return box


def refuse_phantom_box(
    control_box: Mapping[str, Any], treatment_box: Mapping[str, Any]
) -> None:
    """Refuse a matched pair that is not two cells (TODO118 P0/P1).

    Both boxes must compose (rung 0), the pair must differ, and a differing
    knob must be one the treated law declares it reads: two boxes that differ
    only in an unread parameter train the same cell, and the pilot would spend
    both arms measuring the control twice.

    Raises:
        ValueError: A box the space refuses, an identical pair, or a switch the
            treated law does not read.
    """
    from computronium.experiment.sec_ladder import _law_reads

    for label, box in (("control", control_box), ("treatment", treatment_box)):
        composition = compose_box(box)
        if not composition.composed:
            msg = f"{label} box refused: {composition.reason}"
            raise ValueError(msg)
    differing = tuple(
        sorted(
            key
            for key in set(control_box) | set(treatment_box)
            if control_box.get(key) != treatment_box.get(key)
        )
    )
    if not differing:
        msg = "control and treatment are the same box: both arms would train one cell"
        raise ValueError(msg)
    switches = {
        key.split(".", 1)[1]
        for key in differing
        if (key.startswith("credit.") and "." in key)
    }
    if not switches:
        return
    treated = coordinate_for_box(treatment_box)
    reads = _law_reads(treated)
    unread = tuple(sorted(switches - (reads or frozenset())))
    if reads is not None and unread:
        msg = (
            f"{', '.join(unread)} is not read by {treated.credit}: "
            "the treatment box would repeat the control"
        )
        raise ValueError(msg)


def refuse_phantom_knob(box: Mapping[str, Any], knob: str, treatment: Any) -> None:
    """Refuse a pilot whose treatment the law at the box does not read.

    A sampled knob the composed config never sees is a phantom: the treatment
    cell would be byte-identical to the control, and a flat direction would be
    recorded as a mechanism result (measured 2026-12-02: ``adaptive_feedback``
    was neither declared nor read without ``learned_feedback``, and the P5
    pilot spent both arms on the transpose box). The law's own ``reads``
    declaration is the authority, so this is the same set the ladder's knob
    filter uses.

    Raises:
        ValueError: The treated box's law does not read ``knob``.
    """
    from computronium.experiment.sec_ladder import _law_reads

    axis, _, name = knob.partition(".")
    if axis != "credit":
        return
    treated = coordinate_for_box(box, overrides={knob: treatment})
    reads = _law_reads(treated)
    if reads is not None and name not in reads:
        msg = (
            f"{knob}={treatment!r} is not read by {treated.credit}: "
            "the treatment cell would repeat the control"
        )
        raise ValueError(msg)
