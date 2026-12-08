"""Lock I7 (D21): a settle past its tolerance times out; it does not crash.

Measured 2026-12-08 (`scripts/probes/lazy_tolerance.py`): `lazy` at
``convergence_threshold=1e-6`` on digits completes in-process in ~109 s
at 1.8 GB peak — identical to 1e-5 — exhausting its 30 steps without
converging at either tolerance, as the protocol allows (max_steps is
the bound). Its sweep126 row died by SIGKILL ~121 s into a 577 s budget
under shared-machine load: an external kill inside budget. What the pool
owed that row — and got wrong in the deadline race — is the classification:
a worker lost after its budget is spent reads ``timeout``, whatever killed
it; one killed from outside under load reads ``instrument``, not ``crash``
(TODO128 R0).
"""

from __future__ import annotations

from computronium.lab.cell import CellSpec
from computronium.lab.pool import Pool, _expired_row
from computronium.lab.space import Box


class _ExpiredError(Exception):
    """A pebble-shaped worker loss: a message and an exit code."""

    def __init__(self, code: int) -> None:
        super().__init__("Abnormal termination")
        self.exitcode = code


def _spec(timeout_s: float = 577.0) -> CellSpec:
    return CellSpec(
        box=Box(dynamics="lazy").with_(
            params={"dynamics.convergence_threshold": 1e-6, "update.step_size": 0.1}
        ),
        task="digits",
        seed=38008358,
        epochs=10,
        fidelity="L0",
        threads=2,
        timeout_s=timeout_s,
    )


def test_a_worker_lost_past_its_budget_is_a_timeout() -> None:
    row = _expired_row(_spec(), elapsed_s=600.0, timeout_s=577.0, exc=_ExpiredError(-9))

    assert row.status == "timeout"
    assert "577 s" in (row.error or "")
    assert "600s" in (row.error or "")


def test_a_worker_killed_inside_its_budget_is_an_instrument() -> None:
    """D21's shape: SIGKILL at ~121 s of a 577 s budget is the machine's."""
    row = _expired_row(_spec(), elapsed_s=121.0, timeout_s=577.0, exc=_ExpiredError(-9))

    assert row.status == "error"
    assert row.cause == "instrument"
    assert row.exit_code == -9
    assert "signal 9" in (row.error or "")


def test_a_settle_past_its_tolerance_times_out() -> None:
    """A never-converging lazy settle under a short watchdog reads timeout."""
    spec = CellSpec(
        box=Box(dynamics="lazy").with_(
            params={"dynamics.convergence_threshold": 1e-12, "update.step_size": 0.1}
        ),
        task="xor",
        seed=1,
        epochs=1,
        threads=1,
        timeout_s=1.0,
    )

    result = Pool(workers=1).run(spec)

    assert result.status == "timeout"
    assert result.error is not None
    assert "1" in result.error
