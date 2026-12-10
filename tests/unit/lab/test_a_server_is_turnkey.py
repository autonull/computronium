"""Lock (TODO132 R1): ``comp server`` is the one-command, zero-flag entrance.

The turnkey mode is policy, not a second server: ``serve`` is the locked
explicit mode, and ``server`` supplies what an operator had to make by
hand — a token generated once (mode ``0600``, never printed), a bind that
is remote by default, and the ``node.json`` the coordinator copies and
reads. A second run keeps the same token; an empty token file is refused
by name instead of silently rotated.

Planted defects, watched to fail: a token printed (the output lock), the
token rotated on restart (the second-run lock), ``node.json`` resolving
its token against the shell (the loader lock).
"""

from __future__ import annotations

import inspect
import json
import stat
import sys
from pathlib import Path

import pytest

from computronium.lab import cli, node
from computronium.lab.update import UpdatePlan


def _store(tmp_path: Path) -> Path:
    return tmp_path / "lab" / "lab.sqlite3"


def _serve_gate(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """Stand in for uvicorn: record the call, never bind a socket."""
    seen: dict[str, object] = {}

    def fake(
        config: node.NodeConfig,
        *,
        bind: str,
        port: int,
        update: object = None,
    ) -> None:
        seen.update(config=config, bind=bind, port=port, update=update)

    monkeypatch.setattr(node, "serve", fake)
    return seen


def test_a_token_is_generated_once_and_kept(tmp_path: Path) -> None:
    path = tmp_path / "node.token"
    token = node.ensure_token(path)

    assert path.read_text(encoding="utf-8").strip() == token
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert node.ensure_token(path) == token


def test_an_empty_token_file_is_refused_by_name(tmp_path: Path) -> None:
    path = tmp_path / "node.token"
    path.write_text("\n", encoding="utf-8")

    with pytest.raises(ValueError, match="delete it to generate a new token"):
        node.ensure_token(path)


def test_a_nodes_file_resolves_its_token_beside_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "node.token").write_text("abc", encoding="utf-8")
    node.write_node_file(
        tmp_path / "node.json",
        name="worker",
        base_url="http://10.0.0.7:8765",
        token_file=Path("node.token"),
    )

    monkeypatch.chdir(tmp_path.parent)
    targets = node.load_nodes(tmp_path / "node.json")

    assert [(t.name, t.base_url, t.token, t.factor) for t in targets] == [
        ("worker", "http://10.0.0.7:8765", "abc", 1.0)
    ]


def test_serve_has_no_bind_or_port_default() -> None:
    parameters = inspect.signature(node.serve).parameters

    assert parameters["bind"].default is inspect.Parameter.empty
    assert parameters["port"].default is inspect.Parameter.empty


def test_one_command_serves_and_writes_the_node_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen = _serve_gate(monkeypatch)
    store = _store(tmp_path)

    assert cli.main(["server", "--store", str(store), "--advertise", "10.0.0.7"]) == 0

    token_path = store.parent / "node.token"
    token = token_path.read_text(encoding="utf-8").strip()
    assert (seen["bind"], seen["port"]) == (node.SERVER_BIND, node.DEFAULT_PORT)
    assert seen["config"].token == token  # type: ignore[attr-defined]
    entries = json.loads((store.parent / "node.json").read_text(encoding="utf-8"))
    assert entries == [
        {
            "name": seen["config"].host_id,  # type: ignore[attr-defined]
            "base_url": f"http://10.0.0.7:{node.DEFAULT_PORT}",
            "token_file": "node.token",
        }
    ]
    plan = seen["update"]
    assert isinstance(plan, UpdatePlan)
    assert plan.argv[:3] == (sys.executable, "-m", "computronium.lab.cli")
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        f"server: {node.SERVER_BIND}:{node.DEFAULT_PORT}",
        f"server: node file {store.parent / 'node.json'}",
        f"server: token file {token_path}",
    ]
    assert all(token not in line for line in lines)


def test_a_second_run_keeps_the_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _serve_gate(monkeypatch)
    store = _store(tmp_path)
    cli.main(["server", "--store", str(store), "--advertise", "10.0.0.7"])
    first = (store.parent / "node.token").read_text(encoding="utf-8").strip()

    assert cli.main(["server", "--store", str(store), "--advertise", "10.0.0.7"]) == 0

    assert (store.parent / "node.token").read_text(encoding="utf-8").strip() == first
    assert seen["config"].token == first  # type: ignore[attr-defined]


def test_a_loopback_advertise_warns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _serve_gate(monkeypatch)

    cli.main(["server", "--store", str(_store(tmp_path)), "--advertise", "127.0.0.1"])

    assert "loopback" in capsys.readouterr().out


def test_a_server_outside_a_virtualenv_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "prefix", sys.base_prefix)

    assert cli.main(["server", "--store", str(_store(tmp_path))]) == 2
    assert "virtualenv" in capsys.readouterr().out
    assert not (_store(tmp_path).parent / "node.json").exists()


def test_coordinate_reads_the_server_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _store(tmp_path)
    node.write_node_file(
        store.parent / "node.json",
        name="worker",
        base_url="http://10.0.0.7:8765",
        token_file=Path("node.token"),
    )
    (store.parent / "node.token").write_text("abc", encoding="utf-8")
    seen: dict[str, object] = {}

    def fake_coordinate(
        targets: list[node.NodeTarget], tasks: list[str], canonical: Path, **_: object
    ) -> dict[str, object]:
        seen.update(targets=targets, tasks=tasks)
        return {"failures": []}

    monkeypatch.setattr(node, "coordinate", fake_coordinate)

    code = cli.main([
        "node",
        "--coordinate",
        "--nodes-file",
        str(store.parent / "node.json"),
        "--store",
        str(store),
    ])

    assert code == 0
    targets = seen["targets"]
    assert [(t.name, t.token) for t in targets] == [("worker", "abc")]  # type: ignore[attr-defined]
