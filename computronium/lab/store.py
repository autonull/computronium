"""The cell store: one SQLite file, append-only, resumable by identity.

A row is a cell's declaration plus its outcome. The table's primary key is
the declaration's hash, so a rerun inserts the rows that are missing and
skips the ones that exist. No migrations, no mirror, no server.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

    from computronium.lab.cell import CellResult, CellSpec

__all__ = ["Store"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS cells (
    key        TEXT PRIMARY KEY,
    spec       TEXT NOT NULL,
    task       TEXT NOT NULL,
    status     TEXT NOT NULL,
    metrics    TEXT NOT NULL,
    param_count INTEGER NOT NULL,
    walltime_s REAL NOT NULL,
    epochs     INTEGER NOT NULL,
    error      TEXT,
    exit_code  INTEGER,
    created    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS cells_task ON cells(task);
CREATE INDEX IF NOT EXISTS cells_status ON cells(status);
"""

INSERT = """
INSERT OR REPLACE INTO cells
    (key, spec, task, status, metrics, param_count, walltime_s, epochs,
     error, exit_code, created)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


@dataclass(frozen=True, slots=True)
class Store:
    """A local cell store; open it for the length of one write or read."""

    path: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "path", Path(self.path))

    def connect(self) -> sqlite3.Connection:
        """Open the store; WAL lets the writer and a reader coexist."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=30.0)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=NORMAL")
        connection.execute("PRAGMA busy_timeout=30000")
        connection.executescript(SCHEMA)
        return connection

    def append(self, result: CellResult) -> None:
        """Write one row; the row's key is the declaration's identity."""
        from computronium.lab.cell import CellResult

        if not isinstance(result, CellResult):
            msg = f"append expects a CellResult, got {type(result).__name__}"
            raise TypeError(msg)
        with self.connect() as connection:
            connection.execute(
                INSERT,
                (
                    result.spec.key(),
                    json.dumps(result.spec.to_dict(), sort_keys=True),
                    result.spec.task,
                    result.status,
                    json.dumps(dict(result.metrics), sort_keys=True),
                    result.param_count,
                    result.walltime_s,
                    result.epochs,
                    result.error,
                    result.exit_code,
                    result.created,
                ),
            )

    def append_many(self, results: Iterable[CellResult]) -> int:
        """Write a batch in one transaction; return how many rows landed."""
        rows = list(results)
        if not rows:
            return 0
        with self.connect() as connection:
            connection.executemany(
                INSERT,
                [
                    (
                        result.spec.key(),
                        json.dumps(result.spec.to_dict(), sort_keys=True),
                        result.spec.task,
                        result.status,
                        json.dumps(dict(result.metrics), sort_keys=True),
                        result.param_count,
                        result.walltime_s,
                        result.epochs,
                        result.error,
                        result.exit_code,
                        result.created,
                    )
                    for result in rows
                ],
            )
        return len(rows)

    def has(self, spec: CellSpec) -> bool:
        """Whether this declaration already has a row."""
        return self.keys().issuperset({spec.key()})

    def keys(self) -> set[str]:
        """Every measured declaration's key."""
        with self.connect() as connection:
            return {row[0] for row in connection.execute("SELECT key FROM cells")}

    def pending(self, specs: Iterable[CellSpec]) -> list[CellSpec]:
        """The specs whose declaration is not in the store, in input order."""
        done = self.keys()
        return [spec for spec in specs if spec.key() not in done]

    def results(self, *, task: str | None = None) -> list[CellResult]:
        """Every stored row, optionally filtered to one task."""
        from computronium.lab.cell import CellResult

        query = "SELECT spec, status, metrics, param_count, walltime_s, epochs, error, exit_code, created FROM cells"
        args: tuple[str, ...] = ()
        if task is not None:
            query += " WHERE task = ?"
            args = (task,)
        query += " ORDER BY created"
        with self.connect() as connection:
            rows = connection.execute(query, args).fetchall()
        return [
            CellResult.from_dict({
                "spec": json.loads(spec),
                "status": status,
                "metrics": json.loads(metrics),
                "param_count": param_count,
                "walltime_s": walltime_s,
                "epochs": epochs,
                "error": error,
                "exit_code": exit_code,
                "created": created,
            })
            for (
                spec,
                status,
                metrics,
                param_count,
                walltime_s,
                epochs,
                error,
                exit_code,
                created,
            ) in rows
        ]
