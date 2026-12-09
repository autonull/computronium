"""Lock V10: a cycle is its jobs, and a chunk is the clock that holds them.

Measured 2026-12-09: four chunks ran `cartpole`, `char_ngram` and
`cifar10` and no cycle closed. A cycle is hours of ladders, so a chunk
killed it in flight and the supervisor salvaged it as `skipped` — the
work was never finished, only repeated by the next rotation. A cycle now
ends at a job boundary: the chunk's clock stops between jobs, the
checkpoint names the jobs it finished, and the next chunk resumes the
same cycle at its next job.
"""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING

from computronium.lab import campaign as campaign_module
from computronium.lab import cli
from computronium.lab.campaign import (
    advance_job,
    cycle_jobs,
    finish_cycle,
    salvage_cycle,
    start_cycle,
)
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.config import LabConfig
from computronium.lab.space import Box

if TYPE_CHECKING:
    from pathlib import Path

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


def _walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, chunk_s: float
) -> tuple[list[str], dict, int]:
    from computronium.lab.store import Store

    store_path = tmp_path / "run.sqlite3"
    ran: list[str] = []

    def _jobs(_config: LabConfig, store: Store, task: str):
        def _job(name: str, seed: int):
            def run() -> None:
                ran.append(name)
                store.append(_cell(seed, task))
                time.sleep(0.1)

            return run

        yield "tune", _job("tune", 0)
        yield "arm:b", _job("arm:b", 1)

    monkeypatch.setattr(cli, "_cycle_jobs", _jobs)
    config = LabConfig(store=store_path, tasks=["digits"], chunk_s=chunk_s)
    args = cli._parser().parse_args([
        "campaign",
        "--cycle",
        "--tasks",
        "digits",
        "--store",
        str(store_path),
        "--chunk-s",
        f"{chunk_s:g}",
    ])
    assert cli._campaign_cycle(args, config) == 0
    state_dir = store_path.with_suffix("") / "state"
    saved = json.loads((state_dir / "checkpoint.json").read_text(encoding="utf-8"))
    return ran, saved, len(Store(store_path).results())


def test_a_cycle_resumes_at_its_next_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The chunk's clock ends between jobs; the next chunk keeps the cycle."""
    ran, saved, cells = _walk(tmp_path, monkeypatch, chunk_s=0.05)
    assert ran == ["tune"]
    assert cells == 1
    assert saved["cycle_status"] == {"0": "running"}
    assert saved["cycle_job"] == {"cycle": 0, "jobs": ["tune"]}


def test_a_finished_job_is_not_run_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A resume starts after the jobs it did, and closes the same cycle."""
    _ran, _saved, cells = _walk(tmp_path, monkeypatch, chunk_s=0.05)
    assert cells == 1
    ran, saved, cells = _walk(tmp_path, monkeypatch, chunk_s=0.05)
    assert ran == ["arm:b"]
    assert cells == 2
    assert saved["cycle_status"]["0"] == "done"
    assert saved["cycle"] == 1
    assert "cycle_job" not in saved


def test_a_salvaged_cycle_forgets_its_jobs(tmp_path: Path) -> None:
    """A poisoned cycle is skipped; its jobs are not a resume point."""
    state_dir = tmp_path / "state"
    cycle = start_cycle(state_dir)
    advance_job(state_dir, cycle, "tune")
    assert cycle_jobs(state_dir) == ("tune",)

    salvage_cycle(state_dir)

    assert campaign_module.loop_cycle(state_dir) == cycle + 1
    assert cycle_jobs(state_dir) == ()
    saved = json.loads((state_dir / "checkpoint.json").read_text(encoding="utf-8"))
    assert saved["cycle_status"][str(cycle)] == "skipped"


def test_a_closed_cycle_has_no_resume_point(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    cycle = start_cycle(state_dir)
    advance_job(state_dir, cycle, "tune")

    finish_cycle(state_dir, cycle)

    assert cycle_jobs(state_dir) == ()
    assert campaign_module.loop_cycle(state_dir) == cycle + 1
