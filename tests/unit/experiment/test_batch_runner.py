"""Batch runner contract (TODO115 P1/P2)."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from computronium.experiment.execution.batch import BatchSpec, run_batch


def _write_spec(tmp_path: Path, **overrides: Any) -> Path:
    data: dict[str, Any] = {
        "name": "cell",
        "command": [sys.executable, "-c", "print('hello')"],
        "pilot_walltime_s": 1.0,
        "poll_interval_sec": 0.01,
        "log_dir": "logs",
    }
    data.update(overrides)
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_spec_load_missing_pilot_price_refuses(tmp_path: Path) -> None:
    path = tmp_path / "spec.json"
    path.write_text(json.dumps({"name": "cell", "command": ["true"]}), encoding="utf-8")

    with pytest.raises(ValueError, match="pilot_walltime_s"):
        BatchSpec.load(path)


def test_watchdog_is_multiplier_times_pilot(tmp_path: Path) -> None:
    spec = BatchSpec.load(
        _write_spec(tmp_path, pilot_walltime_s=120.0, watchdog_multiplier=2.5)
    )

    assert spec.watchdog_s == pytest.approx(300.0)
    assert spec.heartbeat_s == pytest.approx(360.0)


def test_gate_refuses_launch(tmp_path: Path) -> None:
    marker = tmp_path / "launched"
    spec = _write_spec(
        tmp_path,
        command=[sys.executable, "-c", f"open({str(marker)!r}, 'w').write('ran')"],
        gate_command=[sys.executable, "-c", "import sys; sys.exit(1)"],
        gates=["ignored"],
    )

    result = run_batch(spec, root=tmp_path)

    assert result.status == "gate-failed"
    assert result.gate_ok is False
    assert result.exit_code is None
    assert not marker.exists()
    assert result.gate_log is not None and Path(result.gate_log).exists()


def test_completed_launch_returns_done_and_names_log_and_gate(tmp_path: Path) -> None:
    result = run_batch(_write_spec(tmp_path), root=tmp_path)

    assert result.status == "done"
    assert result.exit_code == 0
    assert result.gate_ok is True
    assert result.log is not None
    assert Path(result.log).read_text(encoding="utf-8") == "hello\n"
    payload = json.loads((tmp_path / "logs" / "cell_result.json").read_text())
    assert payload["status"] == "done"
    assert payload["log"] == result.log
    assert payload["exit_code"] == 0
    assert payload["gate_ok"] is True
    assert payload["watchdog_s"] == pytest.approx(2.0)


def test_watchdog_kills_process_group_without_orphan(tmp_path: Path) -> None:
    pid_file = tmp_path / "child.pid"
    script = (
        "import subprocess, sys, time;"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)']);"
        f"open({str(pid_file)!r}, 'w').write(str(child.pid));"
        "time.sleep(30)"
    )
    spec = _write_spec(
        tmp_path,
        command=[sys.executable, "-c", script],
        pilot_walltime_s=0.3,
        watchdog_multiplier=1.0,
        poll_interval_sec=0.01,
    )

    result = run_batch(spec, root=tmp_path)

    assert result.status == "killed"
    assert result.reason is not None and "watchdog" in result.reason
    child_pid = int(pid_file.read_text(encoding="utf-8"))
    assert _vanished(child_pid)


def test_stale_heartbeat_kills_launch(tmp_path: Path) -> None:
    progress = tmp_path / "progress.jsonl"
    progress.write_text("old\n", encoding="utf-8")
    old = time.time() - 60.0
    os.utime(progress, (old, old))
    spec = _write_spec(
        tmp_path,
        command=[sys.executable, "-c", "import time; time.sleep(30)"],
        pilot_walltime_s=0.5,
        watchdog_multiplier=10.0,
        heartbeat_multiplier=1.0,
        poll_interval_sec=0.01,
        progress_file="progress.jsonl",
    )

    result = run_batch(spec, root=tmp_path)

    assert result.status == "stalled"
    assert result.reason is not None and "no progress" in result.reason


def _vanished(pid: int) -> bool:
    for _ in range(40):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False
