"""The loop writes reports, not tables: md, JSON and HTML per pass.

Each pass archives the same report data in all three formats under
``reports/``; the ExperimentBatch files still hold exactly two tables.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import scan_batches, tables_in
from computronium.measure.loop import run_loop

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.timeout(300)
def test_each_pass_archives_a_report_in_three_formats(tmp_path: Path) -> None:
    results_dir = tmp_path / "exp"
    outcome = run_loop(
        results_dir=results_dir,
        budget_results=2,
        tasks=["xor"],
        workers=1,
        device="cpu",
    )

    assert outcome.passes
    reports = results_dir / "reports"
    for suffix in ("md", "json", "html"):
        assert (reports / f"pass-0000.{suffix}").exists()

    data = json.loads((reports / "pass-0000.json").read_text(encoding="utf-8"))
    for key in ("counts", "coverage", "failures", "tests", "batches", "progress"):
        assert key in data
    assert "## Coverage gate" in (reports / "pass-0000.md").read_text(encoding="utf-8")

    for snap in scan_batches(results_dir):
        assert tables_in(snap.path) == {"experiment_batches", "results"}
