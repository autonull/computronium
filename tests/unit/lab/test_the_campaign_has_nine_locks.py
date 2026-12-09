"""Lock V3: the campaign supervisor keeps its nine launch locks."""

from __future__ import annotations

import io
import json
import os
import sys
from typing import TYPE_CHECKING

import pytest

from computronium.lab import campaign as campaign_module
from computronium.lab.campaign import (
    LAUNCH_LOCKS,
    CampaignBusyError,
    CampaignConfig,
    CampaignLock,
    CampaignState,
    run_campaign,
    salvage_cycle,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_the_campaign_has_nine_locks() -> None:
    assert len(LAUNCH_LOCKS) == 9
    assert [lock.name for lock in LAUNCH_LOCKS] == [f"L{i}" for i in range(1, 10)]
    assert all(lock.guarantee and lock.mechanism for lock in LAUNCH_LOCKS)


def test_a_short_failure_spends_no_budget() -> None:
    state = CampaignState(hours=1.0).record(12.0, ok=False)
    assert (state.spent_s, state.chunks, state.failures) == (0.0, 1, 1)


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


def test_a_timeout_skips_the_poisoned_cycle(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    (state_dir / "checkpoint.json").write_text(
        '{"cycle": 3, "cycle_status": {}}', encoding="utf-8"
    )
    assert salvage_cycle(state_dir) == 3
    data = json.loads((state_dir / "checkpoint.json").read_text(encoding="utf-8"))
    assert data["cycle_status"]["3"] == "skipped"
    assert data["cycle"] == 4


def test_the_child_speaks_unbuffered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, str] = {}

    class _Child:
        pid = os.getpid()

        def wait(self, timeout: float | None = None) -> int:
            return 0

    def _popen(_command, **kwargs):
        seen.update(kwargs["env"])
        return _Child()

    monkeypatch.setattr(campaign_module.subprocess, "Popen", _popen)
    campaign_module._exec(
        ["true"],
        io.StringIO(),
        cwd=None,
        chunk_s=1.0,
        grace_s=0.0,
        kill_grace_s=1.0,
    )
    assert seen["PYTHONUNBUFFERED"] == "1"


def test_a_campaign_keeps_its_schedule_and_its_log(tmp_path: Path) -> None:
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
