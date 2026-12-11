"""The lab's schedule: spend the next cycle where the store is thinnest.

An untouched task leads, a task below the runnable median follows, and a dense
task waits; the counts are the store's own census, never a hand tuple. Thin
means below the median runnable task, so the rule carries no magic count. An
untouched task is priced: the cheapest pilot leads, so the first cycle is a
gate, not a bill (measured 2026-12-10: the registry's first task is ``acrobot``
at 115 s a cell, not the cheapest).
"""

from __future__ import annotations

import math
import statistics
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from computronium.lab.store import Store

__all__ = ["REASONS", "coverage", "coverage_schedule", "declared_hours"]

#: The coverage state each scheduled task is in, most in need first.
REASONS: Final[tuple[str, str, str]] = ("untouched", "thin", "dense")


def coverage(store: Store) -> dict[str, int]:
    """The number of cells measured per task, from the store alone."""
    from collections import Counter

    return dict(Counter(result.spec.task for result in store.results()))


def coverage_schedule(
    counts: Mapping[str, int],
    available: Iterable[str],
    *,
    prices: Mapping[str, float] | None = None,
    limit: int | None = None,
) -> tuple[tuple[str, str], ...]:
    """Order the runnable tasks by the store's coverage deficit.

    Args:
        counts: Cells measured per task, from :func:`coverage`.
        available: Task ids the caller can run.
        prices: Each task's measured cell walltime; an unpriced task sorts
            after the priced ones, because a price is a gate, not a bill.
        limit: Keep at most this many tasks.

    Returns:
        ``(task, reason)`` pairs, most in need first. An untouched task leads,
        cheapest first; then the tasks below the runnable median, thinnest
        first; then the dense rest, so a covered task still runs when nothing
        thin is left.
    """
    runnable = sorted(set(available))
    thin_bar = statistics.median([counts.get(task, 0) for task in runnable] or [0])
    priced = prices or {}
    ordered = sorted(
        runnable,
        key=lambda task: (
            counts.get(task, 0) != 0,
            counts.get(task, 0) > thin_bar,
            counts.get(task, 0),
            priced.get(task, math.inf),
            task,
        ),
    )
    rows = [
        (
            task,
            REASONS[0]
            if counts.get(task, 0) == 0
            else REASONS[1]
            if counts.get(task, 0) <= thin_bar
            else REASONS[2],
        )
        for task in ordered
    ]
    return tuple(rows if limit is None else rows[:limit])


def declared_hours(store: Path, span: float) -> float:
    """The campaign's declared wall clock beside a store, else its span.

    A campaign's page is its declaration, and a second campaign adds to the
    store's: 0.1 h beside its first 1.0 h is 1.1 h, never 0.1 h (2026-12-11:
    3150 cells captioned "over 0.1 h").
    """
    import re

    path = Path(store).parent / "campaign.md"
    if path.is_file():
        match = re.search(r"(\d+(?:\.\d+)?)\s*h\b", path.read_text(encoding="utf-8"))
        if match is not None:
            return float(match.group(1))
    return span
