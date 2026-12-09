"""Lock V3: the campaign runs in chunks from its state, not in-process.

``comp campaign --hours`` is the supervisor's surface: the resolved
configuration (the store, the run's own flags) is persisted beside the
state, the schedule is the state's tasks, and each chunk is one child
that walks the loop's cycles. A restart resumes from that state; nothing
about the run lives only in the parent's memory.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.lab import campaign as campaign_module
from computronium.lab import cli
from computronium.lab.campaign import CampaignConfig, CampaignState
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.config import LabConfig
from computronium.lab.space import Box

if TYPE_CHECKING:
    import pytest

    from computronium.lab.store import Store


def _cell(seed: int, task: str) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(), task=task, seed=seed, epochs=1),
        status="ok",
        metrics={"val_acc": 0.9},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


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

    def _jobs(_config: LabConfig, store: Store, task: str):
        named.append(task)

        def _job() -> None:
            store.append(_cell(len(named), task))
            time.sleep(0.02)

        yield "tune", _job

    monkeypatch.setattr(cli, "_cycle_jobs", _jobs)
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


def test_a_resume_names_the_state_schedule_not_the_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A resume keeps its task set: the page cannot drift onto a newer order."""

    def _supervise(config, command, on_chunk=None):
        return CampaignState(
            hours=config.hours,
            spent_s=600.0,
            chunks=1,
            tasks=("cartpole",),
            schedule=(("cartpole", "untouched"),),
            last_cycle=1,
        )

    monkeypatch.setattr(campaign_module, "run_campaign", _supervise)
    code = cli.main([
        "campaign",
        "--tasks",
        "cifar10,circles",
        "--store",
        str(tmp_path / "run8h.sqlite3"),
        "--hours",
        "1",
        "--chunk-s",
        "540",
    ])
    assert code == 0
    page = (tmp_path / "campaign.md").read_text(encoding="utf-8")
    assert "# Campaign: 1 task(s), 1 h" in page
    assert "- schedule: cartpole (untouched)" in page
    assert "- next: cycle 0 at cartpole" in page


def test_a_chunk_never_waits_past_the_ten_minute_ceiling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The chunk's grace may not push the supervisor's call past 600 s."""
    waits: list[float | None] = []

    class Child:
        def wait(self, timeout: float | None = None) -> int:
            waits.append(timeout)
            if len(waits) == 1:
                raise subprocess.TimeoutExpired("chunk", timeout or 0.0)
            return 0

        def terminate(self) -> None: ...

        def kill(self) -> None: ...

    monkeypatch.setattr(
        campaign_module.subprocess, "Popen", lambda *_args, **_kwargs: Child()
    )
    code = campaign_module._exec(
        ["true"],
        io.StringIO(),
        cwd=None,
        chunk_s=540.0,
        grace_s=180.0,
        kill_grace_s=10.0,
    )
    assert code == campaign_module.TIMEOUT_EXIT
    assert waits[0] is not None
    assert waits[0] <= campaign_module.CEILING_S


def test_the_page_names_the_closed_and_skipped_cycles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The page is a result, not a salvage count: it names each cycle."""
    store_path = tmp_path / "run.sqlite3"
    state_dir = store_path.with_suffix("") / "state"
    state_dir.mkdir(parents=True)
    (state_dir / "checkpoint.json").write_text(
        json.dumps({
            "cycle": 3,
            "cycle_status": {"0": "done", "1": "skipped", "2": "done"},
        }),
        encoding="utf-8",
    )

    def _supervise(config, command, on_chunk=None):
        return CampaignState(
            hours=config.hours,
            spent_s=360.0,
            chunks=1,
            last_cycle=3,
            tasks=config.tasks,
        )

    monkeypatch.setattr(campaign_module, "run_campaign", _supervise)
    code = cli.main([
        "campaign",
        "--tasks",
        "digits",
        "--store",
        str(store_path),
        "--hours",
        "0.1",
        "--chunk-s",
        "300",
    ])
    assert code == 0
    page = (tmp_path / "campaign.md").read_text(encoding="utf-8")
    assert "- cycles: 2 closed, 0 repeated, 1 skipped, 0 interrupted" in page
    assert "- next: cycle 3 at digits" in page


def test_a_cycle_that_spends_no_cell_stops_the_cycle_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A measured star is not a cycle: the schedule is exhausted."""
    store_path = tmp_path / "run.sqlite3"
    named: list[str] = []

    def _jobs(_config: LabConfig, _store: Store, task: str):
        named.append(task)
        yield "tune", lambda: None

    monkeypatch.setattr(cli, "_cycle_jobs", _jobs)
    config = LabConfig(store=store_path, tasks=["digits"], chunk_s=5.0)
    args = cli._parser().parse_args([
        "campaign",
        "--cycle",
        "--tasks",
        "digits",
        "--store",
        str(store_path),
        "--chunk-s",
        "5",
    ])
    assert cli._campaign_cycle(args, config) == campaign_module.NO_WORK_EXIT
    assert named == ["digits"]
    state_dir = store_path.with_suffix("") / "state"
    saved = json.loads((state_dir / "checkpoint.json").read_text(encoding="utf-8"))
    assert saved["cycle_status"]["0"] == "repeat"


def test_a_no_work_chunk_ends_the_supervisor(tmp_path: Path) -> None:
    """A chunk with nothing to measure is a stop, not a failure or a retry."""
    state_dir = tmp_path / "run" / "state"

    def _command(
        _chunk_s: float, _state_dir: Path, _schedule: tuple[str, ...]
    ) -> list[str]:
        return [
            sys.executable,
            "-c",
            f"raise SystemExit({campaign_module.NO_WORK_EXIT})",
        ]

    state = campaign_module.run_campaign(
        CampaignConfig(
            state_dir=state_dir,
            hours=10.0,
            chunk_s=60.0,
            tasks=("digits",),
        ),
        _command,
    )
    assert state.chunks == 1
    assert state.failures == 0
    assert state.stopped == "no work left"
