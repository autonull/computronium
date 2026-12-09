"""Lock V3: the campaign runs in chunks from its state, not in-process.

``comp campaign --hours`` is the supervisor's surface: the resolved
configuration (the store, the run's own flags) is persisted beside the
state, the schedule is the state's tasks, and each chunk is one child
that walks the loop's cycles. A restart resumes from that state; nothing
about the run lives only in the parent's memory.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.lab import campaign as campaign_module
from computronium.lab import cli
from computronium.lab.campaign import CampaignState
from computronium.lab.config import LabConfig

if TYPE_CHECKING:
    import pytest


def test_the_campaign_persists_its_schedule_and_builds_its_chunk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "run8h.sqlite3"
    built: list[list[str]] = []

    def _supervise(config, command, on_chunk=None):
        built.append(list(command(config.chunk_s, config.state_dir, config.tasks)))
        state = CampaignState(
            hours=config.hours,
            spent_s=60.0,
            chunks=1,
            last_cycle=1,
            tasks=config.tasks,
        )
        if on_chunk is not None:
            on_chunk(state, 60.0, True)
        return state

    monkeypatch.setattr(campaign_module, "run_campaign", _supervise)
    code = cli.main([
        "campaign",
        "--tasks",
        "xor",
        "--store",
        str(store_path),
        "--hours",
        "1",
        "--chunk-s",
        "60",
    ])
    assert code == 0
    assert len(built) == 1
    command = built[0]
    assert "--cycle" in command
    declaration = Path(command[command.index("--config") + 1])
    assert command[command.index("--tasks") + 1] == "xor"
    assert command[command.index("--chunk-s") + 1] == "60.0"
    saved = json.loads(declaration.read_text(encoding="utf-8"))
    assert saved["tasks"] == ["xor"]
    assert saved["store"] == str(store_path)
    assert saved["chunk_s"] == 60.0
    page = (tmp_path / "campaign.md").read_text(encoding="utf-8")
    assert "# Campaign: 1 task(s), 1 h" in page
    assert "- schedule: xor" in page
    assert "- spent: 0.017 h over 1 chunk(s)" in page
    assert "campaign: chunk 1 1.0 min cycle 1" in capsys.readouterr().out


def test_a_chunk_walks_the_cycles_until_its_clock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    named: list[str] = []

    def _star(_config: LabConfig, _store: object, task: str) -> None:
        named.append(task)
        time.sleep(0.02)

    monkeypatch.setattr(cli, "_campaign_star", _star)
    args = cli._parser().parse_args([
        "campaign",
        "--tasks",
        "first,second",
        "--store",
        str(store_path),
        "--hours",
        "1",
        "--chunk-s",
        "0.2",
        "--cycle",
    ])
    config = LabConfig(store=store_path, tasks=["first", "second"], chunk_s=0.2)
    assert cli._campaign_cycle(args, config) == 0
    assert named[:2] == ["first", "second"]
    state_dir = store_path.with_suffix("") / "state"
    saved = json.loads((state_dir / "checkpoint.json").read_text(encoding="utf-8"))
    assert saved["cycle"] == len(named)
    assert set(saved["cycle_status"].values()) == {"done"}


def test_the_supervisor_needs_a_budget(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main([
        "campaign",
        "--tasks",
        "xor",
        "--store",
        str(tmp_path / "lab.sqlite3"),
        "--chunk-s",
        "60",
    ])
    assert code == 2
    assert "needs a budget (--hours)" in capsys.readouterr().out
