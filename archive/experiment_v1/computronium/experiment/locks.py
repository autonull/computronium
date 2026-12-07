"""The declared locks and the tests they name (TODO121 R3, TODO122 X6).

A lock is a row's failing test: a class is declared only when its lock
resolves to a test function in a file git tracks. The register of locks is the
one source; the audit's census and the row-state gate both read it.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

__all__ = ["declared_locks", "unresolved_locks"]

if TYPE_CHECKING:
    from pathlib import Path


def declared_locks() -> tuple[str, ...]:
    """Every lock the defect and ceiling registers stamp on a row."""
    from computronium.experiment.sec_rows import CEILING_FLOOR_LOCK, DEFECT_LOCKS

    return (*(item.lock for item in DEFECT_LOCKS), CEILING_FLOOR_LOCK)


def unresolved_locks(root: Path) -> tuple[str, ...]:
    """The declared locks that name no test function in this checkout.

    The ceiling lock named a test no test carried (TODO121 R3): a lock that
    cannot be red or green is a record gap, not a closure.
    """
    dead: list[str] = []
    for lock in declared_locks():
        path, _, test = lock.partition("::")
        source = root / path
        if not source.is_file():
            dead.append(lock)
            continue
        defined = re.search(
            rf"^(?:async )?def {re.escape(test)}\(",
            source.read_text(encoding="utf-8"),
            re.M,
        )
        if defined is None:
            dead.append(lock)
    return tuple(dead)
