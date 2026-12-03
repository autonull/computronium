"""One box, one coordinate: the claim, pilot and census read the same fields.

A declared box is a flat mapping: the six structural axes, the schedule fields
and dotted parameter keys. The claim runner and the fidelity pilot must build
the same coordinate from it, and the census must hand the next pilot a box
that the claim can read back. This module is that single conversion.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any, Final

from computronium.experiment.sec_loop import _coordinate
from computronium.experiment.sec_pilot import base_schedule

if TYPE_CHECKING:
    from collections.abc import Mapping

    from computronium.experiment.schema.coordinate import Coordinate, Schedule
    from computronium.experiment.schema.record import Record

__all__ = [
    "AXIS_NAMES",
    "box_from_record",
    "coordinate_for_box",
    "params_from_box",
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


def box_from_record(record: Record) -> dict[str, Any]:
    """The flat box a stored cell ran, ready for a pilot or a claim."""
    schedule = record.schedule
    box: dict[str, Any] = {axis: getattr(record, axis) for axis in AXIS_NAMES}
    box.update({field: getattr(schedule, field) for field in SCHEDULE_FIELDS})
    box.update(record.params)
    return box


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
