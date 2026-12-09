"""Lock R1: a round declares its batch before it spends, or it refuses.

Measured 2026-12-08 (TODO127 round 1): a batch planned after the spend
cannot name what it intended when it stops. The plan writes ``round.md``
first, spends nothing itself, and refuses without a baseline floor,
without a priced pilot for every declared box, and without a job whose
done-when it can name — each planted here and watched to fail.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from computronium.lab import cli, pilot
from computronium.lab import round as round_module
from computronium.lab.config import LabConfig
from computronium.lab.health import Health
from computronium.lab.pilot import Price
from computronium.lab.queue import Work
from computronium.lab.round import RoundRefusalError
from computronium.lab.space import AXES, Box
from computronium.lab.store import Store

ROOT = Path(__file__).resolve().parents[3]
BASELINE = ROOT / "configs/lab/health_baseline.json"


def _priced_pilot(path: Path, task: str) -> Path:
    """Fabricate a pilot price for every box the declared batch plans."""
    levels = cli.levels_for_task(task)
    boxes = round_module.measure_boxes(Box(), levels, AXES)
    epochs = cli._star_epochs(LabConfig(task=task))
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


def _args(tmp_path: Path, pilot_path: Path, baseline: Path) -> list[str]:
    return [
        "round",
        "--plan",
        "--lane",
        "measure",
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
        str(baseline),
    ]


def test_a_round_declares_its_batch_before_it_spends(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "_illegal_boxes", lambda *args, **kwargs: frozenset())
    pilot_path = _priced_pilot(tmp_path / "pilot.json", "digits")

    code = cli.main(_args(tmp_path, pilot_path, BASELINE))

    assert code == 0
    declared = tmp_path / "round.md"
    assert declared.exists()
    plan = round_module.read_plan(declared)
    assert [job.task for job in plan.jobs] == ["digits"]
    assert all(job.done_when for job in plan.jobs)
    assert "declared" in capsys.readouterr().out
    # The declaration spends nothing: no cell is measured by planning one.
    assert Store(tmp_path / "lab.sqlite3").results() == []


def test_a_round_without_a_baseline_refuses_to_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pilot_path = _priced_pilot(tmp_path / "pilot.json", "digits")

    code = cli.main(_args(tmp_path, pilot_path, tmp_path / "no-baseline.json"))

    assert code == 2
    assert "no baseline" in capsys.readouterr().out
    assert not (tmp_path / "round.md").exists()


def test_a_round_without_a_priced_pilot_refuses_to_plan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "_illegal_boxes", lambda *args, **kwargs: frozenset())
    pilot_path = tmp_path / "pilot.json"
    pilot.save(pilot_path, [])

    code = cli.main(_args(tmp_path, pilot_path, BASELINE))

    assert code == 2
    assert "no priced pilot" in capsys.readouterr().out
    assert not (tmp_path / "round.md").exists()


def test_a_stored_row_prices_a_box_whose_pilot_fails(tmp_path: Path) -> None:
    """A training-failing box holds no pilot price, but its row paid a walltime."""
    from computronium.lab.cell import CellResult, CellSpec

    store = Store(tmp_path / "lab.sqlite3")
    box = Box(plasticity="fast_weights")
    store.append(
        CellResult(
            spec=CellSpec(box=box, task="digits", seed=0, epochs=10),
            status="error",
            walltime_s=12.5,
            error="GradientCredit: no gradient reached target indices",
        )
    )

    prices = cli._store_prices(store, {"digits": [box]}, {"digits": 10}, "L0")

    price = prices["digits", "L0", 10, box.key()]
    assert price.walltime_for(10) == 12.5


def test_the_compose_probe_names_only_the_refused_box() -> None:
    """The probe is the cell's own compose path: only the refusal type counts."""
    refused = Box(dynamics="diffusion")

    found = cli._illegal_boxes("digits", [refused, Box()], LabConfig(task="digits"))

    assert found == frozenset({("digits", refused.key())})


def _row() -> Health:
    return Health(
        axis="update",
        primitive="adam",
        task="digits",
        status="ok",
        kind="below_bar",
        value=0.131,
        bar=0.1,
        box="box-1",
    )


def _work(test: str) -> Work:
    return Work(
        axis="update",
        primitive="adam",
        tasks=("digits",),
        kinds=("below_bar",),
        leverage=1,
        mechanism="does not train",
        probe="uv run comp health --axis update --primitive adam",
        test=test,
    )


def test_a_fix_job_without_a_lock_cannot_be_declared() -> None:
    with pytest.raises(RoundRefusalError, match="done-when"):
        round_module.plan(
            lane="fix",
            tasks=("digits",),
            axes=AXES,
            seeds=(0,),
            budget_minutes=None,
            budget_cells=None,
            fix_class="III",
            store=Path("lab.sqlite3"),
            boxes_by_task={},
            epochs_by_task={},
            fidelity="L0",
            prices={},
            workers=1,
            baseline_rows=[_row()],
            baseline_path=BASELINE,
            snapshot={},
            already_open=(),
            work=[_work("")],
        )


def test_an_illegal_box_needs_no_pilot_price() -> None:
    """A refused box can never complete a pilot, so it is priced by its refusal."""
    refused = Box(dynamics="diffusion")
    declared = round_module.plan(
        lane="measure",
        tasks=("digits",),
        axes=AXES,
        seeds=(0,),
        budget_minutes=None,
        budget_cells=None,
        fix_class=None,
        store=Path("lab.sqlite3"),
        boxes_by_task={"digits": [refused]},
        epochs_by_task={"digits": 10},
        fidelity="L0",
        prices={},
        illegal=frozenset({("digits", refused.key())}),
        workers=1,
        baseline_rows=[_row()],
        baseline_path=BASELINE,
        snapshot={},
        already_open=(),
    )

    assert declared.cells == 1
    assert declared.minutes == 0.0
    legal = Box(update="adam")
    with pytest.raises(RoundRefusalError, match="no priced pilot"):
        round_module.plan(
            lane="measure",
            tasks=("digits",),
            axes=AXES,
            seeds=(0,),
            budget_minutes=None,
            budget_cells=None,
            fix_class=None,
            store=Path("lab.sqlite3"),
            boxes_by_task={"digits": [legal]},
            epochs_by_task={"digits": 10},
            fidelity="L0",
            prices={},
            illegal=frozenset({("digits", refused.key())}),
            workers=1,
            baseline_rows=[_row()],
            baseline_path=BASELINE,
            snapshot={},
            already_open=(),
        )


def test_a_fix_batch_names_its_one_class() -> None:
    with pytest.raises(RoundRefusalError, match="one class"):
        round_module.plan(
            lane="fix",
            tasks=("digits",),
            axes=AXES,
            seeds=(0,),
            budget_minutes=None,
            budget_cells=None,
            fix_class=None,
            store=Path("lab.sqlite3"),
            boxes_by_task={},
            epochs_by_task={},
            fidelity="L0",
            prices={},
            workers=1,
            baseline_rows=[_row()],
            baseline_path=BASELINE,
            snapshot={},
            already_open=(),
            work=[_work("tests/unit/lab/test_health.py::test_adam")],
        )


def test_the_defect_query_names_the_first_fix_job(tmp_path: Path) -> None:
    """A named defect outranks a health row: the ledger is the query."""
    from computronium.lab.defects import Defect, record
    from computronium.lab.health import Health
    from computronium.lab.round import ledger_work, plan
    from computronium.lab.store import Store

    store = Store(tmp_path / "lab.sqlite3")
    defect = Defect(
        task="xor",
        box={"update": "adam"},
        cause="error",
        mechanism="the cell's watchdog",
        probe="uv run comp pilot --task xor",
        test="tests/unit/lab/test_pilot.py",
    )
    record(store, defect)
    work = (*ledger_work([defect]),)
    baseline = tmp_path / "baseline.json"
    declared = plan(
        lane="fix",
        tasks=["xor"],
        axes=(),
        seeds=(0,),
        budget_minutes=None,
        budget_cells=None,
        fix_class="I",
        store=tmp_path / "lab.sqlite3",
        boxes_by_task={},
        epochs_by_task={},
        fidelity="L0",
        prices={},
        illegal=frozenset(),
        workers=1,
        baseline_rows=(
            Health(
                task="xor",
                axis="update",
                primitive="adam",
                status="ok",
                kind="clean",
                value=0.9,
                bar=0.5,
            ),
        ),
        baseline_path=baseline,
        snapshot={},
        already_open=(defect.key,),
        work=work,
        top=3,
    )
    job = declared.jobs[0]
    assert job.box_keys == (defect.key,)
    assert job.test == defect.test
    assert job.label == defect.mechanism
