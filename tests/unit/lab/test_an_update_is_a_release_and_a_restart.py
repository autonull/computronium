"""Lock (TODO132 R2): an update is a release and a restart.

The node never pulls: the coordinator sends the base tree it saw, the
target it built, the target tree, and the mailbox ``format-patch``
produced. The node proves the content twice — ``HEAD^{tree}`` equals
``base_tree`` before and ``target_tree`` after — and the whole series
applies or none of it does. Every refusal (dirty tree, base tree, applied
tree, sync, smoke) leaves the checkout at the content the node was
serving, re-synced, and the record names the stage and the tail.

The update routes exist only under ``comp server``: ``node --serve`` is
the locked explicit mode, and its app is unchanged.

Planted defects, watched to fail: the base-tree check removed (the
mismatch test), the applied-tree check removed (the tamper test), the
smoke removed (the rollback test), the busy flag removed (the overlap
test), the routes added to the explicit mode (the route lock).
"""

from __future__ import annotations

import json
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from computronium.lab import cli
from computronium.lab import node as node_mod
from computronium.lab import update as update_mod
from computronium.lab.node import JobActiveError, JobSupervisor, NodeConfig, create_app
from computronium.lab.update import (
    Release,
    UpdateCoordinator,
    UpdateError,
    UpdatePlan,
    UpdateRecord,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Mapping

_TOKEN = secrets.token_hex(8)


def _git(root: Path, *args: str) -> str:
    run = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=False
    )
    assert run.returncode == 0, run.stderr
    return run.stdout.strip()


def _series_repo(tmp_path: Path) -> tuple[Path, str, str]:
    """A two-commit checkout: A (base) and B (target), and their trees."""
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "test")
    _git(root, "config", "user.email", "test@computronium.invalid")
    (root / "a.txt").write_text("a\n", encoding="utf-8")
    _git(root, "add", "a.txt")
    _git(root, "commit", "-qm", "a")
    base = _git(root, "rev-parse", "HEAD")
    (root / "b.txt").write_text("b\n", encoding="utf-8")
    _git(root, "add", "b.txt")
    _git(root, "commit", "-qm", "b")
    return root, base, _git(root, "rev-parse", "HEAD")


def _release(root: Path, base: str, target: str) -> Release:
    patches = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "format-patch",
            "--binary",
            "--stdout",
            f"{base}..{target}",
        ],
        capture_output=True,
        check=True,
    ).stdout
    return Release(
        base_tree=_git(root, "rev-parse", f"{base}^{{tree}}"),
        target=target,
        target_tree=_git(root, "rev-parse", f"{target}^{{tree}}"),
        patches=patches,
    )


def _plan(tmp_path: Path, root: Path) -> UpdatePlan:
    return UpdatePlan(
        root=tmp_path / "node",
        git_root=root,
        python=Path(sys.executable),
        argv=("comp", "server"),
    )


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


class _Gate:
    """A gate that records what the update took and gave back."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def begin_update(self) -> None:
        self.calls.append("begin")

    def end_update(self) -> None:
        self.calls.append("end")


def _stubbed(
    tmp_path: Path, root: Path, *, restart: Callable[[], None] | None = None
) -> UpdateCoordinator:
    """A coordinator whose sync and smoke are free: the git proof stays real."""
    coordinator = UpdateCoordinator(
        _plan(tmp_path, root), _Gate(), restart=restart or (lambda: None)
    )
    coordinator._sync = lambda **_: None  # type: ignore[method-assign]
    coordinator._smoke = lambda: None  # type: ignore[method-assign]
    return coordinator


def _last_record(config: NodeConfig) -> dict[str, object]:
    path = config.root / "updates.jsonl"
    return json.loads(path.read_text(encoding="utf-8").splitlines()[-1])


def test_apply_moves_the_node_and_schedules_the_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(update_mod, "_RESTART_DELAY_S", 0.0)
    root, base, target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    release = _release(root, base, target)
    fired = threading.Event()
    gate = _Gate()
    coordinator = UpdateCoordinator(_plan(tmp_path, root), gate, restart=fired.set)
    coordinator._sync = lambda **_: None  # type: ignore[method-assign]
    coordinator._smoke = lambda: None  # type: ignore[method-assign]

    body = coordinator.apply(release)

    assert body["state"] == "applied"
    assert body["restarting"] is True
    assert _git(root, "rev-parse", "HEAD^{tree}") == release.target_tree
    assert coordinator.revision()["origin"] == target  # type: ignore[index]
    assert coordinator.summary()["state"] == "applied"
    assert fired.wait(5.0)
    assert gate.calls == ["begin", "end"]


def test_a_dirty_tree_is_refused_and_still_serves_the_base(
    tmp_path: Path,
) -> None:
    root, base, target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    release = _release(root, base, target)
    coordinator = _stubbed(tmp_path, root)
    (root / "a.txt").write_text("edited\n", encoding="utf-8")

    with pytest.raises(UpdateError) as refusal:
        coordinator.apply(release)

    assert (refusal.value.status, refusal.value.stage) == (409, "dirty")
    assert _git(root, "rev-parse", "HEAD^{tree}") == release.base_tree


def test_a_base_tree_mismatch_is_refused(tmp_path: Path) -> None:
    root, base, target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    release = _release(root, base, target)
    wrong = Release(
        base_tree=release.target_tree,
        target=release.target,
        target_tree=release.target_tree,
        patches=release.patches,
    )

    with pytest.raises(UpdateError) as refusal:
        _stubbed(tmp_path, root).apply(wrong)

    assert (refusal.value.status, refusal.value.stage) == (409, "base_tree")


def test_a_wrong_target_tree_rolls_back(tmp_path: Path) -> None:
    root, base, target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    release = _release(root, base, target)
    tampered = Release(
        base_tree=release.base_tree,
        target=release.target,
        target_tree=release.base_tree,
        patches=release.patches,
    )

    with pytest.raises(UpdateError) as refusal:
        _stubbed(tmp_path, root).apply(tampered)

    assert (refusal.value.status, refusal.value.stage) == (422, "tree")
    assert _git(root, "rev-parse", "HEAD^{tree}") == release.base_tree


def test_a_sync_failure_rolls_back_and_names_the_stage(
    tmp_path: Path,
) -> None:
    root, base, target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    release = _release(root, base, target)
    coordinator = _stubbed(tmp_path, root)
    stages: list[str] = []

    def failing_sync(*, stage: str) -> None:
        stages.append(stage)
        if stage == "sync":
            raise UpdateError("uv sync failed: boom", stage="sync", status=502)

    coordinator._sync = failing_sync  # type: ignore[method-assign]

    with pytest.raises(UpdateError) as refusal:
        coordinator.apply(release)

    assert (refusal.value.status, refusal.value.stage) == (502, "sync")
    assert stages == ["sync", "rollback"]
    assert _git(root, "rev-parse", "HEAD^{tree}") == release.base_tree
    record = _last_record(_config(tmp_path))
    assert (record["state"], record["stage"]) == ("failed", "sync")
    assert "boom" in str(record["detail"])


def test_a_smoke_failure_rolls_back_and_the_record_carries_the_tail(
    tmp_path: Path,
) -> None:
    root, base, target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    release = _release(root, base, target)
    coordinator = _stubbed(tmp_path, root)

    def failing_smoke() -> None:
        raise UpdateError("smoke failed: no app here", stage="smoke")

    coordinator._smoke = failing_smoke  # type: ignore[method-assign]

    with pytest.raises(UpdateError) as refusal:
        coordinator.apply(release)

    assert (refusal.value.status, refusal.value.stage) == (422, "smoke")
    assert _git(root, "rev-parse", "HEAD^{tree}") == release.base_tree
    record = _last_record(_config(tmp_path))
    assert record["pre_am"] == base
    assert (record["state"], record["stage"]) == ("refused", "smoke")
    assert "no app here" in str(record["detail"])


def test_a_mid_update_restart_reads_interrupted_and_serves_the_base(
    tmp_path: Path,
) -> None:
    root, base, target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    release = _release(root, base, target)
    plan = _plan(tmp_path, root)
    plan.root.mkdir(parents=True)
    record = UpdateRecord(
        id="crashed",
        state="applying",
        base_tree=release.base_tree,
        target=release.target,
        target_tree=release.target_tree,
        pre_am=base,
        stage="tree",
        started=1.0,
    )
    (plan.root / "updates.jsonl").write_text(
        json.dumps(record.to_dict()) + "\n", encoding="utf-8"
    )
    _git(root, "reset", "--hard", target)

    coordinator = UpdateCoordinator(plan, _Gate(), restart=lambda: None)

    assert _git(root, "rev-parse", "HEAD^{tree}") == release.base_tree
    assert coordinator.summary()["state"] == "interrupted"
    assert coordinator.revision()["tree"] == release.base_tree  # type: ignore[index]


def test_an_applied_release_is_not_rolled_back_by_its_applying_row(
    tmp_path: Path,
) -> None:
    """One update writes a record per stage; its latest state decides."""
    root, base, target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    release = _release(root, base, target)
    plan = _plan(tmp_path, root)
    plan.root.mkdir(parents=True)
    applying = UpdateRecord(
        id="finished",
        state="applying",
        base_tree=release.base_tree,
        target=release.target,
        target_tree=release.target_tree,
        pre_am=base,
        stage="apply",
        started=1.0,
    )
    applied = replace(applying, state="applied", stage="smoke", finished=2.0)
    (plan.root / "updates.jsonl").write_text(
        json.dumps(applying.to_dict()) + "\n" + json.dumps(applied.to_dict()) + "\n",
        encoding="utf-8",
    )
    _git(root, "reset", "--hard", target)

    coordinator = UpdateCoordinator(plan, _Gate(), restart=lambda: None)

    assert _git(root, "rev-parse", "HEAD^{tree}") == release.target_tree
    assert coordinator.summary()["state"] == "applied"
    assert coordinator.revision()["origin"] == target  # type: ignore[index]


def test_a_job_and_an_update_never_overlap(tmp_path: Path) -> None:
    supervisor = JobSupervisor(_config(tmp_path))
    record = supervisor.start_argv(
        [sys.executable, "-c", "import time; time.sleep(30)"], "test-sleep"
    )
    try:
        with pytest.raises(JobActiveError):
            supervisor.begin_update()
    finally:
        supervisor.cancel(record.job_id)
        deadline = time.monotonic() + 20.0
        while supervisor.active() is not None and time.monotonic() < deadline:
            time.sleep(0.1)
    supervisor.begin_update()
    with pytest.raises(JobActiveError):
        supervisor.start_argv([sys.executable, "-c", "print(1)"], "test-second")
    supervisor.end_update()


def test_the_known_commit_is_the_base_over_a_stale_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rolled-back node serves a known commit; the origin is its target."""
    root, base, target = _series_repo(tmp_path)
    node = node_mod.NodeTarget(name="n", base_url="http://127.0.0.1:1", token="")
    revision = {"tree": "a" * 40, "commit": base, "origin": target}
    monkeypatch.setattr(node_mod, "get_json", lambda *a, **k: {"revision": revision})

    _tree, base_commit = update_mod._heads(node, "git", root)

    assert base_commit == base


def test_the_update_routes_exist_only_under_server(tmp_path: Path) -> None:
    root, base, _target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    config = _config(tmp_path)
    supervisor = JobSupervisor(config)

    explicit = create_app(config, supervisor)
    with_updates = create_app(
        config,
        supervisor,
        updater=UpdateCoordinator(
            _plan(tmp_path, root), supervisor, restart=lambda: None
        ),
    )

    def paths(app: object) -> set[str]:
        return {
            str(getattr(route, "path", ""))
            for route in app.routes  # type: ignore[attr-defined]
        }

    assert "/v1/update" not in paths(explicit)
    assert {"/v1/update", "/v1/health"} <= paths(with_updates)
    status = node_mod.node_status(config, supervisor)
    assert "revision" not in status and "updates" not in status


def test_the_sync_targets_the_serving_interpreter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, base, _target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    seen: dict[str, object] = {}

    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        seen.update(argv=argv, kwargs=kwargs)
        return subprocess.CompletedProcess(argv, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(update_mod.subprocess, "run", fake_run)
    coordinator = UpdateCoordinator(
        _plan(tmp_path, root), _Gate(), restart=lambda: None
    )

    coordinator._sync(stage="sync")

    argv = seen["argv"]
    assert argv[1:] == ["sync", "--dev", "--locked"]  # type: ignore[index]
    kwargs = seen["kwargs"]
    assert kwargs["env"]["UV_PROJECT_ENVIRONMENT"] == sys.prefix  # type: ignore[index]
    assert kwargs["cwd"] == root  # type: ignore[index]


def test_the_restart_is_the_parser_argv_not_a_shell() -> None:
    args = cli._parser().parse_args([
        "server",
        "--store",
        "s.sqlite3",
        "--advertise",
        "10.0.0.7",
        "--port",
        "9000",
    ])

    argv = cli._server_argv(args)

    assert argv[:3] == [sys.executable, "-m", "computronium.lab.cli"]
    again = cli._parser().parse_args(argv[3:])
    assert (again.command, again.store, again.advertise, again.port) == (
        "server",
        Path("s.sqlite3"),
        "10.0.0.7",
        9000,
    )


@contextmanager
def _served(config: NodeConfig, updater: UpdateCoordinator) -> Generator[str]:
    import uvicorn

    supervisor = JobSupervisor(config)
    app = create_app(config, supervisor, updater=updater)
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
        except Exception:  # ruff: ignore[blind-except] - not up yet; the deadline decides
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
    base: str, path: str, token: str, body: Mapping[str, object] | None = None
) -> bytes:
    request = urllib.request.Request(  # ruff: ignore[suspicious-url-open-usage] - loopback test server
        f"{base}{path}",
        method="GET" if body is None else "POST",
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=120.0) as response:  # ruff: ignore[suspicious-url-open-usage] - loopback test server
        return response.read()


def test_a_job_during_an_update_is_409_and_then_the_node_updates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(update_mod, "_RESTART_DELAY_S", 0.0)
    root, base, target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    release = _release(root, base, target)
    config = _config(tmp_path)
    supervisor = JobSupervisor(config)
    fired = threading.Event()
    coordinator = UpdateCoordinator(
        _plan(tmp_path, root), supervisor, restart=fired.set
    )
    coordinator._sync = lambda **_: None  # type: ignore[method-assign]
    coordinator._smoke = lambda: None  # type: ignore[method-assign]
    body = {
        "base_tree": release.base_tree,
        "target": release.target,
        "target_tree": release.target_tree,
        "patches": release.patches.decode("utf-8"),
    }

    with _served(config, coordinator) as served:
        running = supervisor.start_argv(
            [sys.executable, "-c", "import time; time.sleep(30)"], "test-sleep"
        )
        try:
            with pytest.raises(urllib.error.HTTPError) as refusal:
                _raw(served, "/v1/update", config.token, body)
            assert refusal.value.code == 409
        finally:
            supervisor.cancel(running.job_id)
            deadline = time.monotonic() + 20.0
            while supervisor.active() is not None and time.monotonic() < deadline:
                time.sleep(0.1)

        applied = json.loads(_raw(served, "/v1/update", config.token, body))
        health = json.loads(_raw(served, "/v1/health", config.token))
        records = json.loads(_raw(served, "/v1/update", config.token))

    assert applied["state"] == "applied"
    assert applied["restarting"] is True
    assert health["revision"]["tree"] == release.target_tree
    assert health["revision"]["origin"] == target
    assert health["updates"]["state"] == "applied"
    assert health["updates"]["target_tree"] == release.target_tree
    assert [row["state"] for row in records["updates"]] == ["applying", "applied"]
    assert fired.wait(5.0)


def test_a_wrong_token_is_refused_by_the_update_route(
    tmp_path: Path,
) -> None:
    root, base, _target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    config = _config(tmp_path)
    supervisor = JobSupervisor(config)
    coordinator = UpdateCoordinator(
        _plan(tmp_path, root), supervisor, restart=lambda: None
    )

    with (
        _served(config, coordinator) as served,
        pytest.raises(urllib.error.HTTPError) as refusal,
    ):
        _raw(served, "/v1/update", "wrong-token")

    assert refusal.value.code == 401


def test_update_nodes_sends_the_series_and_waits_for_the_tree(
    tmp_path: Path,
) -> None:
    """`comp update` end to end: check, apply, then `already at` the tree."""
    root, base, target = _series_repo(tmp_path)
    _git(root, "reset", "--hard", base)
    release = _release(root, base, target)
    config = _config(tmp_path)
    supervisor = JobSupervisor(config)
    coordinator = UpdateCoordinator(
        _plan(tmp_path, root), supervisor, restart=lambda: None
    )
    coordinator._sync = lambda **_: None  # type: ignore[method-assign]
    coordinator._smoke = lambda: None  # type: ignore[method-assign]
    nodes = tmp_path / "nodes" / "node.json"

    with _served(config, coordinator) as served:
        (tmp_path / "nodes").mkdir(parents=True, exist_ok=True)
        (tmp_path / "nodes" / "node.token").write_text(config.token, encoding="utf-8")
        node_mod.write_node_file(
            nodes, name="worker", base_url=served, token_file=Path("node.token")
        )
        checked = update_mod.update_nodes(nodes, git_root=root, to=target, apply=False)
        untouched = _git(root, "rev-parse", "HEAD^{tree}")
        applied = update_mod.update_nodes(nodes, git_root=root, to=target, poll_s=0.1)
        again = update_mod.update_nodes(nodes, git_root=root, to=target, poll_s=0.1)

    assert checked["target_tree"] == release.target_tree
    assert [outcome["status"] for outcome in checked["nodes"]] == ["checked"]
    assert untouched == release.base_tree
    assert applied["target"] == target
    assert [(outcome["name"], outcome["status"]) for outcome in applied["nodes"]] == [
        ("worker", "applied")
    ]
    assert again["nodes"][0]["status"] == "already"
    assert _git(root, "rev-parse", "HEAD^{tree}") == release.target_tree
