"""The defect queue's shape: the screen clusters and the lock that names each.

The class is the queue's key: a row the register names has a failing test, and
a row it does not is a mechanism the register files by landing one. Within a
class, the mechanism (the traceback's first line) says which symptom. One
grouping serves every reader — the defect CLI, the plan's scoreboard, and any
future one — so the shape is declared once.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable

    from computronium.experiment.evidence.reader import ScreenRow

__all__ = ["cluster_screens"]


def cluster_screens(defects: Iterable[ScreenRow]) -> list[dict[str, Any]]:
    """Group the defect rows by the class the register names, or by mechanism.

    Args:
        defects: The corpus's defective screens.

    Returns:
        One row per class, ordered by descending count: the class, its lock,
        its row count, its primitives, families and mechanisms, and how many
        of its rows carry a measured metric.
    """
    from computronium.experiment.sec_rows import defect_lock

    grouped: dict[str, list[ScreenRow]] = {}
    for row in defects:
        lock = defect_lock(str(row.task) if row.task else None, str(row.reason or ""))
        grouped.setdefault("unregistered" if lock is None else lock.name, []).append(
            row
        )
    clusters = []
    for name, rows in grouped.items():
        values = [
            float(row.screen["val_acc"])
            for row in rows
            if row.screen.get("val_acc") is not None
        ]
        lock = defect_lock(
            str(rows[0].task) if rows[0].task else None, str(rows[0].reason or "")
        )
        clusters.append({
            "defect_class": name,
            "failing_test": None if lock is None else lock.lock,
            "count": len(rows),
            "primitives": sorted({row.primitive for row in rows}),
            "families": sorted({str(row.task) for row in rows if row.task}),
            "mechanisms": sorted({str(row.reason)[:80] for row in rows if row.reason}),
            "measured": len(values),
        })
    return sorted(clusters, key=lambda cluster: -cluster["count"])
