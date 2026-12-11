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
    from collections.abc import Callable, Mapping, Sequence

    from computronium.lab.cell import CellResult
    from computronium.lab.space import Box
    from computronium.lab.store import Store

__all__ = [
    "Defect",
    "all_defects",
    "law_arms",
    "law_fix",
    "measured",
    "open_defects",
    "quarantine",
    "record",
    "reopen",
    "resolve",
    "resolve_box",
    "rule_moved",
    "rule_of",
]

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
    #: The repository test that holds the row; empty when the store judges it.
    test: str = ""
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


def all_defects(store: Store, task: str | None = None) -> list[Defect]:
    """Every defect, both open and resolved, newest first."""
    return _defects(store, task, status=None)


def open_defects(store: Store, task: str | None = None) -> list[Defect]:
    """Every open defect, newest first, optionally for one task."""
    return _defects(store, task, status="open")


def _defects(store: Store, task: str | None, *, status: str | None) -> list[Defect]:
    """Read the ledger's rows; the status filter is the caller's one rule."""
    query = (
        "SELECT key, task, box, cause, mechanism, probe, test, status, "
        "created, resolved, evidence FROM defects"
    )
    clauses: list[str] = []
    args: list[str] = []
    if status is not None:
        clauses.append("status = ?")
        args.append(status)
    if task is not None:
        clauses.append("task = ?")
        args.append(task)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY created DESC"
    with store.connect() as connection:
        connection.executescript(TABLE)
        rows = connection.execute(query, tuple(args)).fetchall()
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


def _passes(defect: Defect, retests: Sequence[CellResult]) -> bool:
    """Whether the retest moved the defect's cause, on every seed.

    A failed row's fix is a row that runs. A below-bar row's fix is a row
    that clears its own bar: a re-measure at the bar is the same defect
    (measured 2026-12-09: the V4 lane closed a 0.6316 retest against its
    own 0.6316 bar, so three "green retests" were two). Every seed must
    move: one cleared seed beside two at the bar is not the box's fix.
    """
    if not retests:
        return False
    for retest in retests:
        if retest.status != "ok":
            return False
        if defect.cause == "ok" and not retest.clears():
            return False
    return True


def reopen(store: Store, key: str, reason: str) -> bool:
    """Reopen a resolved defect whose evidence did not move the cell.

    A defect closed by an unmoved retest is a false close: the ledger
    shrinks while the law is unchanged, which reads as progress. The audit
    reopens it with the reason, so the count is honest and the fix lane
    sees it again (measured 2026-12-09: 2 of V4's 3 closes sat at the bar).
    """
    with store.connect() as connection:
        connection.executescript(TABLE)
        changed = connection.execute(
            "UPDATE defects SET status = 'open', resolved = NULL, evidence = ? "
            "WHERE key = ? AND status = 'resolved'",
            (f"reopened: {reason}", key),
        ).rowcount
    return bool(changed)


def measured(defect: Defect) -> bool:
    """Whether the row is a measurement, so the store is its lock.

    A row the law ran (``cause == "ok"``) is a measurement: its condition
    is the box's latest cell against its own bar, and the store answers it.
    A row the law never ran (a refusal, a crash, an instrument) is held only
    by a repository test (``fix.quarantine``, ``fix.run``'s lock).
    """
    return defect.cause == "ok"


def _training(defect: Defect) -> bool:
    """Whether a training retest can close the defect.

    A rule's refusal is not a failed measurement: the law never ran, so a
    green row can never prove it fixed and only the rule's fresh refusal
    closes it (`quarantine`). A training retest closes a training row and
    nothing else (V11).
    """
    return rule_of(defect) is None


def resolve_box(
    store: Store,
    task: str,
    box: dict[str, object],
    *,
    test_passed: bool,
    retests: Sequence[CellResult],
) -> int:
    """Close every open defect for one box after a passing retest.

    A fix closes only when both its lock passes and a fresh rerun of the box
    moves the cause on every seed: a green row before the fix is the failure
    the defect names, and a below-bar row at the bar is the same defect. The
    first retest is the evidence row; a failed or unmoved retest closes
    nothing.
    """
    if not test_passed or not retests:
        return 0
    return _close(
        store,
        task,
        box,
        lambda defect: _training(defect) and _passes(defect, retests),
        retests[0],
    )


def law_arms(
    defects: Sequence[Defect], moves: Mapping[str, str], reference: Box
) -> dict[str, tuple[Box, list[Defect]]]:
    """The open arms, grouped by the moved box their mechanism retests.

    The move starts from the task's declared best point (``reference``),
    never from the arm's own box: a knob belongs to the primitive that
    declares it (``space.arm``), so an arm whose only declared move is
    ``update`` carries the moved rule's own step, not the ladder point's
    stale draw. Measured 2026-12-10 at `breast_cancer`: moving from the
    arm's box (noise 0.640, init 0.004, feedback 0.122) left five arms at
    the bar on all five seeds; the declared point read 0.9474-0.9649 at
    the same seeds.

    An empty ``moves`` is the declared point itself: the reference is the
    one moved box, and every arm away from it is one mechanism's question.
    An arm already at the declared levels has no law move, so it is not a
    job here: its fix is its ladder's, not the law's.
    """
    from computronium.lab.space import Box, arm

    arms: dict[str, tuple[Box, list[Defect]]] = {}
    for defect in defects:
        original = Box.from_dict(defect.box)
        moved = reference
        for axis, value in moves.items():
            if getattr(moved, axis) != value:
                moved = arm(moved, axis, value)
        if moved != original:
            arms.setdefault(moved.key(), (moved, []))[1].append(defect)
    return arms


def law_fix(
    store: Store,
    task: str,
    boxes: Sequence[dict[str, object]],
    *,
    moved: Box,
    retests: Sequence[CellResult],
) -> int:
    """Close every below-bar arm a moved law explains.

    The arm's ladder already ran, so a retune of its own box returns the same
    below-bar score and `_passes` refuses it: the ledger would be a circle.
    The fix is the law: the arm's box moved on one or more declared axes
    (V6's ``geometry=attention``; W5's crossing), retested on every seed at
    the moved box, so the closure names the moved row as its evidence and the
    arm's own bar decides. Two originals that move to the same box are one
    arm and one evidence row: both close, or neither does.

    Args:
        store: The ledger.
        task: The arms' task.
        boxes: The arms' original boxes, as the defects record them.
        moved: The box after the declared mechanism; a knob is not a law.
        retests: The rows measured at the moved box, one per seed.

    Returns:
        The number of defects the moved law closed.
    """
    from computronium.lab.space import Box

    if not retests:
        return 0
    if any(retest.spec.box != moved for retest in retests):
        return 0
    closed = 0
    for box in boxes:
        if Box.from_dict(box) == moved:
            continue
        closed += _close(
            store,
            task,
            box,
            lambda defect: _training(defect) and _passes(defect, retests),
            retests[0],
        )
    return closed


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
    names the same rule. The rule is the defect's own: its message's name,
    else the rule its box breaks, so a row recorded before the composer
    named its rule still closes on that rule's fresh refusal.
    """
    from computronium.lab.triage import rule_for_row

    if not test_passed or refusal is None:
        return 0
    if rule_for_row(refusal) != mechanism:
        return 0
    return _close(
        store, task, box, lambda defect: mechanism == rule_of(defect), refusal
    )


def rule_moved(store: Store, defect: Defect, rows: Sequence[CellResult]) -> int:
    """Close an illegal box whose rule moved: a fresh green row is its close.

    The composer stopped refusing the pairing, so the box trains now and the
    defect's mechanism no longer holds. A quarantine cannot close it (a green
    row is not a refusal) and a training retest is not this row's fix, so the
    fresh row resolves it (2026-12-11: six illegal rows stayed open on `ok`
    retests, one per defect).
    """
    if rule_of(defect) is None:
        return 0
    fresh = [
        row for row in rows if row.status == "ok" and row.created >= defect.created
    ]
    if not fresh:
        return 0
    last = max(fresh, key=lambda row: row.created)
    return int(resolve(store, defect.key, last.spec.key()))


def rule_of(defect: Defect) -> str | None:
    """The rule a defect breaks: its message's name, else its box's.

    A row recorded before the composer named its rule carries a value
    message as its mechanism; the box is the same box, so the registry
    still answers which rule it breaks (V11).
    """
    from computronium.lab.triage import rule_for_box, rule_named

    return rule_named(defect.mechanism) or rule_for_box(defect.box, defect.task)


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
