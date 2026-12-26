"""TODO170 Pass 0 locks: generic toolchain, preflight audit and requires gating."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from scripts import campaign, contrasts, plan, preflight
from scripts.campaign import _expected_keys, _gate_passes, _pilot_effect

T169 = Path("results/plan/todo169")
T170 = Path("results/plan/todo170")
STORE = Path("results/exp")

pytestmark = pytest.mark.timeout(300)


def test_todo169_spec_roundtrips(tmp_path: Path) -> None:
    shutil.copy(T169 / "preregistration.json", tmp_path / "preregistration.json")
    built = plan.build("todo169", tmp_path, STORE, phase="pass1")
    original = json.loads((T169 / "preregistration.json").read_text(encoding="utf-8"))
    strip = lambda d: [  # ruff: ignore[lambda-assignment]
        {k: v for k, v in s.items() if k != "systems_file"} for s in d["stages"]
    ]
    assert strip(built) == strip(original)
    assert built["confirm_stages"] == original["confirm_stages"]
    old = dict(original["preregistered_contrasts"])
    new = dict(built["preregistered_contrasts"])
    old["C6"], new["C6"] = {}, {}  # n_max depends on the live store
    assert new == old
    assert built["defect_queue"] == original["defect_queue"]


def test_contrasts_report_renders_tier_tables(tmp_path: Path) -> None:
    out = tmp_path / "report_tables.md"
    contrasts.report(T169, out=out)
    text = out.read_text(encoding="utf-8")
    for tier in ("Tier A", "Tier B", "Tier C", "Tier D"):
        assert tier in text
    assert "c1_family_split_mnist" in text
    assert "| task | stage | arm | ruler |" in text


def test_preflight_derives_graph_splits_and_refuses_degenerate_bar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert preflight.heldout_stats("proteins")["n_val"] == 223
    assert preflight.heldout_stats("proteins")["majority"] == pytest.approx(133 / 223)
    assert preflight.heldout_stats("graph_classification")["n_val"] == 38

    plan_file = tmp_path / "preregistration.json"
    from computronium.measure.systems import arm, reference_system

    ref = reference_system("proteins", device="cuda")
    treat = arm(ref, "update", "schedule_free")
    plan_file.write_text(
        json.dumps({
            "code_version": "frozen",
            "stages": [
                {
                    "id": "c",
                    "task": "proteins",
                    "kind": "confirm",
                    "margin": 0.001,
                    "systems": [dict(treat.to_dict()), dict(ref.to_dict())],
                }
            ],
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        preflight,
        "ruler_for",
        lambda task: (
            ("val_acc", "maximize", 0.5964)
            if task == "proteins"
            else ("val_acc", "maximize", 0.675)
        ),
    )
    result = preflight.audit(tmp_path, STORE)
    assert not result["passed"]
    assert any("proteins: pass_bar" in r for r in result["refusals"])
    assert any("c: margin" in r for r in result["refusals"])


def test_campaign_requires_gate_skips_failing_pilot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from computronium.measure.systems import arm, reference_system

    ref = reference_system("proteins", device="cuda")
    treat = arm(ref, "update", "schedule_free")
    rows = [
        {
            "task": "proteins",
            "epochs": 10,
            "seed": seed,
            "system_hash": treat.cell_key(),
            "status": "ok",
            "metrics": {"val_acc": 0.60 + 0.01 * seed},
        }
        for seed in (0, 1)
    ] + [
        {
            "task": "proteins",
            "epochs": 10,
            "seed": seed,
            "system_hash": ref.cell_key(),
            "status": "ok",
            "metrics": {"val_acc": 0.61 + 0.01 * seed},
        }
        for seed in (0, 1)
    ]
    pilot = {
        "id": "pilot",
        "task": "proteins",
        "epochs": 10,
        "systems": [dict(treat.to_dict()), dict(ref.to_dict())],
    }
    monkeypatch.setattr(campaign, "load", lambda *a, **kw: rows)
    monkeypatch.setattr(campaign, "_measured_pilot", lambda *a, **kw: 12.0)
    passed, detail = _gate_passes(
        {
            "id": "confirm",
            "task": "proteins",
            "requires": {"pilot": "pilot", "min_effect": -0.02},
        },
        {"stages": [pilot]},
        STORE,
        version="frozen",
    )
    assert passed, detail
    assert _pilot_effect(pilot, {"metric": "val_acc"}, rows) == pytest.approx(-0.01)
    passed, detail = _gate_passes(
        {
            "id": "confirm",
            "task": "proteins",
            "requires": {"pilot": "pilot", "min_effect": 0.01},
        },
        {"stages": [pilot]},
        STORE,
        version="frozen",
    )
    assert not passed
    assert "pilot effect" in detail
    passed, detail = _gate_passes(
        {
            "id": "confirm",
            "task": "proteins",
            "requires": {"pilot_walltime": "p", "max_pilot_s": 10.0},
        },
        {"stages": []},
        STORE,
        version="frozen",
    )
    assert not passed
    assert "pilot cost" in detail


def test_todo170_spec_declares_gated_confirms(tmp_path: Path) -> None:
    built = plan.build("todo170", tmp_path, STORE)
    stages = {s["id"]: s for s in built["stages"]}
    confirms = [s for s in built["stages"] if s["kind"] == "confirm"]
    assert len(confirms) == 8
    for stage in confirms:
        assert "requires" in stage
        req = stage["requires"]
        assert "pilot" in req or "pilot_walltime" in req
        pilot_id = req.get("pilot") or req.get("pilot_walltime")
        assert pilot_id in stages
        assert len(_expected_keys(stage)) == len(set(_expected_keys(stage)))
        assert stage["confirm_seeds"]
        flat = [s for one in stage["confirm_seeds"] for s in one]
        assert len(flat) == len(set(flat))
    assert built["budget"]["pass2"] == 300
    assert all(s["margin"] >= 0.01 for s in confirms)
