"""TODO168 Pass 0 locks: preflight, L1-L9 launch ownership, dedup, rung-0 smoke."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from computronium.measure.batch import (
    BatchSnapshot,
    Result,
    current_code_version,
    scan_batches,
)
from computronium.measure.loop import SecondSupervisorError, Supervisor, doctor_failures
from computronium.measure.systems import reference_system
from scripts.freeze_confirm import HeaderRefusedError, check_header
from scripts.todo168_analyze import load

PLAN = Path("results/plan/todo168")
STORE = Path("results/exp")
pytestmark = pytest.mark.timeout(300)


def _pass0_snapshots() -> list[BatchSnapshot]:
    """The store as it stood when the Pass 1 headers were frozen."""
    all_snaps = scan_batches(STORE)
    cutoff = min(s.created for s in all_snaps if s.id.startswith("todo168-"))
    return [s for s in all_snaps if s.created < cutoff]


def test_freeze_confirm_preflight_accepts_every_pass1_header() -> None:
    plan = json.loads((PLAN / "preregistration.json").read_text(encoding="utf-8"))
    snapshots = _pass0_snapshots()
    confirms = [s for s in plan["stages"] if s["kind"] == "confirm"]
    assert len(confirms) == 9
    for stage in confirms:
        header = check_header(stage, snapshots, code_version=str(plan["code_version"]))
        assert header["preflight"][0]["name"] == "two_fresh_disjoint_lists"
        assert header["preflight"][0]["passed"]
        frozen = json.loads(
            (PLAN / "confirm_headers" / f"{stage['id']}.json").read_text(
                encoding="utf-8"
            )
        )
        assert frozen["code_version"] == plan["code_version"]
        assert frozen["confirm"] == header["confirm"]


def test_freeze_confirm_refuses_unfresh_and_unpaired_headers() -> None:
    plan = json.loads((PLAN / "preregistration.json").read_text(encoding="utf-8"))
    stage = next(s for s in plan["stages"] if s["id"] == "f1_matched_pubmed")
    snapshots = _pass0_snapshots()
    header = check_header(stage, snapshots)
    used_seed = header["confirm"]["confirm_seeds"][0][0]
    systems = header["declared"]["systems"]
    stale = BatchSnapshot(
        id="stale",
        path=STORE / "stale.sqlite3",
        header={"kind": "explore"},
        version=current_code_version(),
        created="2026-01-01T00:00:00+00:00",
        results=(
            Result(
                key="stale",
                system=systems[0],
                system_hash=header["confirm"]["systems"][0]["system_hash"],
                task="pubmed",
                seed=used_seed,
                status="ok",
                metric="val_acc",
                metrics={"val_acc": 0.5},
            ),
        ),
    )
    with pytest.raises(HeaderRefusedError, match="already used earlier"):
        check_header(stage, [*snapshots, stale])
    unpaired = {**stage, "confirm_seeds": [[1, 2, 3], [1, 4, 5]]}
    with pytest.raises(HeaderRefusedError):
        check_header(unpaired, snapshots)


def test_dedup_collapses_repeated_seed(tmp_path: Path) -> None:
    from computronium.measure.batch import ExperimentBatch

    header = {
        "question": "dedup noisy/spiral",
        "proposed_by": "todo168",
        "kind": "explore",
        "seeds": [0],
        "declared": {"systems": []},
        "tasks": ["spiral"],
        "epochs": 10,
        "fidelity": "L1",
        "max_results": 8,
    }
    path = tmp_path / "spiral-explore.sqlite3"
    with ExperimentBatch.create(path, header) as batch:
        for _ in range(8):
            batch.append(
                Result(
                    key="spiral-noisy-0",
                    system={"credit": "noisy"},
                    system_hash="hash-noisy",
                    task="spiral",
                    seed=0,
                    status="ok",
                    metric="val_acc",
                    metrics={"val_acc": 0.631},
                    bar=0.5,
                    direction="maximize",
                )
            )
    rows = load(tmp_path)
    assert len(rows) == 1
    assert rows[0]["seed"] == 0


def test_campaign_supervisor_enforces_single_owner(tmp_path: Path) -> None:
    assert doctor_failures(tmp_path) == []
    owner = Supervisor(tmp_path).acquire()
    try:
        with pytest.raises(SecondSupervisorError):
            Supervisor(tmp_path).acquire()
    finally:
        owner.release()


def test_rung0_smoke_starts_up_new_compositions() -> None:
    from computronium.experiment.schema.coordinate import Schedule
    from computronium.measure.runner import run_experiment, starts_up

    cases = (
        ("pubmed", {"update": "schedule_free"}),
        ("pubmed", {"update": "schedule_free", "credit": "forward_tangent"}),
        ("digits", {"update": "adafactor"}),
    )
    for task, changes in cases:
        ref = reference_system(task, device="cuda")
        system = replace(ref, **changes)
        params = {**ref.params}
        if changes.get("update") in {"schedule_free", "adafactor"}:
            params["update.step_size"] = 0.001
        system = replace(system, params=params)
        result = run_experiment(
            system,
            Schedule(
                fidelity="L1",
                seed=0,
                n_seeds=1,
                epochs=2,
                batch_limit=0,
                budget_id="L1_measure",
                task_id=task,
                batch_size=32,
                param_budget=50_000,
                device="cuda",
            ),
        )
        passed, failures = starts_up(result, system)
        if changes.get("credit") == "forward_tangent":
            assert result.status == "ok"
            assert result.param_count > 0
            assert result.curve[0]["train_loss"] != result.curve[-1]["train_loss"]
            from computronium.measure.batch import scan_batches
            from computronium.measure.systems import refusal_for

            assert refusal_for(system, task, device="cuda") is None
            controls = [
                row
                for snap in scan_batches(STORE)
                for row in snap.results
                if row.task == task
                and row.system_hash == ref.cell_key()
                and row.status == "ok"
                and starts_up(row, ref)[0]
            ]
            assert controls
        else:
            assert passed, (task, changes, failures)
