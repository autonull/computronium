"""W81: the reproducibility and power-analysis commands, locked on what they
promise.

A replay compares one **measurement** (cell, task, seed) and reports a
mismatch; a host measurement is not part of that comparison (TODO107 D8). The
command's refusals are the gate's shape: an unknown run, a run without a
spec, and a failed Docker build each exit non-zero by name rather than
raising. Power analysis answers what its `--solve-for` says, at the smallest
n that clears the target.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from computronium.core.statistics import power_for_two_sample
from computronium.experiment.evidence import RecordStore, StoreConfig
from computronium.experiment.schema import RunSpec
from computronium.experiment.surface import cli as surface_cli
from computronium.experiment.surface._cli import _repro
from computronium.experiment.surface._cli._repro import (
    _comparable_metrics,
    _replay_spec,
)
from tests.unit.experiment.dashboard_store import demo_record

_DOCKER_SKIP = pytest.mark.skip(
    reason="Docker is out of scope for the test suite (user decision, 2026-11-28)"
)


def _main(*argv: str) -> int:
    return surface_cli.main(list(argv))


@pytest.fixture
def store_path(tmp_path: Path) -> tuple[Path, str]:
    path = tmp_path / "experiment.duckdb"
    with RecordStore(StoreConfig(path=path)) as store:
        run_id = store.create_run()
    return path, run_id


@pytest.fixture
def spec_store(tmp_path: Path) -> tuple[Path, str]:
    path = tmp_path / "experiment.duckdb"
    spec = RunSpec(task="digits", objectives=("accuracy",), cell_workers=2)
    with RecordStore(StoreConfig(path=path)) as store:
        run_id = store.create_run(spec=spec)
    return path, run_id


@pytest.fixture
def replay_store(tmp_path: Path) -> tuple[Path, str]:
    path = tmp_path / "experiment.duckdb"
    spec = RunSpec(
        task="digits",
        objectives=("accuracy",),
        n_seeds=1,
        epochs=1,
        batch_limit=2,
        cell_workers=1,
    )
    with RecordStore(StoreConfig(path=path)) as store:
        run_id = store.create_run(spec=spec)
        store.append(demo_record(run_id, val_acc=0.9, seed=7))
        store.finish_run(run_id, "completed")
    return path, run_id


def _fake_docker(source: Path, *, run_returncode: int = 0) -> Any:
    """Docker calls that build, run, and leave the store the mount would hold."""

    def fake(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if argv[1] == "build":
            return subprocess.CompletedProcess(argv, 0, "", "")
        if run_returncode != 0:
            return subprocess.CompletedProcess(
                argv, run_returncode, "", "container failed"
            )
        mount = next(arg for arg in argv if arg.endswith(":/workspace"))
        local = Path(mount.split(":", 1)[0])
        shutil.copyfile(source, local / "repro.duckdb")
        return subprocess.CompletedProcess(argv, 0, "", "")

    return fake


def _fake_replay(source: Path, *, val_acc: float = 0.9) -> Any:
    """A subprocess that copies the run, optionally at a shifted measurement."""

    def fake(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if "--dry-run" in argv:
            return subprocess.CompletedProcess(argv, 0, "", "")
        target = Path(argv[argv.index("--store") + 1])
        shutil.copyfile(source, target)
        with RecordStore(StoreConfig(path=target)) as store:
            run_id = store.latest_run_id()
            assert run_id is not None
            store.append(demo_record(run_id, val_acc=val_acc, seed=7))
        return subprocess.CompletedProcess(argv, 0, "", "")

    return fake


def test_a_host_measurement_is_not_a_replay_comparison() -> None:
    payload = {
        "val_acc": 0.9,
        "walltime_s": 12.0,
        "cpu_rss_mb": 300.0,
        "quarantine": True,
        "note": "not a metric",
    }

    assert _comparable_metrics(payload) == ["val_acc"]


def test_a_replay_forces_determinism_and_keeps_the_cell_ceiling() -> None:
    spec = RunSpec(task="digits", objectives=("accuracy",), cell_workers=2)

    replay = _replay_spec(spec, seeds=None, device="auto")

    assert replay.deterministic is True
    assert replay.n_seeds is None
    assert replay.device == "auto"
    assert replay.cell_workers == 2
    assert spec.deterministic is False

    overridden = _replay_spec(spec, seeds=3, device="cpu")

    assert overridden.n_seeds == 3
    assert overridden.device == "cpu"


def test_solving_for_power_needs_a_sample_size(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert _main("power-analysis", "--effect-size", "0.5") == 1

    assert "n-per-group" in capsys.readouterr().err


def test_solving_for_power_names_the_statistic(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert (
        _main(
            "power-analysis",
            "--effect-size",
            "0.5",
            "--n-per-group",
            "64",
            "--format",
            "json",
        )
        == 0
    )

    result = json.loads(capsys.readouterr().out)

    assert result["solved_for"] == "power"
    assert result["n_per_group"] == 64
    assert result["power"] == pytest.approx(
        power_for_two_sample(0.5, 64, result["alpha"])
    )


def test_solving_for_n_returns_the_smallest_n_that_clears_the_target(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert (
        _main(
            "power-analysis",
            "--effect-size",
            "0.5",
            "--solve-for",
            "n",
            "--target-power",
            "0.8",
            "--format",
            "json",
        )
        == 0
    )

    result = json.loads(capsys.readouterr().out)
    n = result["required_n_per_group"]

    assert power_for_two_sample(0.5, n, result["alpha"]) >= 0.8
    assert power_for_two_sample(0.5, n - 1, result["alpha"]) < 0.8
    assert result["achieved_power"] >= 0.8


def test_a_power_plan_writes_the_file_it_is_given(tmp_path: Path) -> None:
    output = tmp_path / "power.txt"

    assert (
        _main(
            "power-analysis",
            "--effect-size",
            "0.5",
            "--n-per-group",
            "64",
            "--format",
            "text",
            "--output",
            str(output),
        )
        == 0
    )

    text = output.read_text(encoding="utf-8")

    assert "Power Analysis" in text
    assert "Power:" in text


def test_a_replay_refuses_an_unknown_run_by_name(
    store_path: tuple[Path, str], capsys: pytest.CaptureFixture[str]
) -> None:
    path, _ = store_path

    assert _main("repro", "--store", str(path), "--run-id", "absent") == 1

    assert "absent" in capsys.readouterr().err


def test_a_replay_refuses_a_run_without_a_spec(
    store_path: tuple[Path, str], capsys: pytest.CaptureFixture[str]
) -> None:
    path, run_id = store_path

    assert _main("repro", "--store", str(path), "--run-id", run_id) == 1

    error = capsys.readouterr().err

    assert run_id in error
    assert "no spec" in error


def test_a_replay_refuses_a_store_that_was_never_created(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        _main(
            "repro",
            "--store",
            str(tmp_path / "absent.duckdb"),
            "--run-id",
            "anything",
        )
        == 1
    )

    assert "nothing to read" in capsys.readouterr().err


@_DOCKER_SKIP
def test_a_failed_docker_build_is_a_refusal(
    spec_store: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    path, run_id = spec_store

    def fake_export(*args: Any, **kwargs: Any) -> Path:
        return path

    def fake_dockerfile(*args: Any, **kwargs: Any) -> None:
        return None

    def fake_run(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="no docker daemon"
        )

    monkeypatch.setattr(_repro, "export_to_json", fake_export)
    monkeypatch.setattr(_repro, "_generate_dockerfile", fake_dockerfile)
    monkeypatch.setattr(subprocess, "run", fake_run)

    assert (
        _main(
            "repro",
            "--store",
            str(path),
            "--run-id",
            run_id,
            "--docker",
        )
        == 1
    )


@_DOCKER_SKIP
def test_a_docker_replay_compares_the_container_store(
    replay_store: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path, run_id = replay_store
    monkeypatch.setattr(_repro, "_generate_dockerfile", lambda *a, **k: None)
    monkeypatch.setattr(subprocess, "run", _fake_docker(path))

    assert _main("repro", "--store", str(path), "--run-id", run_id, "--docker") == 0

    assert json.loads(capsys.readouterr().out)["docker"] is True


@_DOCKER_SKIP
def test_a_failed_container_run_is_a_refusal(
    replay_store: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path, run_id = replay_store
    monkeypatch.setattr(_repro, "_generate_dockerfile", lambda *a, **k: None)
    monkeypatch.setattr(subprocess, "run", _fake_docker(path, run_returncode=1))

    assert _main("repro", "--store", str(path), "--run-id", run_id, "--docker") == 1

    assert "container failed" in capsys.readouterr().err


@pytest.mark.timeout(300)
def test_a_replay_that_matches_passes(
    replay_store: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path, run_id = replay_store
    monkeypatch.setattr(subprocess, "run", _fake_replay(path))

    assert _main("repro", "--store", str(path), "--run-id", run_id) == 0

    assert json.loads(capsys.readouterr().out)["passed"] is True


def test_a_failed_dry_run_is_a_refusal(
    replay_store: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path, run_id = replay_store

    def fake(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, 1, "", "spec refused")

    monkeypatch.setattr(subprocess, "run", fake)

    assert _main("repro", "--store", str(path), "--run-id", run_id) == 1

    assert "spec refused" in capsys.readouterr().err


def test_a_failed_replay_run_is_a_refusal(
    replay_store: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path, run_id = replay_store
    calls = {"n": 0}

    def fake(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls["n"] += 1
        if calls["n"] == 1:
            return subprocess.CompletedProcess(argv, 0, "", "")
        return subprocess.CompletedProcess(argv, 1, "", "training failed")

    monkeypatch.setattr(subprocess, "run", fake)

    assert _main("repro", "--store", str(path), "--run-id", run_id) == 1

    assert "training failed" in capsys.readouterr().err


def test_a_text_replay_names_the_mismatched_metric(
    replay_store: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path, run_id = replay_store
    monkeypatch.setattr(subprocess, "run", _fake_replay(path, val_acc=1.3))

    assert (
        _main(
            "repro",
            "--store",
            str(path),
            "--run-id",
            run_id,
            "--format",
            "text",
        )
        == 1
    )

    report = capsys.readouterr().out

    assert "REPRO FAILED: 1 mismatches" in report
    assert "val_acc" in report


def test_a_replay_result_names_every_compared_cell(
    replay_store: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path, run_id = replay_store
    output = tmp_path / "repro.json"
    monkeypatch.setattr(subprocess, "run", _fake_replay(path))

    assert (
        _main(
            "repro",
            "--store",
            str(path),
            "--run-id",
            run_id,
            "--format",
            "json",
            "--output",
            str(output),
        )
        == 0
    )

    result = json.loads(output.read_text(encoding="utf-8"))

    assert result["passed"] is True
    assert result["cells_compared"] == 1
    assert result["mismatches"] == []


def test_a_metric_outside_tolerance_fails_the_replay(
    replay_store: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path, run_id = replay_store
    output = tmp_path / "repro.json"
    monkeypatch.setattr(subprocess, "run", _fake_replay(path, val_acc=1.3))

    assert (
        _main(
            "repro",
            "--store",
            str(path),
            "--run-id",
            run_id,
            "--format",
            "json",
            "--output",
            str(output),
        )
        == 1
    )

    result = json.loads(output.read_text(encoding="utf-8"))

    assert result["passed"] is False
    assert result["mismatches"][0]["metric"] == "val_acc"
    assert result["mismatches"][0]["diff"] == pytest.approx(0.4)


def test_tolerance_is_the_comparisons_ruler(
    replay_store: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    path, run_id = replay_store
    monkeypatch.setattr(subprocess, "run", _fake_replay(path, val_acc=1.3))

    assert (
        _main(
            "repro",
            "--store",
            str(path),
            "--run-id",
            run_id,
            "--tolerance",
            "0.5",
        )
        == 0
    )


def test_naming_a_metric_narrows_the_comparison(
    replay_store: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    path, run_id = replay_store
    monkeypatch.setattr(subprocess, "run", _fake_replay(path, val_acc=1.3))

    assert (
        _main(
            "repro",
            "--store",
            str(path),
            "--run-id",
            run_id,
            "--metrics",
            "param_count",
        )
        == 0
    )
