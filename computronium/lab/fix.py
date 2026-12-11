"""The fix lane: one defect's failing lock, its probe, and the cell that moves.

A fix is one named mechanism, one failing test and one cell whose value
moves. The lane runs the defect's own lock first: a lock that already passes
proves nothing about the mechanism, so the lane refuses before it spends a
cell. It then runs the defect's probe, re-reads the cell, and runs the lock
again. The defect closes only when the lock failed before, passes after, and
the cell's value moved; the resolve row carries both values.
"""

from __future__ import annotations

import shlex
import subprocess  # ruff: ignore[suspicious-subprocess-import] - the lane runs the defect's own probe and lock
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from computronium.lab.cell import CellResult
    from computronium.lab.defects import Defect
    from computronium.lab.store import Store

__all__ = [
    "Fix",
    "cell",
    "lock",
    "probe",
    "quarantine",
    "row",
    "run",
    "verdict",
]


@dataclass(frozen=True, slots=True)
class Fix:
    """What one fix attempt found: its lock before, its probe, its lock after."""

    defect: str
    before: str
    after: str
    moved: bool
    closed: bool
    reason: str

    def to_rows(self) -> str:
        return "\n".join([
            f"fix: defect {self.defect}",
            f"  lock before: {self.before.splitlines()[-1] if self.before else 'no output'}",
            f"  lock after:  {self.after.splitlines()[-1] if self.after else 'no output'}",
            f"  cell: {self.reason}",
            f"  closed: {'yes' if self.closed else 'no'}",
        ])


def lock(test: str) -> tuple[bool, str]:
    """Run one declared lock; a lock that cannot run is not a failing test."""
    if not test:
        return False, "no lock is named; a measured row's lock is the store"
    try:
        result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv list, the declared lock node
            [sys.executable, "-m", "pytest", test, "-q"],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"the lock did not run: {exc}"
    tail = (result.stdout + result.stderr).strip().splitlines()
    return result.returncode == 0, "\n".join(tail[-5:])


def probe(command: str) -> tuple[bool, str]:
    """Run the defect's own probe; a malformed probe is a refusal, not a crash."""
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        return False, f"the probe is not a command: {exc}"
    if not argv:
        return False, "the probe is empty"
    try:
        result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the probe is the declared command
            argv,
            capture_output=True,
            text=True,
            timeout=3600,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"the probe did not run: {exc}"
    tail = (result.stdout + result.stderr).strip().splitlines()
    return result.returncode == 0, "\n".join(tail[-5:])


def quarantine(
    defect: Defect,
    store: Store,
    *,
    rule: str,
    lock_runner: Callable[[str], tuple[bool, str]] | None = None,
    retest: Callable[[], CellResult | None],
) -> Fix:
    """Close an illegal box on its fresh refusal, not on a green row.

    A rule's refusal is not a failed measurement: the law never ran, so a
    training retest can never pass and only the same rule's fresh refusal
    closes it (`defects.quarantine`). The lock is the quarantine's own, not
    the row's: a row recorded before the composer named its rule carries a
    generated path no test answers (`round.ledger_work`). A lock that does
    not pass names a mechanism the test does not hold.

    A rule that moved is the other close: the retest trains, so the fresh
    green row resolves the defect, and a quarantine would hold it open
    forever (2026-12-11: six rows kept on `ok` retests).
    """
    from computronium.lab.defects import quarantine as close
    from computronium.lab.defects import rule_moved
    from computronium.lab.triage import QUARANTINE_LOCK, rule_for_row

    ok, before = (lock_runner or lock)(QUARANTINE_LOCK)
    if not ok:
        return Fix(
            defect=defect.key,
            before=before,
            after=before,
            moved=False,
            closed=False,
            reason="the quarantine lock failed; the rule is not the test's",
        )
    refusal = retest()
    if refusal is None:
        return Fix(
            defect=defect.key,
            before=before,
            after=before,
            moved=False,
            closed=False,
            reason=f"no fresh refusal names {rule}",
        )
    if rule_for_row(refusal) != rule:
        # The rule moved: the box trains now, so the fresh green row is the
        # close. A refusal that no longer refuses would hold its defect open
        # forever (2026-12-11: six rows stayed open on `ok` retests).
        trains = refusal.status == "ok"
        closed = bool(rule_moved(store, defect, [refusal]))
        return Fix(
            defect=defect.key,
            before=before,
            after=before,
            moved=trains,
            closed=closed,
            reason=(
                f"{rule} no longer refuses: the box trains ({refusal.spec.box.key()})"
                if trains
                else f"{rule}: the retest neither refuses nor trains ({refusal.status})"
            ),
        )
    closed = (
        close(
            store,
            defect.task,
            defect.box,
            mechanism=rule,
            test_passed=True,
            refusal=refusal,
        )
        > 0
    )
    return Fix(
        defect=defect.key,
        before=before,
        after=before,
        moved=refusal is not None,
        closed=closed,
        reason=f"{rule}: the box refused again ({refusal.spec.box.key()})",
    )


def row(store: Store, defect: Defect) -> CellResult | None:
    """The defect's box as the store last read it, or ``None``."""
    from computronium.lab.space import Box

    key = Box.from_dict(defect.box).key()
    along = [
        item for item in store.results(task=defect.task) if item.spec.box.key() == key
    ]
    return along[-1] if along else None


def verdict(store: Store, defect: Defect) -> tuple[bool, str]:
    """The store's own lock: the defect's box as the store last read it.

    A measured row's condition is the cell the store holds, so the store is
    its lock: the box's latest row clears its own bar or the defect stands.
    A test file belongs to a refusal or a crash, not to a measurement — the
    classifier's unit test passes for every box, so it can never hold one
    (measured 2026-12-10: ``comp fix`` refused 81 open rows on
    ``1 passed in 8.66 s``).
    """
    from computronium.lab.report import ruler_for
    from computronium.lab.space import Box

    rows = store.results(task=defect.task)
    key = Box.from_dict(defect.box).key()
    last = row(store, defect)
    if last is None:
        return False, f"the store holds no cell for `{key}`"
    ruler = last.ruler or ruler_for(rows, defect.task, None)
    value = last.score(ruler)
    read = "no score" if value is None else f"{ruler}={value:.4f}"
    bar = "no bar" if last.bar is None else f"bar {last.bar:.4f}"
    return last.clears(), f"`{key}` {last.status}: {read} vs {bar}"


def cell(store: Store, defect: Defect) -> tuple[float | None, str]:
    """The defect's box as the store last read it: its score and its row."""
    from computronium.lab.report import ruler_for

    last = row(store, defect)
    if last is None:
        return None, "no cell"
    rows = store.results(task=defect.task)
    value = last.score(ruler_for(rows, defect.task, None))
    return value, f"{last.status} at {last.spec.epochs} epoch(s)"


def run(
    defect: Defect,
    store: Store,
    *,
    lock_runner: Callable[[str], tuple[bool, str]] | None = None,
    probe_runner: Callable[[str], tuple[bool, str]] | None = None,
) -> Fix:
    """Try one defect's fix: a failing lock, its probe, a passing retest.

    A green lock before the probe is not a fix: the test never failed, so
    nothing names the mechanism. A measured row's lock is the store's own
    query (``verdict``), so the lane needs no test file for it. A cell that
    does not move is not a fix either, even when both locks pass (V9's
    retune closed a below-bar arm on an unmoved cell). Only a lock that
    failed then passed, beside a moved cell, closes the defect, and the
    resolve row carries both values.
    """
    from computronium.lab.defects import measured

    run_lock = lock_runner or (
        (lambda _test: verdict(store, defect)) if measured(defect) else lock
    )
    before_ok, before = run_lock(defect.test)
    if before_ok:
        return Fix(
            defect=defect.key,
            before=before,
            after=before,
            moved=False,
            closed=False,
            reason="the lock passes before the fix; a fix needs a failing test",
        )
    start, start_row = cell(store, defect)
    measured, probe_detail = (probe_runner or probe)(defect.probe)
    if not measured:
        tail = probe_detail.splitlines()[-1] if probe_detail else "no output"
        return Fix(
            defect=defect.key,
            before=before,
            after=before,
            moved=False,
            closed=False,
            reason=f"the probe did not run: {tail}",
        )
    end, end_row = cell(store, defect)
    after_ok, after = run_lock(defect.test)
    moved = (start, start_row) != (end, end_row)
    reason = f"{_value(start, start_row)} -> {_value(end, end_row)}"
    if not (after_ok and moved):
        return Fix(
            defect=defect.key,
            before=before,
            after=after,
            moved=moved,
            closed=False,
            reason=(
                f"{reason}; the store still reads below its bar"
                if not after_ok
                else f"{reason}; the cell did not move, so no fix is claimed"
            ),
        )
    from computronium.lab.defects import resolve

    resolve(
        store,
        defect.key,
        f"lock {defect.test or 'the store'} failed then passed; cell {reason}",
    )
    return Fix(
        defect=defect.key,
        before=before,
        after=after,
        moved=True,
        closed=True,
        reason=reason,
    )


def _value(score: float | None, row: str) -> str:
    return row if score is None else f"{row}={score:.4f}"
