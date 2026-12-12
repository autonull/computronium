"""A node update replaces its tree and restarts, never mid-job.

``node call update`` pushes the committed tree (``git archive HEAD`` of
the code and dependency files); the node validates every member before
writing any of them, refuses while a job runs, answers, and only then
restarts into the new tree. No token, no update; a foreign or
traversing member refuses the whole archive.
"""

from __future__ import annotations

import gzip
import io
import json
import secrets
import tarfile
import threading
import urllib.error
import urllib.request
from contextlib import contextmanager
from typing import TYPE_CHECKING

from computronium.measure.cli import main, make_node_server

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from pathlib import Path

_TOKEN = secrets.token_hex(8)


def _archive(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return gzip.compress(buffer.getvalue())


def _update_request(
    base: str, body: bytes, *, token: str | None = _TOKEN
) -> tuple[int, dict[str, object]]:
    request = urllib.request.Request(base + "/v1/update", data=body, method="POST")  # ruff: ignore[suspicious-url-open-usage] - loopback test server
    request.add_header("Content-Type", "application/gzip")
    if token:
        request.add_header("X-Node-Token", token)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # ruff: ignore[suspicious-url-open-usage] - loopback test server
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body_out = json.loads(exc.read() or b"{}")
        return exc.code, body_out if isinstance(body_out, dict) else {
            "error": str(body_out)
        }


def _job_request(
    base: str, payload: dict[str, object]
) -> tuple[int, dict[str, object]]:
    data = json.dumps(payload).encode()
    request = urllib.request.Request(base + "/v1/jobs", data=data, method="POST")  # ruff: ignore[suspicious-url-open-usage] - loopback test server
    request.add_header("X-Node-Token", _TOKEN)
    with urllib.request.urlopen(request, timeout=30) as response:  # ruff: ignore[suspicious-url-open-usage] - loopback test server
        return response.status, json.loads(response.read() or b"{}")


@contextmanager
def _node(
    results_dir: Path, code_root: Path, restart: Callable[[], None]
) -> Generator[str]:
    server = make_node_server(
        results_dir,
        "127.0.0.1",
        0,
        token=_TOKEN,
        code_root=code_root,
        restart=restart,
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


def _tree(tmp_path: Path) -> Path:
    root = tmp_path / "tree"
    (root / "computronium" / "measure").mkdir(parents=True)
    (root / "computronium" / "measure" / "cli.py").write_text("# old\n")
    (root / "pyproject.toml").write_text("# old\n")
    return root


def test_an_update_lands_its_tree_and_restarts(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    restarted: list[bool] = []
    with _node(tmp_path / "exp", root, lambda: restarted.append(True)) as base:
        code, payload = _update_request(
            base,
            _archive({
                "computronium/measure/cli.py": b"# new\n",
                "pyproject.toml": b"# new\n",
            }),
        )
    assert code == 200
    assert payload["updated"] is True
    assert payload["files"] == 2
    assert (root / "computronium" / "measure" / "cli.py").read_text() == "# new\n"
    assert (root / "pyproject.toml").read_text() == "# new\n"
    assert restarted == [True]


def test_an_update_without_the_token_is_refused(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    restarted: list[bool] = []
    with _node(tmp_path / "exp", root, lambda: restarted.append(True)) as base:
        code, _payload = _update_request(
            base, _archive({"pyproject.toml": b"# new\n"}), token=None
        )
    assert code == 401
    assert (root / "pyproject.toml").read_text() == "# old\n"
    assert restarted == []


def test_a_foreign_member_refuses_the_whole_archive(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    restarted: list[bool] = []
    with _node(tmp_path / "exp", root, lambda: restarted.append(True)) as base:
        code, payload = _update_request(
            base,
            _archive({
                "pyproject.toml": b"# new\n",
                "../evil.py": b"boom",
            }),
        )
    assert code == 400
    assert "refused update member" in str(payload["error"])
    # All-or-nothing: the valid member was not written either.
    assert (root / "pyproject.toml").read_text() == "# old\n"
    assert not (tmp_path / "evil.py").exists()
    assert restarted == []


def test_an_update_refuses_while_a_job_runs(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    with _node(tmp_path / "exp", root, lambda: None) as base:
        code, record = _job_request(
            base,
            {
                "command": "loop",
                "argv": ["--results", "500", "--tasks", "xor", "--device", "cpu"],
            },
        )
        assert code == 202
        code, payload = _update_request(base, _archive({"pyproject.toml": b"# new\n"}))
        assert code == 409
        assert "already running" in str(payload["error"]) or "running" in str(
            payload["error"]
        )
        cancel = urllib.request.Request(  # ruff: ignore[suspicious-url-open-usage] - loopback test server
            base + f"/v1/jobs/{record['id']}/cancel",
            data=b"{}",
            method="POST",
            headers={"X-Node-Token": _TOKEN},
        )
        with urllib.request.urlopen(cancel, timeout=30) as response:  # ruff: ignore[suspicious-url-open-usage] - loopback test server
            assert json.loads(response.read())["status"] == "cancelled"
    assert (root / "pyproject.toml").read_text() == "# old\n"


def test_node_call_update_pushes_the_committed_tree(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    restarted: list[bool] = []
    token_file = tmp_path / "token"
    token_file.write_text(_TOKEN)
    with _node(tmp_path / "exp", root, lambda: restarted.append(True)) as base:
        host, port = "127.0.0.1", base.rsplit(":", 1)[1]
        rc = main([
            "node",
            "call",
            "--host",
            host,
            "--port",
            port,
            "--token-file",
            str(token_file),
            "update",
        ])
    assert rc == 0
    # The real committed tree landed (the test's stub cli.py was replaced).
    assert (root / "computronium" / "measure" / "cli.py").is_file()
    assert "node serve" in (root / "computronium" / "measure" / "cli.py").read_text()
    assert (root / "uv.lock").is_file()
    assert restarted == [True]
