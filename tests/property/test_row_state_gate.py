"""One row-state source for the writer and the gate (TODO97 S5h).

The screen wrote ``defect`` and the audit compared ``defective``, so the gate's
lock predicates could never fire: a defective row without a failing test passed
the audit. These tests remove the mechanism and fail: the writer's state is the
gate's, the gate reports a missing lock, and each declared defect class stamps
its lock from the one register.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.experiment.sec_census import build_census
from computronium.experiment.sec_rows import CensusRow, defect_lock, map_row
from computronium.experiment.sec_status import (
    CELL_STATUS,
    RowStatus,
    missing_locks,
)
from scripts.audit import row_without_lock

if TYPE_CHECKING:
    from pathlib import Path


def _cell(task: str, defect: str) -> dict[str, object]:
    return {
        "status": "DEFECT",
        "defect": defect,
        "box": {"task": task},
    }


def _row(task: str, defect: str) -> dict[str, object]:
    entry = build_census()[0]
    return map_row(CensusRow.from_entry(entry), _cell(task, defect))


def test_a_runtime_error_symptom_files_the_class_the_register_names() -> None:
    """A traceback is filed by its mechanism, not by naming it in prose."""
    assert (
        defect_lock(
            "tiny_shakespeare",
            "Training failed: \"normal_kernel_cuda\" not implemented for 'Long'",
        ).name
        == "token_capable_substrate"
    )
    assert (
        defect_lock(
            "tiny_shakespeare",
            "Training failed: SurrogateCredit: the geometry carries no hard top-k "
            "gate; a surrogate without a selection is not an estimator",
        ).name
        == "surrogate_without_gate"
    )
    assert (
        defect_lock(
            "tiny_shakespeare",
            "Training failed: The size of tensor a (128) must match the size of "
            "tensor b (32) at non-singleton dimension 1",
        ).name
        == "token_shape"
    )
    # The dtype symptom is the token-lane dtype row: T1 landed its lock.
    assert (
        defect_lock(
            "tiny_shakespeare",
            "Training failed: mat1 and mat2 must have the same dtype, but got Long",
        ).name
        == "token_capable_dtype"
    )
    assert (
        defect_lock("mnist", "param_count 234898 over ceiling").name
        == "ceiling_overrun"
    )


def test_the_writer_emits_the_gates_state() -> None:
    """The cell statuses map onto the declared row states, in both readers."""
    assert CELL_STATUS["DEFECT"] is RowStatus.DEFECTIVE
    assert _row("mnist", "param_count 900 over ceiling")["status"] == (
        RowStatus.DEFECTIVE
    )


@pytest.mark.parametrize(
    ("task", "defect", "defect_class"),
    [
        ("mnist", "param_count 900 over ceiling", "ceiling_overrun"),
        (
            "cartpole",
            "a sequence geometry reads x (time, batch, input); got x (1, 4)",
            "time_major_credit",
        ),
        (
            "copy_task",
            "NcaGeometry: flattened input has 21 features, but grid requires 784",
            "grid_from_input_shape",
        ),
        (
            "copy_task",
            "Class values must be smaller than num_classes",
            "class_vocabulary",
        ),
        (
            "cartpole",
            "Trying to backward through the graph a second time",
            "recurrent_state_detach",
        ),
        (
            "tiny_shakespeare",
            "geometry × task token-lane disagreement: geometry=feedforward",
            "token_lane",
        ),
        (
            "tiny_shakespeare",
            "Expected input batch_size (4096) to match target batch_size (32)",
            "token_shape",
        ),
        (
            "tiny_shakespeare",
            "expected m1 and m2 to have the same dtype, but got: long int != float",
            "token_shape",
        ),
    ],
)
def test_every_declared_defect_class_stamps_its_lock(
    task: str, defect: str, defect_class: str
) -> None:
    row = _row(task, defect)
    lock = defect_lock(task, defect)

    assert lock is not None
    assert row["defect_class"] == defect_class
    assert row["failing_test"] == lock.lock


def test_an_unimplemented_ceiling_row_carries_its_capability_lock() -> None:
    """A box statement names the feature that would fit it, not a failing defect."""
    from computronium.experiment.sec_rows import CEILING_FLOOR_LOCK

    entry = build_census()[0]
    cell = {
        "status": "UNIMPLEMENTED",
        "defect": "param_count 628280 over ceiling; its tightest sizing is 628280",
        "defect_class": "ceiling_floor",
        "failing_test": CEILING_FLOOR_LOCK,
        "box": {"task": "mnist"},
    }

    row = map_row(CensusRow.from_entry(entry), cell)

    assert row["status"] is RowStatus.UNIMPLEMENTED
    assert row["failing_test"] == cell["failing_test"]
    assert missing_locks(row) == []


def test_every_declared_lock_names_a_real_test() -> None:
    """A lock nobody can run is a record gap, not a closure (TODO121 R3).

    The ceiling row named a test that no longer exists: the row's class was
    declared, but its lock could be neither red nor green. The register is
    the one source, so every lock it stamps must resolve to a test function
    in a file git tracks.
    """
    import re
    from pathlib import Path

    from computronium.experiment.sec_rows import CEILING_FLOOR_LOCK, DEFECT_LOCKS

    for lock in (*(item.lock for item in DEFECT_LOCKS), CEILING_FLOOR_LOCK):
        path, _, test = lock.partition("::")
        source = Path(path)
        assert source.is_file(), f"{lock}: no such file"
        defined = re.search(
            rf"^(?:async )?def {re.escape(test)}\(",
            source.read_text(encoding="utf-8"),
            re.M,
        )
        assert defined is not None, f"{lock}: no such test"


def test_a_delta_screen_reruns_a_defective_row() -> None:
    """The delta stops being 'delta' if a fixed defect stays screened forever."""
    from computronium.experiment.sec_loop import _delta_entries

    entry = build_census()[0]
    map_data = {
        "primitives": {
            entry.id: {"last_screened": "2026-11-20T00:00:00", "status": "defective"}
        }
    }

    assert [e.id for e in _delta_entries([entry], map_data)] == [entry.id]

    map_data["primitives"][entry.id]["status"] = RowStatus.MEASURED
    assert _delta_entries([entry], map_data) == []


def _write_map(path: Path, row: dict[str, object]) -> None:
    path.write_text(
        json.dumps({"primitives": {"primitive.geometry.nca": row}}),
        encoding="utf-8",
    )


def test_a_defect_row_without_a_lock_is_a_finding(tmp_path: Path) -> None:
    path = tmp_path / "map.json"
    _write_map(path, {"primitive": "primitive.geometry.nca", "status": "defective"})

    findings = row_without_lock([path])
    assert len(findings) == 1
    assert "failing_test" in findings[0].detail

    _write_map(
        path,
        {
            "primitive": "primitive.geometry.nca",
            "status": "defective",
            "failing_test": "tests/property/test_family_defect_locks.py::x",
        },
    )
    assert row_without_lock([path]) == []


def test_an_undeclared_state_is_a_finding(tmp_path: Path) -> None:
    """The deleted vocabulary cannot return as a quiet row."""
    path = tmp_path / "map.json"
    _write_map(path, {"primitive": "primitive.geometry.nca", "status": "defect"})

    findings = row_without_lock([path])
    assert len(findings) == 1
    assert "no declared state" in findings[0].detail


def test_a_refused_row_is_quiet_and_an_impossible_row_owes_two_locks(
    tmp_path: Path,
) -> None:
    assert missing_locks({"status": RowStatus.REFUSED}) == []
    assert missing_locks({"status": RowStatus.IMPOSSIBLE}) == [
        "refusal_test",
        "necessity_test",
    ]
