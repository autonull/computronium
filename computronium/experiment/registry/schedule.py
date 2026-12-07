"""The atlas's schedule: spend the next cycle where the corpus is thinnest.

The loop's declared ``DEFAULT_TASK_SCHEDULE`` is a cheap fixed walk, so breadth
comes from someone editing a tuple. Reading the atlas instead makes breadth a
consequence of the policy: an untouched task leads, a task the corpus counts
fewer measurements on outranks a dense one, and a task that fills its coverage
drops out of the front on its own.

The atlas is the corpus's own artifact (``comp coverage report --corpus``), read
as the document it writes: one reader, so the schedule and the report cannot
disagree about what is thin. Thin means below the median runnable task, so the
rule carries no magic count.
"""

from __future__ import annotations

import statistics
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Iterable

__all__ = ["REASONS", "coverage_schedule"]

#: The coverage state each scheduled task is in, most in need first.
REASONS: Final[tuple[str, str, str]] = ("untouched", "thin", "dense")


def coverage_schedule(
    atlas: dict[str, Any],
    available: Iterable[str] | None = None,
    *,
    limit: int | None = None,
) -> tuple[tuple[str, str], ...]:
    """Order the runnable tasks by the atlas's coverage deficit.

    Args:
        atlas: The ``atlas.json`` document.
        available: Task ids the caller can run; ``None`` runs the registry's.
        limit: Keep at most this many tasks.

    Returns:
        ``(task, reason)`` pairs, most in need first. An untouched task leads;
        then the tasks below the runnable median, thinnest first; then the
        dense rest, so a covered task still runs when nothing thin is left.
    """
    from computronium.experiment.registry.task_registry import TaskRegistry

    counts: dict[str, int] = dict(atlas.get("tasks") or {})
    untouched: set[str] = set(atlas.get("untouched_tasks") or ())
    runnable = sorted(
        set(available)
        if available is not None
        else {spec.name for spec in TaskRegistry()}
    )
    thin_bar = statistics.median([counts.get(task, 0) for task in runnable] or [0])
    ordered = sorted(
        runnable,
        key=lambda task: (
            task not in untouched,
            counts.get(task, 0) > thin_bar,
            counts.get(task, 0),
            task,
        ),
    )
    rows = [
        (
            task,
            REASONS[0]
            if task in untouched
            else REASONS[1]
            if counts.get(task, 0) <= thin_bar
            else REASONS[2],
        )
        for task in ordered
    ]
    return tuple(rows if limit is None else rows[:limit])
