"""A Computronium node: one machine's lab, directed and queried remotely.

A node is a thin HTTP supervisor over the existing CLI. It does not
reimplement sweep, round or health: a job is a typed request built into one
``comp`` argv and run as a subprocess in its own process group, so the
store's key-resumability is the recovery story — cancel a job and the next
one re-posts the missing cells only. One active job per node; pilots and
references stay on the node that measured them (`TODO127` I15); the
coordinator merges shard stores by cell key and reads the health matrix
from the merged store only.

Transport is HTTP (FastAPI, already declared for deployment serving);
`node_mcp.py` adapts the same service functions for MCP agents.
"""

from __future__ import annotations

import atexit
import contextlib
import json
import os
import platform
import secrets
import shutil
import signal
import socket
import sqlite3
import subprocess  # ruff: ignore[suspicious-subprocess-import] - the node runs the lab CLI
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from computronium.lab.update import (
    Release,
    UpdateCoordinator,
    UpdateError,
    UpdatePlan,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence


__all__ = [
    "DEFAULT_PORT",
    "KINDS",
    "NODE_BIND",
    "SERVER_BIND",
    "JobActiveError",
    "JobNotFoundError",
    "JobRecord",
    "JobSpec",
    "MergeReport",
    "NodeConfig",
    "NodeTarget",
    "UpdateRequest",
    "assign_tasks",
    "build_argv",
    "coordinate",
    "create_app",
    "ensure_token",
    "get_job",
    "lan_address",
    "load_nodes",
    "merge_store",
    "node_status",
    "post_job",
    "predicted_minutes",
    "pull_artifact",
    "serve",
    "wait_job",
    "write_node_file",
]

#: The job kinds a node will run. Anything else is refused at the boundary:
#: a remote caller names a lab operation, never a shell command.
KINDS: tuple[str, ...] = ("sweep", "round-run", "calibrate")

_DEVICES = ("auto", "cpu", "cuda")

#: The explicit mode (`node --serve`) is loopback; the turnkey one
#: (`comp server`) is remote by default, and the port is always named so
#: `node.json` advertises the port the server actually bound.
NODE_BIND = "127.0.0.1"
SERVER_BIND = "0.0.0.0"  # ruff: ignore[hardcoded-bind-all-interfaces] - remote by default; --bind overrides
DEFAULT_PORT = 8765


class JobActiveError(RuntimeError):
    """A job is already running on this node; one at a time, by design."""


class JobNotFoundError(KeyError):
    """No job with that id has run on this node."""


@dataclass(frozen=True, slots=True)
class NodeConfig:
    """One node's identity and its lab files. Absolutes keep jobs honest.

    ``noauth`` is an explicit operator choice: every control route answers
    without a token, so the bind must stay on a trusted network.
    """

    host_id: str
    root: Path
    store: Path
    pilot: Path
    report: Path
    token: str = ""
    noauth: bool = False

    @property
    def jobs_dir(self) -> Path:
        """Where job records and logs live."""
        return self.root / "jobs"

    @property
    def health_file(self) -> Path:
        """The matrix file the node's sweeps write (beside the report)."""
        return self.report.with_name("health.json")

    @property
    def calibration_file(self) -> Path:
        """This host's measured calibration, written by `/v1/calibrate`."""
        return self.root / "calibration.json"


def ensure_token(path: Path) -> str:
    """The node's token: generate it once with mode ``0600``, or read it.

    The generation is a link of a fully written temp file, so the loser of
    a race reads the winner's token and never a partial file. An empty
    file is refused by name; it is never rotated silently (delete it).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(token)
        with contextlib.suppress(FileExistsError):
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    existing = path.read_text(encoding="utf-8").strip()
    if not existing:
        msg = f"{path} is empty; delete it to generate a new token"
        raise ValueError(msg)
    return existing


@dataclass(frozen=True, slots=True)
class JobSpec:
    """One typed lab operation. Budgets are part of the type, not advice."""

    kind: Literal["sweep", "round-run", "calibrate"]
    tasks: tuple[str, ...] = ()
    seeds: int = 1
    workers: int = 1
    threads: int = 1
    epochs: int | None = None
    limit: int | None = None
    primitive: str | None = None
    axis: str | None = None
    device: str | None = None
    budget_minutes: float | None = None
    budget_cells: int | None = None
    timeout_s: float | None = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            msg = f"unknown job kind {self.kind!r}; the kinds are {list(KINDS)}"
            raise ValueError(msg)
        for name, value in (
            ("seeds", self.seeds),
            ("workers", self.workers),
            ("threads", self.threads),
        ):
            if not 1 <= value <= 256:
                msg = f"{name} must be within 1..256, got {value}"
                raise ValueError(msg)
        if self.device is not None and self.device not in _DEVICES:
            msg = f"unknown device {self.device!r}; expected one of {list(_DEVICES)}"
            raise ValueError(msg)
        if self.kind == "sweep" and not self.tasks:
            msg = "a sweep job needs at least one task"
            raise ValueError(msg)
        if self.kind == "round-run" and not (
            self.budget_minutes and self.budget_minutes > 0
        ):
            msg = "a round-run job needs a positive budget_minutes"
            raise ValueError(msg)


def _check_tasks(tasks: Sequence[str]) -> list[str]:
    """Refuse an unknown task by name, before a worker spends a cell on it."""
    from computronium.experiment.registry.task_registry import get_task_registry

    registry = get_task_registry()
    unknown = [task for task in tasks if task not in registry]
    if unknown:
        msg = f"unknown task(s) {unknown}; registered: {list(registry.task_ids())}"
        raise ValueError(msg)
    return list(tasks)


def _sweep_argv(spec: JobSpec, base: list[str], store: str, pilot: str) -> list[str]:
    """The sweep argv: the node's measured cells, priced by its own pilot."""
    argv = [
        *base,
        "sweep",
        "--tasks",
        ",".join(_check_tasks(spec.tasks)),
        "--seeds",
        str(spec.seeds),
        "--workers",
        str(spec.workers),
        "--threads",
        str(spec.threads),
        "--store",
        store,
        "--pilot",
        pilot,
    ]
    for flag, value in (
        ("--epochs", spec.epochs),
        ("--limit", spec.limit),
        ("--timeout", spec.timeout_s),
    ):
        if value is not None:
            argv += [flag, str(value)]
    if spec.primitive:
        argv += ["--primitive", spec.primitive]
    if spec.axis:
        argv += ["--axis", spec.axis]
    if spec.device:
        argv += ["--device", spec.device]
    return argv


def build_argv(
    spec: JobSpec,
    config: NodeConfig,
    *,
    executable: str | None = None,
) -> list[str]:
    """The one `comp` argv a typed job becomes. Paths are absolute."""
    base = [executable or sys.executable, "-m", "computronium.lab.cli"]
    store, pilot = str(config.store.resolve()), str(config.pilot.resolve())
    match spec.kind:
        case "sweep":
            return _sweep_argv(spec, base, store, pilot)
        case "round-run":
            argv = [
                *base,
                "round",
                "--run",
                "--store",
                store,
                "--pilot",
                pilot,
                "--report",
                str(config.report.resolve()),
                "--workers",
                str(spec.workers),
                "--threads",
                str(spec.threads),
                "--budget-minutes",
                str(spec.budget_minutes),
            ]
            if spec.budget_cells is not None:
                argv += ["--budget-cells", str(spec.budget_cells)]
            return argv
        case "calibrate":
            return [
                *base,
                "pilot",
                "--task",
                "xor",
                "--epochs",
                "1",
                "--workers",
                "1",
                "--threads",
                "1",
                "--store",
                str((config.root / "calibration.sqlite3").resolve()),
                "--pilot",
                pilot,
            ]
    msg = f"unhandled job kind {spec.kind!r}"  # pragma: no cover - Literal-closed
    raise ValueError(msg)


@dataclass
class JobRecord:
    """The on-disk truth of one job: written at start, at finish, at cancel."""

    job_id: str
    kind: str
    argv: list[str]
    status: str = "running"
    started: float = 0.0
    finished: float | None = None
    exit_code: int | None = None
    pid: int | None = None
    error: str | None = None

    @property
    def elapsed_s(self) -> float | None:
        """Seconds from start to finish, or None while running."""
        return None if self.finished is None else self.finished - self.started

    def to_dict(self) -> dict[str, object]:
        """The record as the wire and the disk both carry it."""
        data: dict[str, object] = asdict(self)
        data["elapsed_s"] = self.elapsed_s
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> JobRecord:
        """Rebuild a record from its on-disk JSON."""
        argv_raw = data.get("argv")
        argv = [str(item) for item in argv_raw] if isinstance(argv_raw, list) else []
        finished_raw = data.get("finished")
        exit_raw = data.get("exit_code")
        pid_raw = data.get("pid")
        error_raw = data.get("error")
        started_raw = data.get("started")
        return cls(
            job_id=str(data["job_id"]),
            kind=str(data["kind"]),
            argv=argv,
            status=str(data.get("status", "running")),
            started=float(started_raw) if isinstance(started_raw, int | float) else 0.0,
            finished=float(finished_raw)
            if isinstance(finished_raw, int | float)
            else None,
            exit_code=int(exit_raw) if isinstance(exit_raw, int | float) else None,
            pid=int(pid_raw) if isinstance(pid_raw, int | float) else None,
            error=str(error_raw) if error_raw is not None else None,
        )


class JobSupervisor:
    """Runs one lab subprocess at a time; records survive a daemon restart."""

    def __init__(
        self,
        config: NodeConfig,
        argv_factory: Callable[[JobSpec, NodeConfig], list[str]] = build_argv,
    ) -> None:
        self._config = config
        self._argv_factory = argv_factory
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._record: JobRecord | None = None
        self._log_fh: BinaryIO | None = None
        self._cancel_at: float | None = None
        self._updating = False
        self._recover()
        atexit.register(self.close)

    # -- disk records -----------------------------------------------------

    def _record_path(self, job_id: str) -> Path:
        return self._config.jobs_dir / f"{job_id}.json"

    def _write(self, record: JobRecord) -> None:
        self._config.jobs_dir.mkdir(parents=True, exist_ok=True)
        path = self._record_path(record.job_id)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(path)

    def _read(self, job_id: str) -> JobRecord:
        path = self._record_path(job_id)
        if not path.exists():
            msg = f"no job {job_id!r} on this node"
            raise JobNotFoundError(msg)
        return JobRecord.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def _recover(self) -> None:
        """A record still 'running' at startup was interrupted by a restart."""
        if not self._config.jobs_dir.exists():
            return
        for path in sorted(self._config.jobs_dir.glob("*.json")):
            record = JobRecord.from_dict(json.loads(path.read_text(encoding="utf-8")))
            if record.status == "running":
                if record.pid is not None:
                    with contextlib.suppress(ProcessLookupError, PermissionError):
                        os.killpg(record.pid, signal.SIGTERM)
                record.status = "interrupted"
                record.finished = time.time()
                record.error = "node restarted during job; re-post to resume"
                self._write(record)

    # -- lifecycle --------------------------------------------------------

    def _refresh_locked(self) -> JobRecord | None:
        """Finalize the active record if its process has exited."""
        record = self._record
        if record is None or record.status != "running" or self._proc is None:
            return record
        code = self._proc.poll()
        if code is None:
            if (
                self._cancel_at is not None
                and time.monotonic() > self._cancel_at + 10.0
            ):  # pragma: no cover - escalation path
                os.killpg(self._proc.pid, signal.SIGKILL)
            return record
        record.exit_code = code
        record.finished = time.time()
        record.status = (
            "cancelled"
            if self._cancel_at is not None
            else ("done" if code == 0 else "failed")
        )
        self._write(record)
        self._proc = None
        self._cancel_at = None
        if self._log_fh is not None:
            self._log_fh.close()
            self._log_fh = None
        return record

    def active(self) -> JobRecord | None:
        """The running job, if any, finalizing finished ones on the way."""
        with self._lock:
            record = self._refresh_locked()
            return record if record is not None and record.status == "running" else None

    def start(self, spec: JobSpec) -> JobRecord:
        """Start one typed job; `JobActiveError` if one is already running."""
        return self.start_argv(self._argv_factory(spec, self._config), spec.kind)

    def calibrate_argv(self) -> list[str]:
        """The argv `/v1/calibrate` runs, via this node's argv factory."""
        return self._argv_factory(JobSpec(kind="calibrate"), self._config)

    def start_argv(self, argv: Sequence[str], kind: str) -> JobRecord:
        """Start an already-built argv. The HTTP layer never reaches this."""
        with self._lock:
            self._refresh_locked()
            if self.active() is not None:
                msg = "a job is already running on this node"
                raise JobActiveError(msg)
            if self._updating:
                msg = "an update is applying on this node"
                raise JobActiveError(msg)
            self._config.jobs_dir.mkdir(parents=True, exist_ok=True)
            job_id = f"{int(time.time())}-{secrets.token_hex(3)}"
            log_path = self._config.jobs_dir / f"{job_id}.log"
            log_fh = log_path.open("wb")
            proc = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - argv built by build_argv
                list(argv),
                stdout=log_fh,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            self._log_fh = log_fh
            self._proc = proc
            self._cancel_at = None
            record = JobRecord(
                job_id=job_id,
                kind=kind,
                argv=list(argv),
                started=time.time(),
                pid=proc.pid,
            )
            self._record = record
            self._write(record)
            return record

    def begin_update(self) -> None:
        """Hold the node for a release: no job starts while it applies."""
        with self._lock:
            if self.active() is not None:
                msg = "a job is already running on this node"
                raise JobActiveError(msg)
            if self._updating:
                msg = "an update is already applying on this node"
                raise JobActiveError(msg)
            self._updating = True

    def end_update(self) -> None:
        """Release the node: a job may start again."""
        with self._lock:
            self._updating = False

    def get(self, job_id: str) -> JobRecord:
        """One job's record, finalizing it first if it just finished."""
        with self._lock:
            record = self._refresh_locked()
            if record is not None and record.job_id == job_id:
                return record
        return self._read(job_id)

    def cancel(self, job_id: str) -> JobRecord:
        """SIGTERM the job's process group; the store resumes on re-post."""
        with self._lock:
            record = self._refresh_locked()
            if record is None or record.job_id != job_id:
                record = self._read(job_id)
            if record.status != "running" or self._proc is None:
                return record
            self._cancel_at = time.monotonic()
            os.killpg(self._proc.pid, signal.SIGTERM)
            return record

    def close(self) -> None:
        """Stop any active job's process group. Registered with atexit."""
        with self._lock:
            record = self._refresh_locked()
            if record is None or record.status != "running" or self._proc is None:
                return
            self._cancel_at = time.monotonic()
            os.killpg(self._proc.pid, signal.SIGTERM)
            try:
                self._proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                os.killpg(self._proc.pid, signal.SIGKILL)
                self._proc.wait(timeout=5.0)
            self._refresh_locked()

    def log_tail(self, job_id: str, lines: int = 50) -> str:
        """The job log's last lines (bounded: logs are not the product)."""
        path = self._config.jobs_dir / f"{job_id}.log"
        if not path.exists():
            return ""
        return "\n".join(
            path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
        )


def _store_counts(store: Path) -> dict[str, object]:
    """Cell counts by task and status, read without touching the writer."""
    counts: dict[str, object] = {"total": 0, "by_task_status": {}}
    if not store.exists():
        return counts
    uri = f"{store.resolve().as_uri()}?mode=ro"
    with sqlite3.connect(uri, uri=True, timeout=30.0) as connection:
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cells'"
        ).fetchone()
        if exists is None:
            return counts
        rows = connection.execute(
            "SELECT task, status, COUNT(*) FROM cells GROUP BY task, status"
        ).fetchall()
    by_task: dict[str, dict[str, int]] = {}
    total = 0
    for task, status, count in rows:
        by_task.setdefault(str(task), {})[str(status)] = int(count)
        total += int(count)
    counts["total"] = total
    counts["by_task_status"] = by_task
    return counts


def _disk_free_gb(root: Path) -> float:
    """Free disk at the nearest existing ancestor (the root may not exist yet)."""
    path = root
    while not path.exists():
        path = path.parent
    return round(shutil.disk_usage(path).free / 1e9, 2)


def node_status(
    config: NodeConfig,
    supervisor: JobSupervisor,
    updater: UpdateCoordinator | None = None,
) -> dict[str, object]:
    """Everything a coordinator needs to direct this node, in one read.

    Under `comp server` the read also names the content (`revision`) and
    the last update (`updates`); under `node --serve` neither exists, so
    that app's contract is unchanged.
    """
    calibration: dict[str, object] | None = None
    if config.calibration_file.exists():
        calibration = json.loads(config.calibration_file.read_text(encoding="utf-8"))
    active = supervisor.active()
    status: dict[str, object] = {
        "host_id": config.host_id,
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "disk_free_gb": _disk_free_gb(config.root),
        "calibration": calibration,
        "active_job": None if active is None else active.to_dict(),
        "store": _store_counts(config.store),
    }
    if updater is not None:
        status["revision"] = updater.revision()
        status["updates"] = updater.summary()
    return status


def snapshot_store(config: NodeConfig, dest: Path) -> Path:
    """A consistent copy of the live store via SQLite's backup API."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(config.store, timeout=30.0)
    target = sqlite3.connect(dest, timeout=30.0)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    return dest


@dataclass(frozen=True, slots=True)
class MergeReport:
    """What a shard merge did: added, duplicates skipped, verdict conflicts."""

    added: int
    duplicates: int
    conflicts: int
    conflict_keys: tuple[str, ...] = ()
    defects_added: int = 0

    def to_dict(self) -> dict[str, object]:
        """The report as JSON."""
        return {**asdict(self), "conflict_keys": list(self.conflict_keys)}


def _columns(connection: sqlite3.Connection, schema: str, table: str) -> list[str]:
    return [
        str(row[1])
        for row in connection.execute(f"PRAGMA {schema}.table_info({table})")  # ruff: ignore[hardcoded-sql-expression] - schema/table are literals
    ]


def _has_table(connection: sqlite3.Connection, schema: str, table: str) -> bool:
    return (
        connection.execute(
            f"SELECT 1 FROM {schema}.sqlite_master WHERE type='table' AND name='{table}'"  # ruff: ignore[hardcoded-sql-expression] - schema alias and table are this module's literals
        ).fetchone()
        is not None
    )


def _merge_table(
    connection: sqlite3.Connection, table: str, verdict_cols: Sequence[str]
) -> tuple[int, list[str]]:
    """Insert-or-ignore one shard table; return (added, conflicting keys)."""
    shard_columns = set(_columns(connection, "sharddb", table))
    columns = [
        name for name in _columns(connection, "main", table) if name in shard_columns
    ]
    col_list = ", ".join(columns)
    conflicts: list[str] = []
    if verdict_cols:
        present = [name for name in verdict_cols if name in columns]
        where = " OR ".join(f"c.{name} IS NOT s.{name}" for name in present)
        query = (
            f"SELECT c.key FROM {table} c JOIN sharddb.{table} s ON s.key = c.key"  # ruff: ignore[hardcoded-sql-expression] - verdict columns are fixed literals
            f" WHERE {where}"
        )
        conflicts = [str(row[0]) for row in connection.execute(query)]
    cursor = connection.execute(
        f"INSERT OR IGNORE INTO {table} ({col_list}) SELECT {col_list} FROM sharddb.{table}"  # ruff: ignore[hardcoded-sql-expression] - table/columns from the store's own schema
    )
    return int(cursor.rowcount), conflicts


def merge_store(canonical: Path, shard: Path) -> MergeReport:
    """Merge a shard store into the canonical one by cell key.

    Same key, same verdict: a skipped duplicate. Same key, different
    verdict (spec/status/metrics/error/cause): a conflict — counted and
    named, never overwritten, because two hosts disagreeing about one
    declaration is a defect, not a tie to break silently.
    """
    from computronium.lab.store import Store

    canonical.parent.mkdir(parents=True, exist_ok=True)
    connection = Store(canonical).connect()
    try:
        connection.execute("ATTACH DATABASE ? AS sharddb", (str(shard.resolve()),))
        if not _has_table(connection, "sharddb", "cells"):
            msg = f"shard {shard} carries no cells table"
            raise ValueError(msg)
        total = int(
            connection.execute("SELECT COUNT(*) FROM sharddb.cells").fetchone()[0]
        )
        added, conflicts = _merge_table(
            connection,
            "cells",
            ("spec", "status", "metrics", "error", "cause"),
        )
        defects_added = 0
        if _has_table(connection, "sharddb", "defects") and _has_table(
            connection, "main", "defects"
        ):
            defects_added, _conf = _merge_table(connection, "defects", ("status",))
        connection.commit()
    finally:
        connection.close()
    return MergeReport(
        added=added,
        duplicates=total - added - len(conflicts),
        conflicts=len(conflicts),
        conflict_keys=tuple(conflicts[:20]),
        defects_added=defects_added,
    )


# -- coordinator side: client, assignment, merge-after-pull ----------------


@dataclass(frozen=True, slots=True)
class NodeTarget:
    """One node as the coordinator sees it: where, how to auth, how fast."""

    name: str
    base_url: str
    token: str
    factor: float = 1.0


def write_node_file(
    path: Path, *, name: str, base_url: str, token_file: Path | None
) -> Path:
    """Write the one-entry nodes file a coordinator reads, atomically.

    ``token_file`` is ``None`` for an open node: the entry names an empty
    token, so the client sends no credential and the open server accepts it.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    entry: dict[str, object] = {"name": name, "base_url": base_url}
    if token_file is None:
        entry["token"] = ""
    else:
        entry["token_file"] = str(token_file)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps([entry], indent=2), encoding="utf-8")
    tmp.replace(path)
    return path


def load_nodes(path: Path) -> list[NodeTarget]:
    """Read a nodes file; a ``token_file`` resolves beside the file.

    One loader for `node --coordinate` and `comp update`: a relative token
    path means "beside this file", never "relative to my shell".
    """
    targets: list[NodeTarget] = []
    for entry in json.loads(path.read_text(encoding="utf-8")):
        token_file = entry.get("token_file")
        if token_file:
            token_path = Path(str(token_file))
            token_path = (
                token_path if token_path.is_absolute() else path.parent / token_path
            )
            token = token_path.read_text(encoding="utf-8").strip()
        else:
            token = str(entry.get("token", ""))
        targets.append(
            NodeTarget(
                name=str(entry["name"]),
                base_url=str(entry["base_url"]),
                token=token,
                factor=float(entry.get("factor", 1.0)),
            )
        )
    return targets


def lan_address() -> str:
    """The address a peer can reach, without sending a packet.

    A UDP ``connect`` only selects a route: nothing leaves the host. When
    the probe cannot pick a route, the hostname's own resolution is the
    next answer, and loopback is the last (the caller warns on it).
    """
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))  # TEST-NET-1: a route, never a packet
        address = str(probe.getsockname()[0])
    except OSError:
        address = ""
    finally:
        probe.close()
    if address and not address.startswith("127."):
        return address
    try:
        resolved = socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"
    return resolved


def http_request(
    base: str,
    token: str,
    method: str,
    path: str,
    body: Mapping[str, object] | None = None,
    timeout_s: float = 30.0,
) -> bytes:
    if not base.startswith(("http://", "https://")):
        msg = f"node base URL must be http(s), got {base!r}"
        raise ValueError(msg)
    request = urllib.request.Request(  # ruff: ignore[suspicious-url-open-usage] - scheme validated above
        f"{base.rstrip('/')}{path}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:  # ruff: ignore[suspicious-url-open-usage] - scheme validated above
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        msg = f"{method} {path} on {base} -> HTTP {exc.code}: {detail}"
        raise RuntimeError(msg) from exc


def get_json(base: str, token: str, path: str) -> dict[str, object]:
    return json.loads(http_request(base, token, "GET", path).decode())  # type: ignore[no-any-return]


def post_job(base: str, token: str, spec: JobSpec) -> dict[str, object]:
    """Post one typed job to a node; returns its record."""
    body: dict[str, object] = {
        "kind": spec.kind,
        "tasks": list(spec.tasks),
        "seeds": spec.seeds,
        "workers": spec.workers,
        "threads": spec.threads,
        "epochs": spec.epochs,
        "limit": spec.limit,
        "primitive": spec.primitive,
        "axis": spec.axis,
        "device": spec.device,
        "budget_minutes": spec.budget_minutes,
        "budget_cells": spec.budget_cells,
        "timeout_s": spec.timeout_s,
    }
    return json.loads(http_request(base, token, "POST", "/v1/jobs", body).decode())  # type: ignore[no-any-return]


def get_job(base: str, token: str, job_id: str) -> dict[str, object]:
    """One job's record (with log tail) from a node."""
    return get_json(base, token, f"/v1/jobs/{job_id}")


def wait_job(
    base: str,
    token: str,
    job_id: str,
    *,
    poll_s: float = 5.0,
    timeout_s: float | None = None,
) -> dict[str, object]:
    """Poll a job to a terminal status; the timeout is the coordinator's."""
    deadline = None if timeout_s is None else time.monotonic() + timeout_s
    while True:
        record = get_job(base, token, job_id)
        if str(record.get("status")) != "running":
            return record
        if deadline is not None and time.monotonic() > deadline:
            msg = f"job {job_id} on {base} still running after {timeout_s}s"
            raise TimeoutError(msg)
        time.sleep(poll_s)


def pull_artifact(base: str, token: str, name: str, dest: Path) -> Path:
    """Download one artifact (`store`, `pilot`, `report`, `health`)."""
    data = http_request(base, token, "GET", f"/v1/artifacts/{name}", timeout_s=600.0)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return dest


def predicted_minutes(pilot_path: Path, tasks: Iterable[str]) -> dict[str, float]:
    """Per-task predicted minutes from a pilot file (fallback: 30 min/task)."""
    task_list = list(tasks)
    if not pilot_path.exists():
        return dict.fromkeys(task_list, 30.0)
    from computronium.lab import pilot

    totals: dict[str, float] = {}
    counts: dict[str, int] = {}
    for price in pilot.load(pilot_path).values():
        totals[price.task] = totals.get(price.task, 0.0) + price.walltime_s
        counts[price.task] = counts.get(price.task, 0) + 1
    fallback = (
        sorted(totals[task] / counts[task] for task in totals)[len(totals) // 2] * 100
        if totals
        else 1800.0
    ) / 60.0
    return {task: totals.get(task, fallback * 60.0) / 60.0 for task in task_list}


def assign_tasks(
    tasks: Sequence[str],
    predicted: Mapping[str, float],
    factors: Mapping[str, float],
) -> dict[str, list[str]]:
    """Greedy longest-first assignment balancing predicted minutes per host.

    A host's effective load is its assigned predicted minutes divided by
    its calibration factor, so a slow host simply takes fewer cells.
    """
    loads: dict[str, float] = dict.fromkeys(factors, 0.0)
    assignment: dict[str, list[str]] = {name: [] for name in factors}
    for task in sorted(tasks, key=lambda name: predicted.get(name, 30.0), reverse=True):
        cost = predicted.get(task, 30.0)
        name = min(factors, key=lambda n: loads[n] + cost / factors[n])
        assignment[name].append(task)
        loads[name] += cost / factors[name]
    return assignment


def coordinate(
    nodes: Sequence[NodeTarget],
    tasks: Sequence[str],
    canonical: Path,
    *,
    pilot_path: Path,
    workers: int = 3,
    threads: int = 2,
    seeds: int = 1,
    poll_s: float = 5.0,
) -> dict[str, object]:
    """Assign tasks to nodes, run them, pull shard stores and merge.

    Returns the assignment, per-node job outcomes and the merge report.
    A failed job still pulls and merges: cells that landed are rows, and
    the round resumes from the merged store's keys.
    """
    predicted = predicted_minutes(pilot_path, tasks)
    factors = {node.name: node.factor for node in nodes}
    assignment = assign_tasks(tasks, predicted, factors)
    by_name = {node.name: node for node in nodes}
    outcomes: dict[str, object] = {}
    failures: list[str] = []
    for name, node_tasks in assignment.items():
        if not node_tasks:
            continue
        node = by_name[name]
        record = post_job(
            node.base_url,
            node.token,
            JobSpec(
                kind="sweep",
                tasks=tuple(node_tasks),
                seeds=seeds,
                workers=workers,
                threads=threads,
            ),
        )
        final = wait_job(
            node.base_url, node.token, str(record["job_id"]), poll_s=poll_s
        )
        outcomes[name] = final
        if str(final.get("status")) != "done":
            failures.append(
                f"{name}: {final.get('status')} (exit {final.get('exit_code')})"
            )
    merges: dict[str, object] = {}
    for name, node_tasks in assignment.items():
        if not node_tasks:
            continue
        node = by_name[name]
        shard = canonical.parent / f"shard-{name}.sqlite3"
        pull_artifact(node.base_url, node.token, "store", shard)
        merges[name] = merge_store(canonical, shard).to_dict()
    return {
        "predicted_minutes": predicted,
        "assignment": assignment,
        "jobs": outcomes,
        "merges": merges,
        "failures": failures,
    }


# -- transport: the HTTP node ----------------------------------------------


class JobRequest(BaseModel):
    """One typed job. Unknown fields are refused by construction."""

    kind: str
    tasks: list[str] = []
    seeds: int = 1
    workers: int = 1
    threads: int = 1
    epochs: int | None = None
    limit: int | None = None
    primitive: str | None = None
    axis: str | None = None
    device: str | None = None
    budget_minutes: float | None = None
    budget_cells: int | None = None
    timeout_s: float | None = None


class UpdateRequest(BaseModel):
    """One release. The series is the mailbox text, bounded by `Release`."""

    base_tree: str
    target: str
    target_tree: str
    patches: str


def _authorize(config: NodeConfig, request: object) -> None:
    if config.noauth:
        return
    if not config.token:
        msg = "node has no token configured; refusing all control"
        raise HTTPException(status_code=503, detail=msg)
    header = request.headers.get("authorization", "")  # type: ignore[attr-defined]
    if not secrets.compare_digest(header, f"Bearer {config.token}"):
        raise HTTPException(status_code=401, detail="invalid node token")


def _update_records(
    config: NodeConfig, updater: UpdateCoordinator, request: object
) -> dict[str, object]:
    _authorize(config, request)
    return {"updates": updater.records()}


def _apply_update(
    config: NodeConfig,
    updater: UpdateCoordinator,
    request: object,
    body: UpdateRequest,
) -> dict[str, object]:
    _authorize(config, request)
    try:
        release = Release(
            base_tree=body.base_tree,
            target=body.target,
            target_tree=body.target_tree,
            patches=body.patches.encode(),
        )
        return updater.apply(release)
    except JobActiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except UpdateError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


def _start_job(
    config: NodeConfig, sup: JobSupervisor, request: object, body: JobRequest
) -> dict[str, object]:
    _authorize(config, request)
    try:
        spec = JobSpec(
            kind=body.kind,  # type: ignore[arg-type]
            tasks=tuple(body.tasks),
            seeds=body.seeds,
            workers=body.workers,
            threads=body.threads,
            epochs=body.epochs,
            limit=body.limit,
            primitive=body.primitive,
            axis=body.axis,
            device=body.device,
            budget_minutes=body.budget_minutes,
            budget_cells=body.budget_cells,
            timeout_s=body.timeout_s,
        )
        record = sup.start(spec)
    except JobActiveError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return record.to_dict()


def _job_status(
    config: NodeConfig, sup: JobSupervisor, request: object, job_id: str
) -> dict[str, object]:
    _authorize(config, request)
    try:
        record = sup.get(job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {**record.to_dict(), "log_tail": sup.log_tail(job_id)}


def _cancel_job(
    config: NodeConfig, sup: JobSupervisor, request: object, job_id: str
) -> dict[str, object]:
    _authorize(config, request)
    try:
        return sup.cancel(job_id).to_dict()
    except JobNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _calibrate(
    config: NodeConfig, sup: JobSupervisor, request: object
) -> dict[str, object]:
    _authorize(config, request)
    started = time.monotonic()
    run = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv built by build_argv, never by callers
        sup.calibrate_argv(), capture_output=True, text=True, timeout=900, check=False
    )
    seconds = round(time.monotonic() - started, 3)
    if run.returncode != 0:
        detail = (run.stdout + run.stderr)[-500:]
        raise HTTPException(status_code=502, detail=f"calibration failed: {detail}")
    result: dict[str, object] = {
        "host_id": config.host_id,
        "seconds": seconds,
        "reference": "pilot xor, 1 epoch, 1 worker, 1 thread",
    }
    config.calibration_file.parent.mkdir(parents=True, exist_ok=True)
    config.calibration_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def _artifact(config: NodeConfig, request: object, name: str) -> object:
    from starlette.background import BackgroundTask

    _authorize(config, request)
    match name:
        case "store":
            dest = config.root / "snapshots" / f"store-{int(time.time())}.sqlite3"
            snapshot_store(config, dest)
            return FileResponse(
                dest,
                media_type="application/vnd.sqlite3",
                filename="store.sqlite3",
                background=BackgroundTask(dest.unlink, missing_ok=True),
            )
        case "pilot":
            path = config.pilot
        case "report":
            path = config.report
        case "health":
            path = config.health_file
        case _:
            raise HTTPException(status_code=404, detail=f"unknown artifact {name!r}")
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"no such artifact: {name}")
    return FileResponse(path, filename=path.name)


def create_app(
    config: NodeConfig,
    supervisor: JobSupervisor | None = None,
    argv_factory: Callable[[JobSpec, NodeConfig], list[str]] = build_argv,
    updater: UpdateCoordinator | None = None,
) -> FastAPI:
    """The node's FastAPI app. One app; the update routes exist only with one."""

    sup = supervisor or JobSupervisor(config, argv_factory)
    app = FastAPI(title="Computronium Node")

    @app.get("/v1/health")
    def health(request: Request) -> dict[str, object]:
        _authorize(config, request)
        return node_status(config, sup, updater)

    if updater is not None:

        @app.get("/v1/update")
        def update_records(request: Request) -> dict[str, object]:
            return _update_records(config, updater, request)

        @app.post("/v1/update", status_code=202)
        def update(request: Request, body: UpdateRequest) -> dict[str, object]:
            return _apply_update(config, updater, request, body)

    @app.post("/v1/jobs", status_code=202)
    def post_job(request: Request, body: JobRequest) -> dict[str, object]:
        return _start_job(config, sup, request, body)

    @app.get("/v1/jobs/{job_id}")
    def get_job(request: Request, job_id: str) -> dict[str, object]:
        return _job_status(config, sup, request, job_id)

    @app.post("/v1/jobs/{job_id}/cancel")
    def cancel_job(request: Request, job_id: str) -> dict[str, object]:
        return _cancel_job(config, sup, request, job_id)

    @app.post("/v1/calibrate")
    def calibrate(request: Request) -> dict[str, object]:
        return _calibrate(config, sup, request)

    @app.get("/v1/artifacts/{name}")
    def artifact(request: Request, name: str) -> object:
        return _artifact(config, request, name)

    return app


def serve(
    config: NodeConfig,
    *,
    bind: str,
    port: int,
    update: UpdatePlan | None = None,
) -> None:
    """Run the node HTTP server until killed. One job at a time, by design.

    The bind and the port are the caller's: `node --serve` is loopback,
    `comp server` is `0.0.0.0:8765`, and `node.json` advertises the port
    the server actually bound, so neither is defaulted here.
    """
    import uvicorn

    supervisor = JobSupervisor(config)
    updater = None if update is None else UpdateCoordinator(update, supervisor)
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(config, supervisor, updater=updater),
            host=bind,
            port=port,
            log_level="info",
        )
    )

    def _stop(_signum: int, _frame: object) -> None:
        server.should_exit = True

    previous = {
        sig: signal.signal(sig, _stop) for sig in (signal.SIGTERM, signal.SIGINT)
    }
    try:
        server.run()
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        supervisor.close()
