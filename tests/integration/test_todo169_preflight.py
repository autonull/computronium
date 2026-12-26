"""TODO169 Pass 0 locks: generic launch path, frozen headers, dedup, rung-0 smoke."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from computronium.measure.batch import scan_batches
from scripts.analyze import load
from scripts.campaign import _expected_keys
from scripts.freeze_confirm import check_header

PLAN = Path("results/plan/todo169")
STORE = Path("results/exp")

pytestmark = pytest.mark.timeout(300)


def test_campaign_and_analyzer_are_generic() -> None:
    from scripts import analyze, campaign

    assert not hasattr(campaign, "_ladder_best_step")
    assert not hasattr(campaign, "_select_candidates")
    assert not hasattr(analyze, "TODO168")
    assert callable(campaign.run)
    assert callable(analyze.census)


def test_pass0_confirm_headers_are_frozen_and_fresh() -> None:
    plan = json.loads((PLAN / "preregistration.json").read_text(encoding="utf-8"))
    snapshots = list(scan_batches(STORE))
    confirms = [s for s in plan["stages"] if s["kind"] == "confirm"]
    assert len(confirms) >= 5
    for stage in confirms:
        header = check_header(stage, snapshots)
        frozen = json.loads(
            (PLAN / "confirm_headers" / f"{stage['id']}.json").read_text(
                encoding="utf-8"
            )
        )
        assert frozen["code_version"] == plan["code_version"]
        assert frozen["confirm"] == header["confirm"]
        assert header["preflight"][0]["passed"]
        keys = _expected_keys(stage)
        assert len(keys) == len(set(keys))


def test_unique_design_points_and_derived_seed_lists() -> None:
    rows = load(STORE)
    keys = [
        (
            r["task"],
            r["version"],
            r["epochs"],
            r["fidelity"],
            r["seed"],
            r["system_hash"],
        )
        for r in rows
    ]
    assert len(keys) == len(set(keys))
    plan = json.loads((PLAN / "preregistration.json").read_text(encoding="utf-8"))
    for stage in plan["stages"]:
        if stage["kind"] == "confirm":
            lists = stage["confirm_seeds"]
            flat = [s for one in lists for s in one]
            assert len(lists) >= 2 and len(flat) == len(set(flat))


def test_rung0_smoke_starts_up_reference() -> None:
    from computronium.experiment.schema.coordinate import Schedule
    from computronium.measure.runner import run_experiment, starts_up
    from computronium.measure.systems import reference_system

    system = reference_system("mnist", device="cuda")
    result = run_experiment(
        system,
        Schedule(
            fidelity="L1",
            seed=0,
            n_seeds=1,
            epochs=2,
            batch_limit=0,
            budget_id="L0_measure",
            task_id="mnist",
            batch_size=32,
            param_budget=50_000,
            device="cuda",
        ),
    )
    passed, failures = starts_up(result, system)
    assert passed, failures
