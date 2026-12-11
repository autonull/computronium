"""A resumed search continues its study in the same ExperimentBatch file.

The header budget is the total; an interrupted run (simulated by a
new-results cap) resumes under the same id and spends the rest.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import scan_batches
from computronium.measure.search import SearchSpec, run_search

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.timeout(300)
def test_a_resumed_search_continues_its_study(tmp_path: Path) -> None:
    results_dir = tmp_path / "exp"
    spec = SearchSpec(
        task="xor", trials=4, workers=1, device="cpu", batch_id="resume-s"
    )
    first = run_search(results_dir, spec, max_new_results=2)
    assert first.spent == 2

    second = run_search(results_dir, spec)

    assert second.path == first.path
    assert second.spent == 4
    snapshots = scan_batches(results_dir)
    assert len(snapshots) == 1
    trials = [row.trial for row in snapshots[0].results]
    assert len(trials) == 4
    assert len(set(trials)) == 4
