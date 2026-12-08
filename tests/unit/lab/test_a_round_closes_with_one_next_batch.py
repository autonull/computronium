"""Lock R3: a round closes with one page and exactly one next batch.

The page carries the cells measured, the verdicts that moved with the row
each cites, and the next batch — one, named with its done-when. A close
with two next batches, or none, is not a close: plant either and the
count below fails.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from computronium.lab import cli, pilot
from computronium.lab import round as round_module
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.config import LabConfig
from computronium.lab.health import Health
from computronium.lab.pilot import Price
from computronium.lab.round import Job, RoundPlan, RunOutcome
from computronium.lab.space import AXES, Box

if TYPE_CHECKING:
    import pytest

ROOT = Path(__file__).resolve().parents[3]
BASELINE = ROOT / "configs/lab/health_baseline.json"


def _row(kind: str, value: float, box: str) -> Health:
    return Health(
        axis="update",
        primitive="adam",
        task="digits",
        status="ok",
        kind=kind,  # type: ignore[arg-type]
        value=value,
        bar=0.1,
        box=box,
    )


def _plan() -> RoundPlan:
    return RoundPlan(
        lane="measure",
        tasks=("digits", "copy_task"),
        axes=AXES,
        seeds=(0,),
        jobs=(
            Job(kind="measure", task="digits", done_when="digits walked"),
            Job(kind="measure", task="copy_task", done_when="copy_task walked"),
        ),
        store="lab.sqlite3",
        snapshot={"digits|update|adam": "below_bar"},
        open_defects=("defect-1",),
    )


def test_a_round_closes_with_one_next_batch() -> None:
    outcome = RunOutcome(
        measured_keys=("cell-1",),
        jobs_done=("digits",),
        jobs_remaining=("copy_task",),
    )

    page = round_module.close_page(
        _plan(), outcome, [_row("healthy", 0.99, "abc123")], (), open_now=()
    )

    assert page.count("## Next batch") == 1
    assert page.count("- command:") == 1
    # The unfinished job is the next batch, resumed — not a second plan.
    assert "copy_task" in page.split("## Next batch")[1]
    assert "comp round --run" in page.split("## Next batch")[1]
    # The moved verdict cites the row that carries the number.
    assert "abc123" in page
    assert "below_bar" in page
    assert "healthy" in page
    assert "defect-1" in page


def test_the_next_batch_is_one_job_in_priority_order() -> None:
    plan = _plan()
    outcome = RunOutcome(jobs_done=("digits", "copy_task"))

    nxt = round_module.next_batch(plan, outcome, [_row("crash", 0.0, "z9")], ())

    assert nxt.kind == "fix"
    assert nxt.fix_class == "I"
    assert nxt.primitive == "adam"
    assert nxt.done_when


def test_the_command_closes_the_declared_round(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "_illegal_boxes", lambda *args, **kwargs: frozenset())
    task = "digits"
    levels = cli.levels_for_task(task)
    boxes = round_module.measure_boxes(Box(), levels, AXES)
    epochs = cli._star_epochs(LabConfig(task=task))
    pilot_path = tmp_path / "pilot.json"
    pilot.save(
        pilot_path,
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

    def _sweep(config, store, tasks, *, axes, seeds, primitive=None, refresh=False):
        cells = [
            CellResult(
                spec=CellSpec(box=box, task=tasks[0], seed=seeds[0], epochs=10),
                status="ok",
                metrics={"val_acc": 0.9},
                ruler="val_acc",
                bar=0.1,
            )
            for box in (Box(), Box(update="adam"))
        ]
        store.append_many([c for c in cells if c.spec in store.pending([c.spec])])
        from computronium.lab.health import health

        return health(store.results(), tasks=tasks, axes=axes)

    monkeypatch.setattr(cli, "_sweep_rows", _sweep)
    base = [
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
    assert cli.main(["round", "--plan", *base]) == 0
    assert cli.main(["round", "--run", *base]) == 0
    capsys.readouterr()

    assert cli.main(["round", "--close", *base]) == 0

    text = (tmp_path / "round.md").read_text(encoding="utf-8")
    assert text.count("## Next batch") == 1
    assert "## Page" in text
    assert Box(update="adam").key() in text
    assert "## Next batch" in capsys.readouterr().out
