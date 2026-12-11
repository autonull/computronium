"""Counts: what the ExperimentBatch files hold, grouped by cause.

Round 1 renders the counts report — outcome counts by status and cause,
per task, epochs run and time spent — read by scanning the files
directly. There is no index to go stale and no rebuild step.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.measure.batch import BatchSnapshot

__all__ = ["counts", "render_counts"]


def counts(snapshots: Sequence[BatchSnapshot]) -> dict[str, object]:
    """Outcome counts over every result row in the scanned files."""
    by_status: Counter[str] = Counter()
    by_cause: Counter[str] = Counter()
    by_task: dict[str, Counter[str]] = {}
    epochs_run = 0
    walltime_s = 0.0
    ok_keys: set[str] = set()
    total = 0
    for snap in snapshots:
        for row in snap.results:
            total += 1
            by_status[row.status] += 1
            if row.status != "ok":
                by_cause[row.cause or row.status] += 1
            by_task.setdefault(row.task, Counter())[row.status] += 1
            epochs_run += row.epochs_run
            walltime_s += row.walltime_s
            if row.status == "ok":
                ok_keys.add(row.key)
    return {
        "batches": len(snapshots),
        "results": total,
        "experiments_ok": len(ok_keys),
        "by_status": dict(sorted(by_status.items())),
        "by_cause": dict(sorted(by_cause.items())),
        "by_task": {
            task: dict(sorted(task_counts.items()))
            for task, task_counts in sorted(by_task.items())
        },
        "epochs_run": epochs_run,
        "walltime_s": walltime_s,
    }


def _table(title: str, rows: Sequence[tuple[str, object]]) -> list[str]:
    lines = [f"## {title}", "", "| | count |", "|---|---|"]
    lines.extend(f"| {name} | {value} |" for name, value in rows)
    return lines


def render_counts(data: dict[str, object]) -> str:
    """The counts report as markdown: state first, every failure grouped."""
    by_status = cast("dict[str, int]", data.get("by_status") or {})
    by_cause = cast("dict[str, int]", data.get("by_cause") or {})
    by_task = cast("dict[str, dict[str, int]]", data.get("by_task") or {})
    lines = [
        "# measure report (counts)",
        "",
        f"- ExperimentBatches: {data.get('batches', 0)}",
        f"- result rows: {data.get('results', 0)}",
        f"- experiments with a successful row: {data.get('experiments_ok', 0)}",
        f"- epochs run: {data.get('epochs_run', 0)}",
        f"- walltime spent: {float(cast('float', data.get('walltime_s', 0.0))):.1f} s",
        "",
    ]
    lines.extend(_table("by status", sorted(by_status.items())))
    lines.append("")
    lines.extend(_table("failures by cause", sorted(by_cause.items())))
    lines.append("")
    lines.extend(
        _table(
            "by task",
            [
                (t, ", ".join(f"{k}={v}" for k, v in sorted(c.items())))
                for t, c in sorted(by_task.items())
            ],
        )
    )
    return "\n".join(lines) + "\n"
