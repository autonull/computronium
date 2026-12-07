"""Lock: "X hours" is a persisted, chunked, resumable contract (TODO123).

One process cannot hold eight hours in this session: a call is capped at 600 s
and a restart kills a background job. The loop checkpoints each cycle, so the
campaign is chunked: the supervisor sums the completed chunks against the
requested budget, and a chunk that dies short is a defect, not budget. The
preflight refuses an unsolid run before a cycle.

The supervisor is the library's (`experiment/registry/campaign.py`); the probe
supplies the loop's command and the schedule.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.experiment.registry.campaign import (
    CampaignState,
    loop_cycle,
    salvage_cycle,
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
    path.write_text(json.dumps(state.to_dict()), encoding="utf-8")
    loaded = CampaignState.from_dict(json.loads(path.read_text(encoding="utf-8")))
    assert loaded == state
    assert loaded.remaining_s == pytest.approx(8 * 3600.0 - 1200.0)


def test_a_short_failure_skips_the_poisoned_cycle(tmp_path: Path) -> None:
    """A poisoned in-progress cycle is skipped, not retried forever."""
    checkpoint = tmp_path / "checkpoint.json"
    checkpoint.write_text(
        json.dumps({
            "cycle": 1,
            "cycle_status": {"0": "complete", "1": "in_progress"},
            "cycle_run_ids": {"1": "run-1"},
        })
    )
    assert salvage_cycle(tmp_path) == 1
    data = json.loads(checkpoint.read_text())
    assert data["cycle"] == 2
    assert data["cycle_status"]["1"] == "skipped"
    assert data["cycle_status"]["0"] == "complete"
    assert loop_cycle(tmp_path) == 2
