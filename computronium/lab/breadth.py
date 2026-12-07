"""The lab's breadth: the thinnest task leads the next run.

Breadth is a gate, not a goal. The schedule comes from the store's own
coverage, never from a hand-kept tuple: a task with no rows leads, then a task
with one, and a task already measured on every level waits.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

    from computronium.lab.store import Store

__all__ = ["coverage", "thin_tasks"]


def coverage(store: Store) -> dict[str, int]:
    """The number of cells measured per task, from the store alone."""
    return dict(Counter(result.spec.task for result in store.results()))


def thin_tasks(
    store: Store, candidates: Iterable[str], limit: int | None = None
) -> list[str]:
    """Order the candidates by their coverage: an untouched task leads."""
    counts = coverage(store)
    ordered = sorted(candidates, key=lambda task: (counts.get(task, 0), task))
    return ordered[:limit] if limit is not None else ordered
