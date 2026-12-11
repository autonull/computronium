"""Lock: a Computronium node is directed over HTTP, one job at a time.

The node wraps the existing CLI (`comp sweep`/`round --run`) rather than
reimplementing it: a typed job becomes one argv, run as a subprocess whose
store is resumable by cell key. The locks that matter at this boundary:

- no token, no control (401); a second job while one runs is refused (409);
- cancel stops the job and a re-post resumes from missing cells only;
- a shard merge never overwrites a verdict: same key, different result is
  a counted conflict, not a silent win for the shard;
- unknown tasks and budget-less round runs are refused before any spend.

Planted defects, watched to fail: token check removed (401 test), the
one-job guard removed (409 test), merge switched to INSERT OR REPLACE
(conflict test).
"""

from __future__ import annotations

import dataclasses
import json
import secrets
import socket
import subprocess  # ruff: ignore[suspicious-subprocess-import] - spawns a real node for the signal lock
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from computronium.lab import node as node_mod
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.node import (
    JobActiveError,
    JobRecord,
    JobSpec,
    JobSupervisor,
    NodeConfig,
    assign_tasks,
    build_argv,
    create_app,
    merge_store,
)
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

_TOKEN = secrets.token_hex(8)


def _config(tmp_path: Path) -> NodeConfig:
    root = tmp_path / "node"
    return NodeConfig(
        host_id="test-node",
        root=root,
        store=root / "store.sqlite3",
        pilot=root / "pilot.json",
        report=root / "report.md",
        token=_TOKEN,
    )


def _result(seed: int, metric: float) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(), task="digits", seed=seed, epochs=1),
        status="ok",
        metrics={"val_acc": metric},
        ruler="val_acc",
    )


def _print_argv(spec: JobSpec, config: NodeConfig) -> list[str]:
    return [sys.executable, "-c", "print('node-job-ok')"]


def _sleep_argv(spec: JobSpec, config: NodeConfig) -> list[str]:
    return [sys.executable, "-c", "import time; time.sleep(60)"]


@contextmanager
def _server(
    config: NodeConfig,
    factory: object,
) -> Generator[str]:
    import uvicorn

    app = create_app(config, argv_factory=factory)  # type: ignore[arg-type]
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        try:
            node_mod.get_json(base, config.token, "/v1/health")
            break
        except Exception:  # ruff: ignore[blind-except] - server not up yet; the deadline decides
            time.sleep(0.1)
    else:  # pragma: no cover - diagnostic path
        msg = f"node server did not come up on {base}"
        raise RuntimeError(msg)
    try:
        yield base
    finally:
        server.should_exit = True
        thread.join(timeout=10.0)


def _raw(
    base: str, path: str, *, token: str | None, data: bytes | None = None
) -> bytes:
    request = urllib.request.Request(  # ruff: ignore[suspicious-url-open-usage] - loopback test server
        f"{base}{path}",
        method="POST" if data is not None else "GET",
        data=data,
        headers={}
        if token is None
        else {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30.0) as response:  # ruff: ignore[suspicious-url-open-usage] - loopback test server
        return response.read()


def test_sweep_argv_names_task_store_pilot_and_bounds(tmp_path: Path) -> None:
    config = _config(tmp_path)
    argv = build_argv(
        JobSpec(kind="sweep", tasks=("digits",), seeds=2, workers=3, threads=2),
        config,
    )
    assert argv[:4] == [sys.executable, "-m", "computronium.lab.cli", "sweep"]
    assert "--tasks" in argv and "digits" in argv
    assert str(config.store.resolve()) in argv
    assert str(config.pilot.resolve()) in argv


def test_unknown_task_and_budgetless_round_are_refused(tmp_path: Path) -> None:
    config = _config(tmp_path)
    with pytest.raises(ValueError, match="unknown task"):
        build_argv(JobSpec(kind="sweep", tasks=("digits_typo",)), config)
    with pytest.raises(ValueError, match="budget_minutes"):
        JobSpec(kind="round-run")


def test_supervisor_runs_one_job_and_cancel_stops_it(tmp_path: Path) -> None:
    supervisor = JobSupervisor(_config(tmp_path))
    record = supervisor.start_argv(
        [sys.executable, "-c", "import time; time.sleep(60)"], "test-sleep"
    )
    with pytest.raises(JobActiveError):
        supervisor.start_argv([sys.executable, "-c", "print(1)"], "test-second")

    supervisor.cancel(record.job_id)
    deadline = time.monotonic() + 10.0
    final = supervisor.get(record.job_id)
    while final.status == "running" and time.monotonic() < deadline:
        time.sleep(0.1)
        final = supervisor.get(record.job_id)
    assert final.status == "cancelled"


def test_a_running_record_at_restart_reads_interrupted(tmp_path: Path) -> None:
    config = _config(tmp_path)
    config.jobs_dir.mkdir(parents=True)
    record = JobRecord(job_id="old", kind="sweep", argv=[], started=1.0)
    (config.jobs_dir / "old.json").write_text(
        json.dumps(record.to_dict()), encoding="utf-8"
    )

    supervisor = JobSupervisor(config)

    assert supervisor.get("old").status == "interrupted"


def test_merge_counts_conflicts_and_never_overwrites(tmp_path: Path) -> None:
    canonical = Store(tmp_path / "canonical.sqlite3")
    shard = Store(tmp_path / "shard.sqlite3")
    canonical.append(_result(seed=0, metric=0.5))
    shard.append(_result(seed=0, metric=0.9))  # same key, different verdict
    shard.append(_result(seed=1, metric=0.7))

    report = merge_store(canonical.path, shard.path)

    assert (report.added, report.conflicts, report.duplicates) == (1, 1, 0)
    merged = {row.spec.seed: row.metrics["val_acc"] for row in canonical.results()}
    assert merged == {0: 0.5, 1: 0.7}
    again = merge_store(canonical.path, shard.path)
    assert (again.added, again.conflicts) == (0, 1)


def test_assignment_balances_predicted_minutes(tmp_path: Path) -> None:
    predicted = {"big": 100.0, "small": 10.0, "tiny": 10.0}
    factors = {"fast": 2.0, "slow": 1.0}

    assignment = assign_tasks(list(predicted), predicted, factors)

    assert assignment["fast"] == ["big"]
    assert sorted(assignment["slow"]) == ["small", "tiny"]


def test_node_requires_token_and_runs_a_job(tmp_path: Path) -> None:
    config = _config(tmp_path)
    with _server(config, _print_argv) as base:
        with pytest.raises(urllib.error.HTTPError) as raised:
            _raw(base, "/v1/health", token=None)
        assert raised.value.code == 401

        health = node_mod.get_json(base, _TOKEN, "/v1/health")
        assert health["host_id"] == "test-node"
        assert health["store"]["total"] == 0  # type: ignore[index]

        record = node_mod.post_job(base, _TOKEN, JobSpec(kind="calibrate"))
        final = node_mod.wait_job(
            base, _TOKEN, str(record["job_id"]), poll_s=0.2, timeout_s=30.0
        )
        assert final["status"] == "done"
        assert "node-job-ok" in str(final["log_tail"])


def test_a_noauth_node_answers_without_a_token(tmp_path: Path) -> None:
    """The operator's explicit choice: no token, the control routes answer."""
    config = dataclasses.replace(_config(tmp_path), token="", noauth=True)
    with _server(config, _print_argv) as base:
        health = json.loads(_raw(base, "/v1/health", token=None))
        assert health["host_id"] == "test-node"


def test_node_refuses_a_second_job_until_cancelled(tmp_path: Path) -> None:
    config = _config(tmp_path)
    with _server(config, _sleep_argv) as base:
        record = node_mod.post_job(
            base, _TOKEN, JobSpec(kind="sweep", tasks=("digits",))
        )
        body = json.dumps({"kind": "calibrate"}).encode()
        with pytest.raises(urllib.error.HTTPError) as raised:
            _raw(base, "/v1/jobs", token=_TOKEN, data=body)
        assert raised.value.code == 409

        node_mod.http_request(
            base,
            _TOKEN,
            "POST",
            f"/v1/jobs/{record['job_id']}/cancel",
        )
        final = node_mod.wait_job(
            base, _TOKEN, str(record["job_id"]), poll_s=0.2, timeout_s=30.0
        )
        assert final["status"] == "cancelled"


def test_calibrate_and_pull_a_store_artifact(tmp_path: Path) -> None:
    config = _config(tmp_path)
    Store(config.store).append(_result(seed=0, metric=0.5))
    with _server(config, _print_argv) as base:
        calibration = json.loads(
            node_mod.http_request(base, _TOKEN, "POST", "/v1/calibrate").decode()
        )
        assert calibration["host_id"] == "test-node"  # type: ignore[index]
        assert calibration["seconds"] >= 0.0  # type: ignore[index]

        dest = tmp_path / "pulled.sqlite3"
        node_mod.pull_artifact(base, _TOKEN, "store", dest)
        assert len(Store(dest).results()) == 1


@pytest.mark.timeout(300)
def test_daemon_shutdown_takes_its_job_with_it(tmp_path: Path) -> None:
    """A real `comp node --serve` subprocess: SIGTERM stops the job too.

    Measured 2026-12-08: uvicorn's own SIGTERM handling exited the daemon
    before the supervisor's finally ran, leaving the sweep as an orphan
    writing into a node nobody was watching. The node now installs its own
    SIGTERM/SIGINT handler, and startup kills a recorded job's process
    group, so a stopped node never leaves a worker behind.
    """
    import socket

    root = tmp_path / "node"
    root.mkdir(parents=True, exist_ok=True)
    (root / "token.txt").write_text(secrets.token_hex(8), encoding="utf-8")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "computronium.lab.cli",
            "node",
            "--serve",
            "--bind",
            "127.0.0.1",
            "--port",
            str(port),
            "--token-file",
            str(root / "token.txt"),
            "--host-id",
            "sigterm-test",
            "--store",
            str(root / "s.sqlite3"),
            "--pilot",
            str(root / "p.json"),
            "--report",
            str(root / "r.md"),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    token = (root / "token.txt").read_text(encoding="utf-8")
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 60.0
        while True:
            try:
                node_mod.get_json(base, token, "/v1/health")
                break
            except Exception:  # ruff: ignore[blind-except] - server not up yet
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.2)
        record = node_mod.post_job(
            base, token, JobSpec(kind="sweep", tasks=("digits",), workers=1, threads=1)
        )
        job_id = str(record["job_id"])
        time.sleep(5.0)
        assert node_mod.get_job(base, token, job_id)["status"] == "running"

        proc.terminate()
        assert proc.wait(timeout=120.0) == 0
        time.sleep(2.0)
        leftover = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv
            ["pgrep", "-f", f"{root / 's.sqlite3'}"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert not leftover.stdout.strip()
        record = JobRecord.from_dict(
            json.loads((root / "jobs" / f"{job_id}.json").read_text(encoding="utf-8"))
        )
        assert record.status == "cancelled"
    finally:
        if proc.poll() is None:  # pragma: no cover - diagnostic path
            proc.kill()
            proc.wait(timeout=30.0)


def test_mcp_adapter_dispatches_without_the_transport(tmp_path: Path) -> None:
    from computronium.lab import node_mcp

    config = _config(tmp_path)
    supervisor = JobSupervisor(config)
    status = node_mcp.call_tool("node_status", config, supervisor, {})
    assert status["host_id"] == "test-node"
    if not node_mcp.available():
        with pytest.raises(RuntimeError, match="MCP transport is not installed"):
            node_mcp.serve_mcp(config)
