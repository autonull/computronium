"""One ExperimentBatch file: a header row plus one row per result.

An ExperimentBatch declares everything before anything runs (the header,
write-once) and records attempts append-only. Every file carries exactly
two tables — ``experiment_batches`` and ``results`` — plus the search
library's own ``optuna_*`` tables in search ExperimentBatches, and refuses
results under a different code version: start a new ExperimentBatch.
"""

from __future__ import annotations

import hashlib
import json
import platform
import shutil
import sqlite3
import subprocess  # ruff: ignore[suspicious-subprocess-import] - git state is the code version
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, Self

__all__ = [
    "BatchSnapshot",
    "CodeVersionError",
    "ExperimentBatch",
    "Result",
    "code_fingerprint",
    "code_version_details",
    "current_code_version",
    "is_code_path",
    "scan_batch",
    "scan_batches",
    "stored_ok_keys",
]

SCHEMA: Final = """
CREATE TABLE IF NOT EXISTS experiment_batches (
    id          TEXT PRIMARY KEY,
    header      TEXT NOT NULL,
    version     TEXT NOT NULL,
    created     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS results (
    key         TEXT NOT NULL,
    system      TEXT NOT NULL,
    system_hash TEXT NOT NULL,
    task        TEXT NOT NULL,
    seed        INTEGER NOT NULL,
    attempt     INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL,
    cause       TEXT,
    error       TEXT,
    metric      TEXT NOT NULL,
    direction   TEXT NOT NULL,
    bar         REAL,
    metrics     TEXT NOT NULL,
    curve       TEXT NOT NULL,
    epochs_run  INTEGER NOT NULL,
    conditions  TEXT NOT NULL,
    param_count INTEGER NOT NULL,
    walltime_s  REAL NOT NULL,
    nonfinite   TEXT NOT NULL,
    heartbeat_age_s REAL,
    trial       INTEGER,
    created     TEXT NOT NULL,
    PRIMARY KEY (key, attempt)
);
CREATE UNIQUE INDEX IF NOT EXISTS results_one_ok
    ON results(key) WHERE status = 'ok';
CREATE INDEX IF NOT EXISTS results_task ON results(task);
CREATE INDEX IF NOT EXISTS results_system ON results(system_hash);
"""

#: The tables every ExperimentBatch file holds; search ExperimentBatches add
#: the search library's own ``optuna_*`` tables and no others.
TABLES: Final = frozenset({"experiment_batches", "results"})

_COLUMNS: Final = (
    "key, system, system_hash, task, seed, attempt, status, cause, error, "
    "metric, direction, bar, metrics, curve, epochs_run, conditions, "
    "param_count, walltime_s, nonfinite, heartbeat_age_s, trial, created"
)
_VALUES: Final = ", ".join("?" for _ in range(22))
INSERT: Final = f"INSERT INTO results ({_COLUMNS}) VALUES ({_VALUES})"  # ruff: ignore[hardcoded-sql-expression]

#: Paths whose change cannot change a measurement: documentation and tests.
_DOC_PREFIXES: Final = ("docs/", "tests/")
_DEP_FILES: Final = frozenset({"pyproject.toml", "uv.lock"})


class CodeVersionError(RuntimeError):
    """A result was offered to an ExperimentBatch under another code version."""


def is_code_path(path: str) -> bool:
    """Whether changing ``path`` can change a measurement.

    Documentation and test-only changes do not change the code version;
    dependency declarations do, even with no code change.
    """
    normalized = path.replace("\\", "/")
    if normalized.startswith(_DOC_PREFIXES) or normalized.endswith(".md"):
        return False
    if normalized in _DEP_FILES:
        return True
    return normalized.startswith("computronium/")


def code_fingerprint(
    *,
    commit: str,
    dirty_code: Sequence[tuple[str, str]],
    dep_digest: str,
    libraries: Mapping[str, str],
    device: str,
) -> str:
    """The code version: commit, uncommitted code, dependencies, libraries, device."""
    payload = {
        "commit": commit,
        "dirty_code": sorted([list(pair) for pair in dirty_code]),
        "dep_digest": dep_digest,
        "libraries": dict(sorted(libraries.items())),
        "device": device,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _git(root: Path, *args: str, strip: bool = True) -> str:
    git = shutil.which("git")
    if git is None:
        return ""
    try:
        result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv list, resolved git
            [git, "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return ""
    if result.returncode != 0:
        return ""
    if strip:
        return result.stdout.strip()
    return result.stdout.rstrip("\n")


def _torch_info() -> tuple[str, str]:
    try:
        import torch
    except ImportError:
        return "absent", "cpu"
    return torch.__version__, "cuda" if torch.cuda.is_available() else "cpu"


def code_version_details(root: Path | None = None) -> dict[str, object]:
    """The code version and its ingredients, for ``doctor`` and headers."""
    base = Path.cwd() if root is None else Path(root)
    commit = _git(base, "rev-parse", "HEAD") or "nogit"
    dirty: list[tuple[str, str]] = []
    for line in _git(
        base, "status", "--porcelain", "--untracked-files=all", strip=False
    ).splitlines():
        path = line[3:].strip() if len(line) > 3 else ""
        if " -> " in path:
            path = path.rsplit(" -> ", 1)[-1].strip().strip('"')
        path = path.strip('"')
        if not path or not is_code_path(path):
            continue
        target = base / path
        digest = (
            hashlib.sha256(target.read_bytes()).hexdigest()[:16]
            if target.is_file()
            else "missing"
        )
        dirty.append((path, digest))
    dep = hashlib.sha256()
    for name in sorted(_DEP_FILES):
        target = base / name
        if target.is_file():
            dep.update(target.read_bytes())
    torch_version, device = _torch_info()
    libraries = {"python": platform.python_version(), "torch": torch_version}
    version = code_fingerprint(
        commit=commit,
        dirty_code=dirty,
        dep_digest=dep.hexdigest(),
        libraries=libraries,
        device=device,
    )
    return {
        "version": version,
        "commit": commit,
        "dirty_code": [path for path, _ in dirty],
        "libraries": libraries,
        "device": device,
    }


def current_code_version(root: Path | None = None) -> str:
    """The code version a result written now would carry."""
    return str(code_version_details(root)["version"])


def _metrics_of(raw: object) -> dict[str, float]:
    if not isinstance(raw, Mapping):
        return {}
    return {str(k): float(v) for k, v in raw.items() if isinstance(v, int | float)}


@dataclass(frozen=True, slots=True)
class Result:
    """One attempt at one experiment, as one row."""

    key: str
    system: Mapping[str, object]
    system_hash: str
    task: str
    seed: int
    status: str
    metric: str = ""
    attempt: int = 0
    cause: str | None = None
    error: str | None = None
    direction: str = "maximize"
    bar: float | None = None
    metrics: Mapping[str, float] = field(default_factory=dict)
    curve: Sequence[Mapping[str, float]] = ()
    epochs_run: int = 0
    conditions: Mapping[str, object] = field(default_factory=dict)
    param_count: int = 0
    walltime_s: float = 0.0
    nonfinite: Sequence[str] = ()
    heartbeat_age_s: float | None = None
    trial: int | None = None
    created: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def score(self) -> float | None:
        """The primary metric when this attempt ran, else ``None``."""
        return self.metrics.get(self.metric) if self.status == "ok" else None

    def clears(self) -> bool:
        """Whether the primary metric clears the row's own pass mark."""
        value = self.score()
        if value is None or self.bar is None:
            return False
        return value > self.bar if self.direction == "maximize" else value < self.bar

    def to_dict(self) -> dict[str, object]:
        """Transport shape for worker processes."""
        return {
            "key": self.key,
            "system": dict(self.system),
            "system_hash": self.system_hash,
            "task": self.task,
            "seed": self.seed,
            "attempt": self.attempt,
            "status": self.status,
            "cause": self.cause,
            "error": self.error,
            "metric": self.metric,
            "direction": self.direction,
            "bar": self.bar,
            "metrics": dict(self.metrics),
            "curve": [dict(step) for step in self.curve],
            "epochs_run": self.epochs_run,
            "conditions": dict(self.conditions),
            "param_count": self.param_count,
            "walltime_s": self.walltime_s,
            "nonfinite": list(self.nonfinite),
            "heartbeat_age_s": self.heartbeat_age_s,
            "trial": self.trial,
            "created": self.created,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Result:
        """Read a row written by :meth:`to_dict` or stored in a file."""
        return cls(
            key=str(data["key"]),
            system=dict(data.get("system") or {}),  # type: ignore[arg-type]
            system_hash=str(data.get("system_hash", "")),
            task=str(data.get("task", "")),
            seed=int(data.get("seed", 0)),  # type: ignore[arg-type]
            status=str(data.get("status", "error")),
            metric=str(data.get("metric", "")),
            attempt=int(data.get("attempt", 0)),  # type: ignore[arg-type]
            cause=None if data.get("cause") is None else str(data["cause"]),
            error=None if data.get("error") is None else str(data["error"]),
            direction=str(data.get("direction", "maximize")),
            bar=None if data.get("bar") is None else float(data["bar"]),  # type: ignore[arg-type]
            metrics=_metrics_of(data.get("metrics")),
            curve=tuple(dict(step) for step in data.get("curve") or ()),  # type: ignore[union-attr]
            epochs_run=int(data.get("epochs_run", 0)),  # type: ignore[arg-type]
            conditions=dict(data.get("conditions") or {}),  # type: ignore[arg-type]
            param_count=int(data.get("param_count", 0)),  # type: ignore[arg-type]
            walltime_s=float(data.get("walltime_s", 0.0)),  # type: ignore[arg-type]
            nonfinite=tuple(str(n) for n in data.get("nonfinite") or ()),  # type: ignore[union-attr]
            heartbeat_age_s=(
                None
                if data.get("heartbeat_age_s") is None
                else float(data["heartbeat_age_s"])  # type: ignore[arg-type]
            ),
            trial=None if data.get("trial") is None else int(data["trial"]),  # type: ignore[arg-type]
            created=str(data.get("created") or datetime.now(UTC).isoformat()),
        )

    def _row(self, attempt: int) -> tuple[object, ...]:
        return (
            self.key,
            json.dumps(dict(self.system), sort_keys=True, default=str),
            self.system_hash,
            self.task,
            self.seed,
            attempt,
            self.status,
            self.cause,
            self.error,
            self.metric,
            self.direction,
            self.bar,
            json.dumps(dict(self.metrics), sort_keys=True),
            json.dumps([dict(step) for step in self.curve]),
            self.epochs_run,
            json.dumps(dict(self.conditions), sort_keys=True, default=str),
            self.param_count,
            self.walltime_s,
            json.dumps(list(self.nonfinite)),
            self.heartbeat_age_s,
            self.trial,
            self.created,
        )


def _result_from_row(row: sqlite3.Row) -> Result:
    return Result.from_dict({
        "key": row["key"],
        "system": json.loads(row["system"]),
        "system_hash": row["system_hash"],
        "task": row["task"],
        "seed": row["seed"],
        "attempt": row["attempt"],
        "status": row["status"],
        "cause": row["cause"],
        "error": row["error"],
        "metric": row["metric"],
        "direction": row["direction"],
        "bar": row["bar"],
        "metrics": json.loads(row["metrics"]),
        "curve": json.loads(row["curve"]),
        "epochs_run": row["epochs_run"],
        "conditions": json.loads(row["conditions"]),
        "param_count": row["param_count"],
        "walltime_s": row["walltime_s"],
        "nonfinite": json.loads(row["nonfinite"]),
        "heartbeat_age_s": row["heartbeat_age_s"],
        "trial": row["trial"],
        "created": row["created"],
    })


@dataclass(frozen=True, slots=True)
class BatchSnapshot:
    """One ExperimentBatch file, read whole: header, version and rows."""

    id: str
    path: Path
    header: Mapping[str, object]
    version: str
    created: str
    results: tuple[Result, ...]


class ExperimentBatch:
    """The one writer of one ExperimentBatch file.

    The header is written once at creation and never updated; result rows
    are append-only. Refusals carry one line: start a new ExperimentBatch.
    """

    def __init__(
        self, path: Path, *, header: Mapping[str, object], version: str, created: str
    ) -> None:
        self._path = Path(path)
        self._header = dict(header)
        self._version = version
        self._created = created
        self._connection: sqlite3.Connection | None = None

    @property
    def id(self) -> str:
        """The file name without extension."""
        return self._path.stem

    @property
    def path(self) -> Path:
        """The ExperimentBatch file."""
        return self._path

    @property
    def header(self) -> dict[str, object]:
        """The declared header, exactly as written at creation."""
        return dict(self._header)

    @property
    def version(self) -> str:
        """The code version every row in this file was written under."""
        return self._version

    def _connect(self) -> sqlite3.Connection:
        if self._connection is None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self._path, timeout=30.0)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=NORMAL")
            connection.execute("PRAGMA busy_timeout=30000")
            connection.executescript(SCHEMA)
            self._connection = connection
        return self._connection

    def close(self) -> None:
        """Checkpoint and close; a reopened batch resumes where rows stop."""
        if self._connection is not None:
            self._connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self._connection.close()
            self._connection = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @classmethod
    def create(
        cls, path: Path, header: Mapping[str, object], *, version: str | None = None
    ) -> ExperimentBatch:
        """Write the header row of a new ExperimentBatch file."""
        target = Path(path)
        if target.exists():
            msg = f"{target} already exists; open it to resume, or start a new ExperimentBatch"
            raise FileExistsError(msg)
        batch = cls(
            target,
            header=header,
            version=current_code_version() if version is None else version,
            created=datetime.now(UTC).isoformat(),
        )
        _validate_header(header)
        with batch._connect() as connection:
            connection.execute(
                "INSERT INTO experiment_batches (id, header, version, created) "
                "VALUES (?, ?, ?, ?)",
                (
                    batch.id,
                    json.dumps(dict(header), sort_keys=True, default=str),
                    batch._version,
                    batch._created,
                ),
            )
        return batch

    @classmethod
    def open(cls, path: Path, *, version: str | None = None) -> ExperimentBatch:
        """Open an existing ExperimentBatch for appending, under its own version."""
        target = Path(path)
        if not target.exists():
            msg = f"no ExperimentBatch at {target}; create it before writing results"
            raise FileNotFoundError(msg)
        snapshot = scan_batch(target)
        expected = current_code_version() if version is None else version
        if snapshot.version != expected:
            msg = (
                f"{target.name} was written under code version "
                f"{snapshot.version[:12]}; current code is {expected[:12]}: "
                "start a new ExperimentBatch"
            )
            raise CodeVersionError(msg)
        return cls(
            target,
            header=snapshot.header,
            version=snapshot.version,
            created=snapshot.created,
        )

    def append(self, result: Result) -> int | None:
        """Append one attempt; the attempt number written, or ``None`` when skipped.

        A second successful row for the same experiment is skipped — at
        most one successful row per experiment key — while failures may
        retry as further attempts inside this code version.
        """
        attempts = self.results(key=result.key)
        if result.status == "ok" and any(row.status == "ok" for row in attempts):
            return None
        max_results = self._header.get("max_results")
        with self._connect() as connection:
            if isinstance(max_results, int):
                count = connection.execute("SELECT COUNT(*) FROM results").fetchone()[0]
                if count >= max_results:
                    msg = (
                        f"{self.id} declared max_results={max_results} and is full: "
                        "start a new ExperimentBatch"
                    )
                    raise ValueError(msg)
            attempt = max((row.attempt for row in attempts), default=-1) + 1
            try:
                connection.execute(INSERT, result._row(attempt))
            except sqlite3.IntegrityError:
                if result.status == "ok":
                    return None
                raise
        return attempt

    def results(
        self,
        *,
        task: str | None = None,
        status: str | None = None,
        key: str | None = None,
    ) -> list[Result]:
        """Every stored row matching the filters, in write order."""
        query = f"SELECT {_COLUMNS} FROM results"  # ruff: ignore[hardcoded-sql-expression]
        clauses: list[str] = []
        args: list[object] = []
        if task is not None:
            clauses.append("task = ?")
            args.append(task)
        if status is not None:
            clauses.append("status = ?")
            args.append(status)
        if key is not None:
            clauses.append("key = ?")
            args.append(key)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY rowid"
        with self._connect() as connection:
            return [_result_from_row(row) for row in connection.execute(query, args)]

    def refused_keys(self) -> set[str]:
        """Keys with a stored refusal row; the live rule decides if it stands."""
        return {row.key for row in self.results(status="refused")}

    def ok_keys(self) -> set[str]:
        """Keys with their one successful row."""
        return {row.key for row in self.results(status="ok")}


def _validate_header(header: Mapping[str, object]) -> None:
    kind = header.get("kind")
    if kind not in {"explore", "search", "confirm"}:
        msg = f"ExperimentBatch kind must be explore, search or confirm, got {kind!r}"
        raise ValueError(msg)
    if not isinstance(header.get("max_results"), int) or header["max_results"] <= 0:  # type: ignore[operator]
        msg = "ExperimentBatch header needs a positive max_results"
        raise ValueError(msg)
    if kind == "confirm":
        _validate_confirm(header.get("confirm"))
    elif not isinstance(header.get("seeds"), list):
        msg = "an explore or search ExperimentBatch declares its top-level seeds"
        raise ValueError(msg)


def _validate_confirm(confirm: object) -> None:
    """A confirm header freezes lists, ruler, margin, alpha and systems."""
    if not isinstance(confirm, Mapping):
        msg = "a confirm ExperimentBatch freezes its confirm block before running"
        raise TypeError(msg)
    lists = confirm.get("confirm_seeds")
    flat: list[int] = []
    valid = isinstance(lists, list) and len(lists) >= 2
    if valid:
        for one in lists:  # type: ignore[union-attr]
            if (
                not isinstance(one, list)
                or not one
                or not all(isinstance(s, int) for s in one)
            ):
                valid = False
                break
            flat.extend(one)
    if not valid or len(flat) != len(set(flat)):
        msg = "a confirm ExperimentBatch declares at least two disjoint confirm_seeds lists"
        raise ValueError(msg)
    margin = confirm.get("margin")
    alpha = confirm.get("alpha")
    systems = confirm.get("systems")
    frozen = (
        isinstance(confirm.get("metric"), str)
        and confirm.get("direction") in {"maximize", "minimize"}
        and isinstance(margin, int | float)
        and margin > 0
        and isinstance(alpha, int | float)
        and 0 < alpha < 1
        and isinstance(systems, list)
        and len(systems) >= 2
    )
    if not frozen:
        msg = "a confirm ExperimentBatch freezes metric, direction, margin, alpha and ≥2 systems"
        raise ValueError(msg)


def scan_batch(path: Path) -> BatchSnapshot:
    """Read one ExperimentBatch file read-only: header, version and rows."""
    target = Path(path)
    connection = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=30.0)
    connection.row_factory = sqlite3.Row
    try:
        head = connection.execute(
            "SELECT id, header, version, created FROM experiment_batches"
        ).fetchone()
        if head is None:
            msg = f"{target.name} holds no ExperimentBatch header"
            raise ValueError(msg)
        rows = connection.execute(
            f"SELECT {_COLUMNS} FROM results ORDER BY rowid"  # ruff: ignore[hardcoded-sql-expression]
        ).fetchall()
    finally:
        connection.close()
    return BatchSnapshot(
        id=str(head["id"]),
        path=target,
        header=json.loads(head["header"]),
        version=str(head["version"]),
        created=str(head["created"]),
        results=tuple(_result_from_row(row) for row in rows),
    )


def scan_batches(target: Path) -> list[BatchSnapshot]:
    """Every ExperimentBatch file at ``target`` (a file or a directory tree).

    A directory is read recursively, so one archive root is one census
    across its dated subdirectories.
    """
    base = Path(target)
    if base.is_file():
        return [scan_batch(base)]
    if not base.is_dir():
        return []
    return [scan_batch(p) for p in sorted(base.rglob("*.sqlite3"))]


def stored_ok_keys(
    snapshots: Sequence[BatchSnapshot], version: str | None = None
) -> set[str]:
    """The measurement keys already measured ``ok``, at ``version`` if given.

    Measure reads this before enqueueing: a stored success at the same code
    version is the same experiment, so it is reused instead of re-run.
    """
    return {
        row.key
        for snap in snapshots
        if version is None or snap.version == version
        for row in snap.results
        if row.status == "ok"
    }


def tables_in(path: Path) -> set[str]:
    """The table names in one ExperimentBatch file (the two-tables lock)."""
    connection = sqlite3.connect(f"file:{Path(path)}?mode=ro", uri=True)
    try:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    finally:
        connection.close()
    return {str(row[0]) for row in rows}


def measured_times(snapshots: Iterable[BatchSnapshot], key: str) -> list[float]:
    """Successful wall times recorded for one experiment key, oldest first."""
    return [
        row.walltime_s
        for snap in snapshots
        for row in snap.results
        if row.key == key and row.status == "ok" and row.walltime_s > 0
    ]
