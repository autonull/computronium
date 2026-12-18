"""A resumed search continues its study in the same ExperimentBatch file.

The header budget is the total; an interrupted run (simulated by a
new-results cap) resumes under the same id and spends the rest.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import scan_batches
from computronium.measure.search import SearchSpec, halving_sizes, run_search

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


@pytest.mark.timeout(300)
def test_a_resumed_bracket_promotes_its_winner(tmp_path: Path) -> None:
    """A bracket interrupted after its first rung resumes into its long rung."""
    results_dir = tmp_path / "exp"
    spec = SearchSpec(
        task="xor", trials=3, workers=1, device="cpu", batch_id="resume-promote"
    )
    first = run_search(results_dir, spec, max_new_results=2)
    assert first.spent == 2
    assert "cap" in first.stopped

    second = run_search(results_dir, spec)

    assert second.spent == 3
    rows = scan_batches(results_dir)[0].results
    assert sorted(row.epochs_run for row in rows) == [1, 1, 3]


@pytest.mark.timeout(300)
def test_a_duplicate_draw_is_replaced_and_then_exhausts(tmp_path: Path) -> None:
    """One declared arm cannot refill a rung: the duplicate is skipped, not spent."""
    results_dir = tmp_path / "exp"
    spec = SearchSpec(
        task="xor",
        trials=2,
        choices="geometry",
        numeric_settings="",
        levels_override={"geometry": ["feedforward"]},
        workers=1,
        device="cpu",
        batch_id="resume-duplicate",
    )
    first = run_search(results_dir, spec, max_new_results=1)
    assert first.spent == 1

    second = run_search(results_dir, spec)

    assert second.spent == 1
    assert second.written == 0
    assert "exhausted" in second.stopped
    assert len(scan_batches(results_dir)[0].results) == 1


@pytest.mark.parametrize(
    ("budget", "expected"),
    [(1, (1,)), (2, (2,)), (3, (2, 1)), (4, (3, 1)), (5, (3, 2)), (7, (5, 2))],
)
def test_a_bracket_spends_its_whole_budget(
    budget: int, expected: tuple[int, ...]
) -> None:
    """Every declared result is a rung row: leftover joins the first rung."""
    sizes = halving_sizes(budget, 2, 2)

    assert sizes == expected
    assert sum(sizes) == budget
