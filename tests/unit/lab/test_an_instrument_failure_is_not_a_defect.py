"""Lock R0 (TODO128): an instrument failure is a cause, never a verdict.

Measured 2026-12-08, the 3-task sweep: 43 ``error`` rows, of which 37 were
CUBLAS and out-of-memory failures at three workers, read as broken
primitives. The machine refusing gets a cause of its own: never work, never
a defect, never a bar.
"""

from __future__ import annotations

import pytest

from computronium.experiment.schema.record import FailureCause
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.health import health, render
from computronium.lab.instrument import cause_of
from computronium.lab.pool import _expired_row
from computronium.lab.queue import queue
from computronium.lab.space import Box
from computronium.lab.triage import triage


class _KilledError(Exception):
    """A pebble-shaped worker loss: a message and a signal."""

    def __init__(self, signal: int) -> None:
        super().__init__("Abnormal termination")
        self.exitcode = -signal


def _spec() -> CellSpec:
    return CellSpec(box=Box(dynamics="lazy"), task="digits", seed=1, timeout_s=577.0)


def _row(**changes: object) -> CellResult:
    base: dict[str, object] = {
        "spec": CellSpec(box=Box(dynamics="muon"), task="digits", seed=1),
        "status": "error",
        "error": "CUDA error: CUBLAS_STATUS_ALLOC_FAILED",
        "cause": FailureCause.INSTRUMENT.value,
        "ruler": "val_acc",
        "direction": "maximize",
        "bar": 0.132,
    }
    base.update(changes)
    return CellResult(**base)  # type: ignore[arg-type]


def test_a_cublas_allocation_failure_is_the_instrument() -> None:
    error = RuntimeError("CUDA error: CUBLAS_STATUS_ALLOC_FAILED")

    assert cause_of(error) == FailureCause.INSTRUMENT


def test_a_genuine_runtime_error_is_the_primitive() -> None:
    assert cause_of(RuntimeError("mat1 and mat2 shapes cannot be multiplied")) is None


def test_a_cuda_fault_in_the_primitives_own_indexing_is_the_primitive() -> None:
    error = RuntimeError("CUDA error: an illegal memory access was encountered")

    assert cause_of(error) is None


@pytest.mark.timeout(300)
def test_an_instrument_row_is_not_work() -> None:
    answer = triage(_row())

    assert answer.kind == "instrument"
    assert not answer.is_work
    assert answer.mechanism is not None


def test_a_legacy_runtime_error_row_rereads_as_instrument() -> None:
    """B6: rows stored before the typed cause keep the device's words.

    Measured on sweep126's stored rows: 8 ``runtime_error`` rows carry
    CUBLAS text in their error field; a re-read names them instrument,
    a genuine runtime error stays error.
    """
    legacy = _row(cause=FailureCause.RUNTIME_ERROR.value)
    rows = health([legacy], tasks=["digits"], axes=["dynamics"])

    assert [row.kind for row in rows] == ["instrument"]
    assert not rows[0].is_work

    genuine = _row(
        cause=FailureCause.RUNTIME_ERROR.value,
        error="Training failed: mat1 and mat2 shapes cannot be multiplied",
    )
    rows = health([genuine], tasks=["digits"], axes=["dynamics"])
    assert [row.kind for row in rows] == ["error"]


def test_the_matrix_reads_an_instrument_row_apart_from_the_bar() -> None:
    rows = health([_row()], tasks=["digits"], axes=["dynamics"])

    assert [row.kind for row in rows] == ["instrument"]
    assert not rows[0].is_work
    page = render(rows, ["dynamics"], ["digits"])
    assert "| instrument |" in page
    assert "broken on every task" not in page


def test_an_instrument_row_opens_no_defect() -> None:
    rows = health([_row()], tasks=["digits"], axes=["dynamics"])

    assert queue(rows) == []


def test_a_worker_killed_inside_its_budget_is_an_instrument() -> None:
    row = _expired_row(_spec(), 121.0, 577.0, _KilledError(9))

    assert row.status == "error"
    assert row.cause == FailureCause.INSTRUMENT.value
    assert row.exit_code == -9


def test_a_worker_lost_on_its_own_stays_a_crash() -> None:
    row = _expired_row(_spec(), 121.0, 577.0, _KilledError(11))

    assert row.status == "crash"
    assert row.cause is None


_ASSERT_TEXT = (
    "Training failed: CUDA error: device-side assert triggered\n"
    "Search for `cudaErrorAssert' in https://docs.nvidia.com/cuda/\n"
)
_STICKY_TEXT = (
    "AcceleratorError: CUDA error: device-side assert triggered\n"
    "CUDA kernel errors might be asynchronously reported at some other API call\n"
    "Sticky error detected\n"
    "Returning 710 (CUDA_ERROR_ASSERT) from cuStreamGetCaptureInfo_v3\n"
)


def test_a_device_side_assert_is_the_primitives_runtime_error() -> None:
    """The trigger cell (measured: sweep128 copy_task #51) is a verdict.

    Its own indexing asserted; the cause names it ``runtime_error`` —
    never ``None``, never instrument — so the row opens work.
    """

    assert cause_of(RuntimeError(_ASSERT_TEXT)) == FailureCause.RUNTIME_ERROR


def test_a_sticky_cuda_context_is_the_instrument() -> None:
    """Fallout rows never ran an epoch: the context was already gone.

    Measured on sweep128: 825 cells after the trigger read sticky
    error 710 with ``epochs=0``; the cell's own code was never reached.
    """

    assert cause_of(RuntimeError(_STICKY_TEXT)) == FailureCause.INSTRUMENT


def test_a_legacy_uncaused_sticky_row_rereads_as_instrument() -> None:
    """Stored fallout carries cause ``None``; the re-read names it.

    sweep128's 442 breast_cancer rows are stored uncaused with sticky
    text; an assert-only uncaused row (a trigger stored before the
    naming) stays ``error``.
    """
    fallout = _row(cause=None, error=_STICKY_TEXT)
    rows = health([fallout], tasks=["digits"], axes=["dynamics"])

    assert [row.kind for row in rows] == ["instrument"]
    assert not rows[0].is_work

    trigger = _row(cause=None, error=_ASSERT_TEXT)
    rows = health([trigger], tasks=["digits"], axes=["dynamics"])
    assert [row.kind for row in rows] == ["error"]
