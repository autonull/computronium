"""The defect ledger: a named mechanism, a probe and the test that holds it.

A defect is a claim about the system, so it carries the three things that
make it one: the mechanism by name, the command that probes it, and the test
that fails until it is fixed. The flywheel closes when a re-run of the same
box is green and the defect names the evidence row that resolved it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Callable

    from computronium.lab.cell import CellResult
    from computronium.lab.store import Store

__all__ = ["Defect", "open_defects", "quarantine", "record", "resolve", "resolve_box"]

TABLE = """
CREATE TABLE IF NOT EXISTS defects (
    key       TEXT PRIMARY KEY,
    task      TEXT NOT NULL,
    box       TEXT NOT NULL,
    cause     TEXT NOT NULL,
    mechanism TEXT NOT NULL,
    probe     TEXT NOT NULL,
    test      TEXT NOT NULL,
    status    TEXT NOT NULL,
    created   TEXT NOT NULL,
    resolved  TEXT,
    evidence  TEXT
);
CREATE INDEX IF NOT EXISTS defects_status ON defects(status);
"""


@dataclass(frozen=True, slots=True)
class Defect:
    """One named mechanism, its probe, its failing test and its state."""

    task: str
    box: dict[str, object]
    cause: str
    mechanism: str
    probe: str
    test: str
    status: Literal["open", "resolved"] = "open"
    created: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    resolved: str | None = None
    evidence: str | None = None

    @property
    def key(self) -> str:
        payload = json.dumps(
            [self.task, self.box, self.cause, self.mechanism],
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode()).hexdigest()[:20]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def record(store: Store, defect: Defect) -> str:
    """Write a defect once; a re-record keeps its state and its evidence."""
    if defect.status != "open":
        msg = f"a new defect starts open, got {defect.status!r}"
        raise ValueError(msg)
    with store.connect() as connection:
        connection.executescript(TABLE)
        connection.execute(
            "INSERT OR IGNORE INTO defects "
            "(key, task, box, cause, mechanism, probe, test, status, created, "
            "resolved, evidence) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                defect.key,
                defect.task,
                json.dumps(defect.box, sort_keys=True),
                defect.cause,
                defect.mechanism,
                defect.probe,
                defect.test,
                defect.status,
                defect.created,
                defect.resolved,
                defect.evidence,
            ),
        )
    return defect.key


def open_defects(store: Store, task: str | None = None) -> list[Defect]:
    """Every open defect, newest first, optionally for one task."""
    query = (
        "SELECT key, task, box, cause, mechanism, probe, test, status, "
        "created, resolved, evidence FROM defects WHERE status = 'open'"
    )
    args: tuple[str, ...] = ()
    if task is not None:
        query += " AND task = ?"
        args = (task,)
    query += " ORDER BY created DESC"
    with store.connect() as connection:
        connection.executescript(TABLE)
        rows = connection.execute(query, args).fetchall()
    return [
        Defect(
            task=row[1],
            box=json.loads(row[2]),
            cause=row[3],
            mechanism=row[4],
            probe=row[5],
            test=row[6],
            status=row[7],
            created=row[8],
            resolved=row[9],
            evidence=row[10],
        )
        for row in rows
    ]


def resolve(store: Store, key: str, evidence: str) -> bool:
    """Close a defect with the evidence row that proves the fix."""
    with store.connect() as connection:
        connection.executescript(TABLE)
        changed = connection.execute(
            "UPDATE defects SET status = 'resolved', resolved = ?, evidence = ? "
            "WHERE key = ? AND status = 'open'",
            (datetime.now(UTC).isoformat(), evidence, key),
        ).rowcount
    return bool(changed)


def resolve_box(
    store: Store,
    task: str,
    box: dict[str, object],
    *,
    test_passed: bool,
    retest: CellResult | None,
) -> int:
    """Close every open defect for one box after a passing retest.

    A fix closes only when both its lock passes and a fresh rerun of the box
    is green: a green row before the fix is the failure the defect names, and
    a passing lock without a retest is a claim about the fix, not evidence.
    The retest is the evidence row; a failed retest closes nothing.
    """
    if not test_passed or retest is None or retest.status != "ok":
        return 0
    return _close(store, task, box, lambda _defect: True, retest)


def quarantine(
    store: Store,
    task: str,
    box: dict[str, object],
    *,
    mechanism: str,
    test_passed: bool,
    refusal: CellResult | None,
) -> int:
    """Quarantine an illegal box: close its defect on the rule's refusal.

    An illegal box can never produce a green row, so a training retest
    would hold its defect open forever. The retest is the refusal itself:
    the quarantine closes only when its lock passes and the fresh refusal
    names the same rule. The rule is the defect's mechanism, so the defect's
    cause stays the row's status: one home decides the action.
    """
    if not test_passed or refusal is None:
        return 0
    if (refusal.error or "").partition(":")[0].strip() != mechanism:
        return 0
    return _close(
        store, task, box, lambda defect: defect.mechanism == mechanism, refusal
    )


def _close(
    store: Store,
    task: str,
    box: dict[str, object],
    matches: Callable[[Defect], bool],
    evidence: CellResult,
) -> int:
    """Close each open defect this box explains with its evidence row."""
    key = evidence.spec.key()
    closed = 0
    for defect in open_defects(store, task=task):
        if defect.box != box or not matches(defect):
            continue
        closed += int(resolve(store, defect.key, key))
    return closed
