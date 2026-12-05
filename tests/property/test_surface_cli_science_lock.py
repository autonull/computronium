"""W64: the science CLI dry runs, locked on what they plan.

The analysis and science handlers were 4-6% covered. A dry run is the cheap
contract they all share (TODO46 D22, D6):

* **A dry run prints the command's plan and names itself.**
* **A dry run writes nothing** — no store, no output directory.
* **The stability-plasticity sweep is one declared grid**: the default
  three values on each of five hyperparameters, times one axis per
  structural axis, is 243 cells.
* **The declared hyperparameter names are the harvested names**, so the
  spec validates instead of raising `unknown name(s)` (W69).
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

pytest.importorskip("torchvision")

from computronium.experiment.evidence import RecordStore, StoreConfig
from computronium.experiment.surface import cli as surface_cli
from tests.unit.experiment.dashboard_store import demo_record

if TYPE_CHECKING:
    from pathlib import Path

_ANALYSIS_COMMANDS = (
    ("stability-analysis", ()),
    ("energy-landscape", ()),
    ("nonnormality", ()),
    ("axis-attribution", ()),
    ("counterfactual", ()),
    ("mediation", ()),
    ("pareto-advanced", ()),
    ("seed-variability", ()),
    ("hardware-variance", ("--run-ids", "run-a,run-b")),
    ("repro-advanced", ("--run-id", "run-a")),
)


def _plan(*argv: str, capsys: pytest.CaptureFixture[str]) -> dict:
    assert surface_cli.main([*argv, "--dry-run", "--format", "json"]) == 0
    return json.loads(capsys.readouterr().out)


@pytest.mark.parametrize(("command", "args"), _ANALYSIS_COMMANDS)
def test_an_analysis_dry_run_plans_its_command_and_writes_nothing(
    command: str,
    args: tuple[str, ...],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)

    plan = _plan(command, *args, capsys=capsys)

    assert plan["command"] == command
    assert not list(tmp_path.glob("*.duckdb"))
    assert not (tmp_path / "benchmark_results").exists()


def test_stability_plasticity_plans_the_declared_sweep(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)

    plan = _plan("stability-plasticity", capsys=capsys)

    assert plan["command"] == "stability-plasticity"
    assert plan["total_cells"] == 243
    assert plan["axes"] == {
        "substrate": ["digital"],
        "geometry": ["recurrent"],
        "dynamics": ["energy_minimization"],
        "plasticity": ["null"],
        "credit": ["thermodynamic_contrast"],
        "update": ["euclidean"],
    }
    assert not (tmp_path / "sta.duckdb").exists()


def test_frozen_theta_psi_plans_its_coordinate_population(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)

    plan = _plan("frozen-theta-psi", capsys=capsys)

    assert plan["command"] == "frozen-theta-psi"
    assert plan["total_coordinates"] > 0
    assert plan["substrates"][0] == "digital"
    assert plan["plasticity_types"][0] == "null"
    assert not (tmp_path / "frozen_psi.duckdb").exists()


def test_hypothesis_campaign_plans_the_templates_it_would_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    templates = tmp_path / "templates.json"

    plan = _plan("hypothesis-campaign", "--templates", str(templates), capsys=capsys)

    assert plan["command"] == "hypothesis-campaign"
    assert plan["templates"] == str(templates)
    assert plan["bindings"] == []
    assert not templates.exists()


def test_stability_analysis_measures_the_recorded_cell(tmp_path: Path) -> None:
    path = tmp_path / "store.duckdb"
    with RecordStore(StoreConfig(path=path)) as store:
        run_id = store.create_run()
        record = store.append(demo_record(run_id, val_acc=0.5, seed=0))
    output = tmp_path / "stability.json"

    assert (
        surface_cli.main([
            "stability-analysis",
            "--store",
            str(path),
            "--run-id",
            run_id,
            "--device",
            "cpu",
            "--format",
            "json",
            "--output",
            str(output),
            "--lyapunov",
            "--lyapunov-vectors",
            "2",
            "--lyapunov-steps",
            "4",
            "--basin",
            "--basin-samples",
            "1",
            "--basin-radii",
            "0.01",
            "--basin-steps",
            "2",
            "--settling",
            "--settling-steps",
            "5",
        ])
        == 0
    )

    result = json.loads(output.read_text(encoding="utf-8"))

    assert result["record_id"] == record.record_id
    assert len(result["lyapunov_spectrum"]) == 2
    assert result["basin_skipped"] == "not applicable for instantaneous dynamics"
    assert result["settling_converged"] is True


def test_stability_analysis_refuses_an_unknown_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "store.duckdb"
    with RecordStore(StoreConfig(path=path)) as store:
        run_id = store.create_run()
        store.append(demo_record(run_id, val_acc=0.5, seed=0))

    assert (
        surface_cli.main([
            "stability-analysis",
            "--store",
            str(path),
            "--record-id",
            "absent",
            "--device",
            "cpu",
        ])
        == 1
    )

    assert "absent" in capsys.readouterr().err
