"""Lock: "X hours" is a persisted, chunked, resumable contract (TODO123).

One process cannot hold eight hours in this session: a call is capped at
600 s and a restart kills a background job. The loop checkpoints each
cycle, so the campaign is chunked: the supervisor sums the completed
chunks against the requested budget, and a chunk that dies short is a
defect, not budget. The preflight refuses an unsolid run before a cycle.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.probes.todo123_campaign import (
    CampaignState,
    _chunk_command,
    _load,
    _salvage,
    _save,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_the_budget_is_the_completed_chunks() -> None:
    """Remaining is budget minus spent; a chunk never overspends it."""
    state = CampaignState(hours=2.0)
    assert state.remaining_s == pytest.approx(7200.0)
    assert state.done is False
    state = state.record(3600.0, ok=True)
    assert state.spent_s == pytest.approx(3600.0)
    assert state.remaining_s == pytest.approx(3600.0)
    state = state.record(3600.0, ok=True)
    assert state.done is True
    assert state.remaining_s == 0.0


def test_a_short_failed_chunk_is_a_defect_not_budget() -> None:
    """A failed chunk under a minute spends nothing and counts a failure."""
    state = CampaignState(hours=8.0).record(30.0, ok=False)
    assert state.spent_s == 0.0
    assert state.failures == 1
    state = state.record(1800.0, ok=False)
    assert state.spent_s == pytest.approx(1800.0)
    assert state.failures == 0


def test_a_completed_chunk_resets_the_failure_run() -> None:
    state = CampaignState(hours=8.0)
    for _ in range(3):
        state = state.record(10.0, ok=False)
    assert state.failures == 3
    state = state.record(600.0, ok=True)
    assert state.failures == 0


def test_the_state_round_trips(tmp_path: Path) -> None:
    """A restart resumes the budget, not a fresh one."""
    path = tmp_path / "supervisor.json"
    state = CampaignState(hours=8.0, spent_s=1200.0, chunks=2, last_cycle=9)
    _save(path, state)
    loaded = _load(path, 8.0)
    assert loaded == state
    assert loaded.remaining_s == pytest.approx(8 * 3600.0 - 1200.0)


def test_a_short_failure_skips_the_poisoned_cycle(tmp_path: Path) -> None:
    """A poisoned in-progress cycle is skipped, not retried forever."""
    import json

    checkpoint = tmp_path / "checkpoint.json"
    checkpoint.write_text(
        json.dumps({
            "cycle": 1,
            "cycle_status": {"0": "complete", "1": "in_progress"},
            "cycle_run_ids": {"1": "run-1"},
        })
    )
    assert _salvage(tmp_path) == 1
    data = json.loads(checkpoint.read_text())
    assert data["cycle"] == 2
    assert data["cycle_status"]["1"] == "skipped"
    assert data["cycle_status"]["0"] == "complete"


def test_the_chunk_command_is_the_loop_probe(tmp_path: Path) -> None:
    """The chunk runs the probe at its deadline, resuming the same state."""
    from argparse import Namespace

    args = Namespace(
        workers=3,
        threads=3,
        tasks="digits,char_ngram",
        store="results/todo123/loop.duckdb",
    )
    command = _chunk_command(args, 2400.0, tmp_path)
    assert command[1].endswith("todo123_loop.py")
    assert command[command.index("--hours") + 1] == "0.6667"
    assert command[command.index("--cycles") + 1] == "0"
    assert command[command.index("--state-dir") + 1] == str(tmp_path)
    assert command[command.index("--tasks") + 1] == "digits,char_ngram"
