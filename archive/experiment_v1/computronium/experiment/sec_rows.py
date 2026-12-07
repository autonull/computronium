"""The map row: one projection from a census row and a screen (TODO119 T0b).

``sec_loop.update_map`` writes the census map and ``comp verify`` reads a map
the cell logs measured; both project a screen onto a row here, so a row a
writer writes and a row a reader holds have one shape. The defect register is
here for the same reason: the row's ``defect_class`` and ``failing_test`` come
from one table, and the audit reads the table rather than a list.

A census row is anything that names the primitive's census fields: a
``PrimitiveCensusEntry`` from ``build_census()`` or a published map row. The
projection reads only those five fields, so a row can be rebuilt from the
document without the census (a torch import) nearby.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from computronium.experiment.sec_status import CELL_STATUS, RowStatus

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from computronium.experiment.sec_census import PrimitiveCensusEntry

__all__ = [
    "CensusRow",
    "DefectLock",
    "defect_lock",
    "map_row",
]

#: The lock that closes a ceiling overrun: a row names its close lock, so the
#: defect class does not need a second per-row table.
CEILING_LOCK = (
    "tests/property/test_pilot_calibration.py"
    "::test_a_box_overrun_fits_its_family_ceiling"
)
#: The lock an unimplemented ceiling row names: the capability test that
#: would pass once the feature lands. A cell whose tightest sizing still
#: overruns declares no width to shrink, so the missing thing is a
#: capability, not a defect.
CEILING_FLOOR_LOCK = (
    "tests/property/test_pilot_calibration.py"
    "::test_a_tile_cell_compresses_its_input_to_fit_the_box"
)
CEILING_FLOOR_CLASS = "ceiling_floor"
#: The locks for the defect classes the family screens found (TODO97 S5h).
#: A row stamps its class and the lock the audit reads, so a defect cannot be
#: published without a failing test.
TIME_MAJOR_LOCK = (
    "tests/property/test_family_defect_locks.py"
    "::test_a_time_major_credit_is_refused_on_a_flat_task"
)
GRID_LOCK = (
    "tests/property/test_family_defect_locks.py::test_nca_refuses_a_flat_feature_task"
)
CLASS_VOCABULARY_LOCK = (
    "tests/property/test_family_defect_locks.py"
    "::test_a_causal_transformer_refuses_a_flat_classifier_task"
)
NTM_LOCK = (
    "tests/property/test_family_defect_locks.py::test_ntm_detaches_its_recurrent_state"
)
#: The token lane is a geometry contract: only a geometry that declares
#: ``reads_tokens`` consumes token ids, so only a geometry refusal is filed
#: under it. A credit or plastic read of the raw ids is the token-shape class.
SHAPE_LOCK = (
    "tests/property/test_family_defect_locks.py"
    "::test_a_token_lane_plastic_step_reads_its_settled_input"
)
#: The runtime symptoms a token-lane credit or plastic read raises when it
#: consumes raw token ids: a dtype cast, a folded row count, or a width.
TOKEN_SHAPE_SYMPTOMS: Final = (
    "to have the same dtype",
    "Expected input batch_size",
    "must match the size of tensor",
)
LM_LANE_LOCK = (
    "tests/property/test_family_defect_locks.py"
    "::test_a_language_task_declares_its_token_lane"
)
#: The lock a surrogate credit's guard names: without a hard top-k gate the
#: credit is not an estimator, so a task that offers no selection is refused.
SURROGATE_LOCK = (
    "tests/property/test_family_defect_locks.py"
    "::test_a_surrogate_credit_is_refused_without_a_gate"
)
#: The locks for the absent token lane (TODO119 T1). Thirteen primitives read a
#: token task's raw ids and cast them at a float-only op; the space refuses
#: each by name, and the locks are the refusal tests: one for the seven
#: primitives that declare ``token_capable=False``, one for the five
#: geometries whose ``reads_tokens`` contract refuses the lane, and one for a
#: token geometry on a scalar-target task.
LANE_CAPABILITY_LOCK = (
    "tests/property/test_family_defect_locks.py"
    "::test_a_token_incapable_primitive_is_refused"
)
LANE_GEOMETRY_LOCK = (
    "tests/property/test_family_defect_locks.py"
    "::test_a_token_incapable_geometry_is_refused"
)
LANE_SCALAR_LOCK = (
    "tests/property/test_family_defect_locks.py"
    "::test_a_token_geometry_refuses_a_scalar_target"
)


@dataclass(frozen=True, slots=True)
class CensusRow:
    """The census fields a map row is projected from."""

    id: str
    axis: str
    capability_card: str | None = None
    available: bool = True
    unavailable_reason: str | None = None

    @classmethod
    def from_entry(cls, entry: PrimitiveCensusEntry) -> CensusRow:
        """The row a census entry names."""
        return cls(
            id=entry.id,
            axis=entry.axis,
            capability_card=entry.capability_card,
            available=entry.available,
            unavailable_reason=entry.unavailable_reason,
        )

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> CensusRow:
        """The row a published map row already names.

        A published row names a primitive the census can compose: an
        unavailable primitive has no screen, and a screen's refusal is the
        slice's rule, which the cell carries. ``available`` stays true here.
        """
        return cls(
            id=str(row.get("primitive")),
            axis=str(row.get("axis")),
            capability_card=row.get("capability"),
        )


@dataclass(frozen=True, slots=True)
class DefectLock:
    """One defect class, the symptom that names it, and its lock.

    The symptom is the mechanism the traceback exposed, routed to the class
    the screen files it under; the lock is the test that passes only when the
    mechanism is fixed. Rows in this class share one lock, so the table is the
    defect register, not a per-row restatement.
    """

    name: str
    lock: str
    matches: Callable[[str, str], bool]


def _is_language_task(task: str) -> bool:
    """Whether the task declares the language domain (one source: the registry)."""
    from computronium.experiment.kernel.search_space import _task_domain

    return _task_domain(task) == "language"


DEFECT_LOCKS: tuple[DefectLock, ...] = (
    # A geometry that cannot read the task's token lane (or a token geometry
    # on a per-row task) is refused at the declared space by name.
    DefectLock(
        "token_lane",
        LM_LANE_LOCK,
        lambda task, defect: (
            _is_language_task(task) and "token-lane disagreement" in defect
        ),
    ),
    # A credit or plastic step that reads the raw token ids as features is a
    # runtime shape fault, filed separately from the geometry contract.
    DefectLock(
        "token_shape",
        SHAPE_LOCK,
        lambda task, defect: (
            _is_language_task(task)
            and any(symptom in defect for symptom in TOKEN_SHAPE_SYMPTOMS)
        ),
    ),
    DefectLock(
        "surrogate_without_gate",
        SURROGATE_LOCK,
        lambda _task, defect: "no hard top-k gate" in defect,
    ),
    DefectLock(
        "ceiling_overrun",
        CEILING_LOCK,
        lambda _task, defect: defect.startswith("param_count"),
    ),
    DefectLock(
        "time_major_credit",
        TIME_MAJOR_LOCK,
        lambda _task, defect: (
            "a sequence geometry reads x (time, batch, input)" in defect
        ),
    ),
    DefectLock(
        "grid_from_input_shape",
        GRID_LOCK,
        lambda _task, defect: "grid requires" in defect,
    ),
    DefectLock(
        "class_vocabulary",
        CLASS_VOCABULARY_LOCK,
        lambda _task, defect: "Class values must be smaller than num_classes" in defect,
    ),
    DefectLock(
        "recurrent_state_detach",
        NTM_LOCK,
        lambda _task, defect: "backward through the graph a second time" in defect,
    ),
    # The token-lane rows: each primitive reads a token task's ids and dies at
    # a float-only op. The space refuses the primitive by name, and the tests
    # assert that refusal, so the class is not a runtime symptom list.
    DefectLock(
        "token_capable_substrate",
        LANE_CAPABILITY_LOCK,
        lambda _task, defect: '"normal_kernel_cuda" not implemented' in defect,
    ),
    DefectLock(
        "token_capable_credit",
        LANE_CAPABILITY_LOCK,
        lambda _task, defect: "0D or 1D target tensor expected" in defect,
    ),
    DefectLock(
        "token_capable_geometry",
        LANE_GEOMETRY_LOCK,
        lambda _task, defect: "RNN input dtype" in defect,
    ),
    DefectLock(
        "token_capable_norm",
        LANE_GEOMETRY_LOCK,
        lambda _task, defect: "linalg.vector_norm" in defect,
    ),
    DefectLock(
        "token_capable_dtype",
        LANE_GEOMETRY_LOCK,
        lambda _task, defect: "mat1 and mat2 must have the same dtype" in defect,
    ),
    DefectLock(
        "token_capable_diffusion",
        LANE_CAPABILITY_LOCK,
        lambda _task, defect: "only Tensors of floating point dtype" in defect,
    ),
    DefectLock(
        "token_capable_graph",
        LANE_CAPABILITY_LOCK,
        lambda _task, defect: "graph node-mode forward" in defect,
    ),
    DefectLock(
        "token_capable_scalar",
        LANE_SCALAR_LOCK,
        lambda _task, defect: "cannot be converted to Scalar" in defect,
    ),
)


def defect_lock(task: str | None, defect: str) -> DefectLock | None:
    """The declared class a defect belongs to, or ``None`` when unfiled.

    An unfiled defect leaves the row without a lock, and the audit reports it:
    a defect class is filed by landing its failing test, never by naming it in
    prose.
    """
    for row in DEFECT_LOCKS:
        if row.matches(task or "", defect):
            return row
    return None


def map_row(row: CensusRow, cell: Mapping[str, Any] | None) -> dict[str, Any]:
    """One map row: the primitive, its task, ruler, box, control and resources.

    The row always exists. A row with no cell is `unmeasured`; a row the
    pipeline refused carries its reopen trigger; a row that ran carries the
    number and the box beside it (TODO95 P2). The clock is the writer's:
    ``last_screened`` stays ``None`` here, so a reader that projects a logged
    screen never stamps a time it did not observe.
    """
    projected: dict[str, Any] = {
        "primitive": row.id,
        "axis": row.axis,
        "capability": row.capability_card,
        "status": RowStatus.UNMEASURED.value,
        "binding": None,
        "binding_reason": None,
        "task": None,
        "ruler": None,
        "rule": None,
        "box": {},
        "control": None,
        "measurement": None,
        "resource": {},
        "swapped": False,
        "defect": None,
        "trigger": None,
        "replay_hash": None,
        "last_screened": None,
    }
    if not row.available:
        projected["status"] = RowStatus.REFUSED.value
        projected["trigger"] = row.unavailable_reason
        return projected
    if cell is None:
        return projected

    status = CELL_STATUS[cell["status"]]
    projected["status"] = status
    projected["trigger"] = cell.get("reason")
    projected["defect"] = cell.get("defect") or cell.get("error")
    if "box" in cell:
        box = cell["box"]
        projected["box"] = box
        # The schedule names the task ``task_id``; the map's row names it
        # ``task``. One box, one spelling each: read the screen's, write the
        # map's (TODO97 S9c).
        projected["task"] = box.get("task") or box.get("task_id")
        projected["binding"] = cell.get("binding")
        projected["binding_reason"] = cell.get("binding_reason")
        projected["swapped"] = cell.get("swapped", False)
        projected["rule"] = cell.get("rule") or (
            "nearest-legal swap"
            if projected["swapped"]
            else "base box, one axis varied"
        )
        projected["ruler"] = cell.get("ruler")
        projected["control"] = {"val_acc": cell.get("control_val_acc")}
        projected["resource"] = {
            "walltime_s": cell.get("walltime_s"),
            "param_count": cell.get("param_count"),
            "within_ceiling": cell.get("within_ceiling"),
            **(cell.get("resource") or {}),
        }
        record = cell.get("record")
        if record:
            # The replay hash is the record's provenance, not a second hash:
            # a row whose claim cannot be replayed is not reproducible.
            projected["replay_hash"] = record["provenance"]["code_sha"]
    if projected["defect"]:
        lock = defect_lock(projected["task"], str(projected["defect"]))
        if lock is not None:
            projected["defect_class"] = lock.name
            projected["failing_test"] = lock.lock
    # The screen may already have triaged the state (an unimplemented ceiling
    # names the feature that would fit it); its declaration wins.
    projected["defect_class"] = cell.get("defect_class") or projected.get(
        "defect_class"
    )
    projected["failing_test"] = cell.get("failing_test") or projected.get(
        "failing_test"
    )
    if status is RowStatus.MEASURED:
        projected["measurement"] = {
            "val_acc": cell.get("val_acc"),
            "loss": cell.get("loss"),
            "primary": {
                "key": cell.get("metric_key"),
                "value": cell.get("metric_value"),
            },
        }
    return projected
