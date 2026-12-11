"""A refusal spends no measurement: budget counts measured results only.

The loop's first xor entries include a system the legality code refuses
on xor; its refused row is written by the parent, spends none of the
result budget, and the loop spends exactly its non-refused rows.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import scan_batches
from computronium.measure.loop import run_loop

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.timeout(300)
def test_refused_entries_cost_no_budget(tmp_path: Path) -> None:
    results_dir = tmp_path / "exp"
    outcome = run_loop(
        results_dir=results_dir,
        budget_results=6,
        tasks=["xor"],
        workers=1,
        device="cpu",
    )

    snapshots = scan_batches(results_dir)
    rows = [row for snap in snapshots for row in snap.results]
    refused = [row for row in rows if row.status == "refused"]
    assert refused, "expected at least one refused entry among the first xor entries"
    assert all(row.epochs_run == 0 and row.walltime_s == 0.0 for row in refused)
    assert outcome.spent == len(rows) - len(refused)
    assert outcome.spent <= 6
    assert not (results_dir / "supervisor.lock").exists()
