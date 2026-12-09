"""Lock R2: a round measures only the missing cells, and a budget stops the lane.

The store's keys are the declaration's identity, so a stopped round
resumes and a re-read measures nothing. The run lane never refreshes:
planting a measured cell and running twice must land the same rows.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from computronium.lab import cli, pilot
from computronium.lab import round as round_module
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.config import LabConfig
from computronium.lab.pilot import Price
from computronium.lab.round import Job, RoundPlan
from computronium.lab.space import AXES, Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    import pytest

ROOT = Path(__file__).resolve().parents[3]
BASELINE = ROOT / "configs/lab/health_baseline.json"


def _cells(task: str, seed: int) -> list[CellResult]:
    return [
        CellResult(
            spec=CellSpec(box=box, task=task, seed=seed, epochs=10),
            status="ok",
            metrics={"val_acc": 0.9},
            ruler="val_acc",
            bar=0.1,
        )
        for box in (Box(), Box(update="adam"))
    ]


def _args(tmp_path: Path, pilot_path: Path) -> list[str]:
    return [
        "round",
        "--tasks",
        "digits",
        "--limit",
        "1",
        "--seeds",
        "1",
        "--store",
        str(tmp_path / "lab.sqlite3"),
        "--report",
        str(tmp_path / "report.md"),
        "--pilot",
        str(pilot_path),
        "--baseline",
        str(BASELINE),
    ]


def _price_all(tmp_path: Path) -> Path:
    task = "digits"
    levels = cli.levels_for_task(task)
    boxes = round_module.measure_boxes(Box(), levels, AXES)
    epochs = cli._star_epochs(LabConfig(task=task))
    path = tmp_path / "pilot.json"
    pilot.save(
        path,
        [
            Price(
                task=task,
                fidelity="L0",
                epochs=epochs,
                startup_s=1.0,
                cell_s=1.0,
                box=box.key(),
            )
            for box in boxes
        ],
    )
    return path


def test_a_round_measures_only_the_missing_cells(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "_illegal_boxes", lambda *args, **kwargs: frozenset())
    pilot_path = _price_all(tmp_path)
    calls: list[bool] = []

    def _sweep(config, store, tasks, *, axes, seeds, primitive=None, refresh=False):
        calls.append(refresh)
        for task in tasks:
            specs = [cell.spec for cell in _cells(task, seeds[0])]
            store.append_many([
                cell
                for cell, spec in zip(_cells(task, seeds[0]), specs, strict=True)
                if spec in store.pending(specs)
            ])
        from computronium.lab.health import health

        return health(store.results(), tasks=tasks, axes=axes)

    monkeypatch.setattr(cli, "_sweep_rows", _sweep)
    assert cli.main(["round", "--plan", *_args(tmp_path, pilot_path)[1:]]) == 0
    capsys.readouterr()

    assert cli.main(["round", "--run", *_args(tmp_path, pilot_path)[1:]]) == 0
    first = Store(tmp_path / "lab.sqlite3").keys()
    out = capsys.readouterr().out
    assert "measured 2 cell(s)" in out

    assert cli.main(["round", "--run", *_args(tmp_path, pilot_path)[1:]]) == 0

    assert calls == [False, False]
    assert Store(tmp_path / "lab.sqlite3").keys() == first


def test_a_budget_stops_the_lane_between_jobs(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")

    def sweep_task(task: str) -> None:
        cell = _cells(task, 0)[0]
        if cell.spec in store.pending([cell.spec]):
            store.append(cell)

    plan = RoundPlan(
        lane="measure",
        tasks=("digits", "xor"),
        axes=AXES,
        seeds=(0,),
        jobs=(
            Job(kind="measure", task="digits", done_when="digits walked"),
            Job(kind="measure", task="xor", done_when="xor walked"),
        ),
        store=str(store.path),
        budget_cells=1,
    )

    outcome = round_module.run(plan, store, sweep_task=sweep_task)

    assert outcome.jobs_done == ("digits",)
    assert outcome.jobs_remaining == ("xor",)
    assert outcome.stopped_reason is not None
    assert len(Store(tmp_path / "lab.sqlite3").results()) == 1


def test_a_fix_lane_runs_the_class_lock(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    plan = RoundPlan(
        lane="fix",
        tasks=("digits",),
        axes=AXES,
        seeds=(0,),
        jobs=(
            Job(
                kind="fix",
                task="digits",
                primitive="adam",
                test="lock-a",
                done_when="lock passes: lock-a",
            ),
        ),
        store=str(store.path),
        fix_class="III",
    )
    seen: list[str] = []

    def runner(test: str) -> tuple[bool, str]:
        seen.append(test)
        return True, "1 passed"

    outcome = round_module.run(
        plan, store, fix_runner=runner, retest_runner=lambda _job: (True, "green")
    )

    assert seen == ["lock-a"]
    assert outcome.jobs_done == ("adam",)
    assert outcome.fix_results == (("adam", True, "green"),)
