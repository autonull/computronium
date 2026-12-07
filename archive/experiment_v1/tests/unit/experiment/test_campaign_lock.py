"""The campaign lock: one owner, an owned child, and a paid budget.

The launch path is the one thing that must be boring: this lock runs a whole
campaign for a fraction of a second with a fake chunk, so a startup or
lifecycle regression fails here instead of in a session's lap.
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import TYPE_CHECKING

import pytest

from computronium.experiment.registry.campaign import (
    CampaignBusyError,
    CampaignConfig,
    CampaignLock,
    CampaignState,
    run_campaign,
    salvage_cycle,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_a_short_failure_spends_no_budget() -> None:
    state = CampaignState(hours=1.0).record(12.0, ok=False)
    assert (state.spent_s, state.chunks, state.failures) == (0.0, 1, 1)


def test_a_long_failure_spends_and_resets_the_failure_run() -> None:
    state = CampaignState(hours=1.0, failures=2).record(600.0, ok=False)
    assert state.spent_s == 600.0
    assert state.failures == 0


def test_the_budget_is_the_completed_chunks() -> None:
    state = CampaignState(hours=0.5).record(1800.0, ok=True)
    assert state.done
    assert state.remaining_s == 0.0


def test_a_second_owner_is_refused(tmp_path: Path) -> None:
    first = CampaignLock(tmp_path / "supervisor.pid").acquire()
    try:
        with pytest.raises(CampaignBusyError):
            CampaignLock(tmp_path / "supervisor.pid").acquire()
    finally:
        first.release()
    CampaignLock(tmp_path / "supervisor.pid").acquire().release()


def test_a_stale_owner_is_taken_over(tmp_path: Path) -> None:
    path = tmp_path / "supervisor.pid"
    path.write_text("999999", encoding="utf-8")
    lock = CampaignLock(path).acquire()
    assert lock.pid == os.getpid()
    lock.release()


def test_a_campaign_keeps_its_tasks_and_its_log(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    command = [sys.executable, "-c", "print('chunk spoke')"]
    seen: list[tuple[str, ...]] = []
    state = run_campaign(
        CampaignConfig(
            state_dir=state_dir,
            hours=0.001,
            chunk_s=0.5,
            tasks=("xor",),
            min_chunk_s=0.0,
        ),
        lambda _chunk, _dir, tasks: seen.append(tasks) or command,
    )
    assert seen and all(tasks == ("xor",) for tasks in seen)
    assert state.chunks >= 1
    assert state.tasks == ("xor",)
    assert "chunk spoke" in (tmp_path / "chunks.log").read_text(encoding="utf-8")
    assert not (tmp_path / "supervisor.pid").exists()
    second = run_campaign(
        CampaignConfig(
            state_dir=state_dir,
            hours=0.001,
            chunk_s=0.5,
            tasks=("iris",),
            min_chunk_s=0.0,
        ),
        lambda _chunk, _dir, _tasks: command,
    )
    # The spent budget is the campaign's: the second call resumes, reads the
    # declared schedule and spends no chunk it cannot pay for.
    assert second.tasks == ("xor",)
    assert second.chunks == state.chunks


def test_a_hung_chunk_is_killed_and_does_not_survive(tmp_path: Path) -> None:
    pid_path = tmp_path / "child.pid"
    command = [
        sys.executable,
        "-c",
        f"import os, time; open({str(pid_path)!r}, 'w').write(str(os.getpid())); "
        "time.sleep(60)",
    ]
    start = time.monotonic()
    run_campaign(
        CampaignConfig(
            state_dir=tmp_path / "state",
            hours=10.0,
            chunk_s=0.2,
            tasks=("xor",),
            min_chunk_s=0.5,
            grace_s=0.2,
            kill_grace_s=1.0,
        ),
        lambda _chunk, _dir, _tasks: command,
    )
    assert time.monotonic() - start < 20.0
    pid = int(pid_path.read_text(encoding="utf-8"))
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_a_deadline_kill_skips_the_poisoned_cycle(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    (state_dir / "checkpoint.json").write_text(
        '{"cycle": 3, "cycle_status": {}}', encoding="utf-8"
    )
    command = [sys.executable, "-c", "import time; time.sleep(60)"]
    state = run_campaign(
        CampaignConfig(
            state_dir=state_dir,
            hours=0.001,
            chunk_s=0.2,
            tasks=("xor",),
            min_chunk_s=0.0,
            grace_s=0.2,
            kill_grace_s=1.0,
        ),
        lambda _chunk, _dir, _tasks: command,
    )
    assert state.timeouts >= 1
    checkpoint = json.loads((state_dir / "checkpoint.json").read_text(encoding="utf-8"))
    assert checkpoint["cycle"] > 3
    assert checkpoint["cycle_status"]["3"] == "skipped"


def test_a_poisoned_cycle_is_skipped(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    (state_dir / "checkpoint.json").write_text(
        '{"cycle": 3, "cycle_status": {}}', encoding="utf-8"
    )
    assert salvage_cycle(state_dir) == 3
    data = (state_dir / "checkpoint.json").read_text(encoding="utf-8")
    assert '"skipped"' in data
    assert '"cycle": 4' in data
