"""A node job produces an ExperimentBatch file and its report artifacts.

The node wraps the frozen measure command surface as child processes over
HTTP, one job at a time: no token, no control (401); a second job while
one runs is refused (409) and cancel stops it; a finished ``measure`` job
leaves its ExperimentBatch file in the node's results directory, listed
among its artifacts and downloadable over HTTP.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import scan_batches
from computronium.measure.cli import main, make_node_server

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

_TOKEN = secrets.token_hex(8)


def _request(
    base: str,
    method: str,
    path: str,
    payload: dict[str, object] | None = None,
    *,
    token: str | None = _TOKEN,
) -> tuple[int, dict[str, object]]:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(base + path, data=data, method=method)  # ruff: ignore[suspicious-url-open-usage] - loopback test server
    if token:
        request.add_header("X-Node-Token", token)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # ruff: ignore[suspicious-url-open-usage] - loopback test server
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read() or b"{}")
        return exc.code, body if isinstance(body, dict) else {"error": str(body)}


@contextmanager
def _node(
    results_dir: Path,
    *,
    token: str | None = _TOKEN,
    allow_from: tuple[str, ...] = (),
) -> Generator[str]:
    server = make_node_server(
        results_dir, "127.0.0.1", 0, token=token, allow_from=allow_from
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.node_jobs.shutdown()  # type: ignore[attr-defined]
        server.shutdown()
        server.server_close()
        thread.join(timeout=10.0)


def _wait_done(
    base: str, job_id: str, *, timeout_s: float = 240.0
) -> dict[str, object]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        code, record = _request(base, "GET", f"/v1/jobs/{job_id}")
        assert code == 200
        if record.get("status") != "running":
            return record
        time.sleep(0.25)
    raise AssertionError(f"job {job_id} still running after {timeout_s}s")


@pytest.mark.timeout(300)
def test_a_node_job_produces_an_experiment_batch(tmp_path: Path) -> None:
    results_dir = tmp_path / "exp"
    with _node(results_dir) as base:
        code, record = _request(
            base,
            "POST",
            "/v1/jobs",
            {
                "command": "measure",
                "argv": [
                    "--task",
                    "xor",
                    "--seeds",
                    "1",
                    "--epochs",
                    "1",
                    "--device",
                    "cpu",
                ],
            },
        )
        assert code == 202
        finished = _wait_done(base, str(record["id"]))
        assert finished["status"] == "done"
        assert finished["returncode"] == 0
        artifacts = finished["artifacts"]
        assert isinstance(artifacts, list)
        batches = [a for a in artifacts if str(a).endswith(".sqlite3")]
        assert batches

        snapshots = scan_batches(results_dir)
        assert len(snapshots) == 1
        assert snapshots[0].results[0].status == "ok"

        persisted = json.loads(
            (results_dir / "node-jobs" / f"{record['id']}.json").read_text(
                encoding="utf-8"
            )
        )
        assert persisted["status"] == "done"
        assert persisted["artifacts"] == finished["artifacts"]

        request = urllib.request.Request(  # ruff: ignore[suspicious-url-open-usage] - loopback test server
            base + f"/v1/artifacts/{batches[0]}",
            headers={"X-Node-Token": _TOKEN},
        )
        with urllib.request.urlopen(request, timeout=30) as response:  # ruff: ignore[suspicious-url-open-usage] - loopback test server
            assert response.read(15) == b"SQLite format 3"


def test_allow_from_accepts_only_listed_clients(tmp_path: Path) -> None:
    # No token at all: the allowlist alone decides who may connect.
    with _node(tmp_path / "exp", token=None, allow_from=("127.0.0.1",)) as base:
        code, payload = _request(base, "GET", "/v1/health", token=None)
        assert code == 200
        assert payload["allow_from"] == ["127.0.0.1"]
    with _node(tmp_path / "exp2", token=None, allow_from=("localhost",)) as base:
        code, _payload = _request(base, "GET", "/v1/health", token=None)
        assert code == 200
    with _node(tmp_path / "exp3", token=None, allow_from=("127.0.0.0/8",)) as base:
        code, _payload = _request(base, "GET", "/v1/health", token=None)
        assert code == 200


def test_allow_from_closes_unlisted_peers(tmp_path: Path) -> None:
    import http.client

    with (
        _node(tmp_path / "exp", token=None, allow_from=("192.0.2.1",)) as base,
        pytest.raises((
            urllib.error.URLError,
            http.client.RemoteDisconnected,
            ConnectionError,
        )),
    ):
        _request(base, "GET", "/v1/health", token=None)


def test_an_unresolvable_allow_from_refuses_to_serve(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"does not resolve|not an IP"):
        make_node_server(
            tmp_path / "exp", "127.0.0.1", 0, allow_from=("nonexistent.invalid",)
        )


def test_no_token_no_control(tmp_path: Path) -> None:
    with _node(tmp_path / "exp") as base:
        for method, path in (("GET", "/v1/health"), ("POST", "/v1/jobs")):
            code, _payload = _request(base, method, path, token=None)
            assert code == 401


@pytest.mark.timeout(300)
def test_a_second_job_is_refused_and_cancel_stops_it(tmp_path: Path) -> None:
    with _node(tmp_path / "exp") as base:
        code, record = _request(
            base,
            "POST",
            "/v1/jobs",
            {
                "command": "loop",
                "argv": ["--results", "500", "--tasks", "xor", "--device", "cpu"],
            },
        )
        assert code == 202
        code, _conflict = _request(
            base, "POST", "/v1/jobs", {"command": "doctor", "argv": []}
        )
        # doctor is not a job command (400); a job command conflicts (409)
        assert code == 400
        code, _conflict = _request(
            base,
            "POST",
            "/v1/jobs",
            {"command": "measure", "argv": ["--task", "xor"]},
        )
        assert code == 409
        code, cancelled = _request(base, "POST", f"/v1/jobs/{record['id']}/cancel", {})
        assert code == 200
        assert cancelled["status"] == "cancelled"


@pytest.mark.timeout(300)
def test_the_node_call_runs_a_job_end_to_end(tmp_path: Path) -> None:
    results_dir = tmp_path / "exp"
    token_file = tmp_path / "node.token"
    token_file.write_text(_TOKEN + "\n", encoding="utf-8")
    with _node(results_dir) as base:
        port = base.rsplit(":", 1)[-1]
        argv = [
            "node",
            "call",
            "--host",
            "127.0.0.1",
            "--port",
            port,
            "--token-file",
            str(token_file),
            "run",
            "measure",
            "--task",
            "xor",
            "--seeds",
            "1",
            "--epochs",
            "1",
            "--device",
            "cpu",
        ]
        assert main(argv) == 0
        snapshots = scan_batches(results_dir)
        assert snapshots
        assert all(row.status == "ok" for snap in snapshots for row in snap.results)


@pytest.mark.timeout(300)
def test_a_run_fans_out_over_two_nodes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    token_file = tmp_path / "node.token"
    token_file.write_text(_TOKEN + "\n", encoding="utf-8")
    dir_a = tmp_path / "exp-a"
    dir_b = tmp_path / "exp-b"
    with _node(dir_a) as base_a, _node(dir_b) as base_b:
        argv = [
            "node",
            "call",
            "--host",
            "127.0.0.1",
            "--port",
            base_a.rsplit(":", 1)[-1],
            "--also",
            f"127.0.0.1:{base_b.rsplit(':', 1)[-1]}",
            "--token-file",
            str(token_file),
            "run",
            "measure",
            "--task",
            "xor",
            "--seeds",
            "1",
            "--epochs",
            "1",
            "--device",
            "cpu",
        ]
        assert main(argv) == 0
        records = json.loads(capsys.readouterr().out)
        assert isinstance(records, list) and len(records) == 2
        assert {record["node"] for record in records} == {base_a, base_b}
        assert all(
            record["status"] == "done" and record["returncode"] == 0
            for record in records
        )
    for results_dir in (dir_a, dir_b):
        snapshots = scan_batches(results_dir)
        assert len(snapshots) == 1
        assert all(row.status == "ok" for snap in snapshots for row in snap.results)


def test_a_malformed_also_node_is_refused_at_parse() -> None:
    with pytest.raises(SystemExit) as exc:
        main(["node", "call", "--also", "noport", "status"])
    assert exc.value.code == 2


def test_a_status_poll_is_cached_and_survives_a_disconnecting_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression (2026-12-12 ovh wedge): a poll paid a full batch rescan plus
    a fresh ``git status`` every time; under a running job on a slow node the
    responses passed client timeouts and handler threads piled up until the
    node looked dead (``BrokenPipeError`` on disconnect was the symptom)."""
    import socket

    from computronium.measure import cli

    scans = 0
    versions = 0
    real_scan = cli.scan_batches
    real_version = cli.current_code_version

    def counting_scan(target: object) -> object:
        nonlocal scans
        scans += 1
        return real_scan(target)  # type: ignore[arg-type]

    def counting_version(*args: object, **kwargs: object) -> str:
        nonlocal versions
        versions += 1
        return real_version(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(cli, "scan_batches", counting_scan)
    monkeypatch.setattr(cli, "current_code_version", counting_version)
    with _node(tmp_path) as base:
        first, _ = _request(base, "GET", "/v1/status")
        second, _ = _request(base, "GET", "/v1/status")
        assert (first, second) == (200, 200)
        assert scans <= 1
        assert versions <= 1
        port = int(base.rsplit(":", 1)[1])
        with socket.create_connection(("127.0.0.1", port), timeout=30) as sock:
            sock.sendall(
                b"GET /v1/status HTTP/1.1\r\nHost: 127.0.0.1\r\n"
                b"Connection: close\r\n\r\n"
            )
        third, body = _request(base, "GET", "/v1/status")
        assert third == 200
        assert body["status"] == "ok"
