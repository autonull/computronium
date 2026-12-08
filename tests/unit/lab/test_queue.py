"""F2 — a broken primitive becomes an open defect with its probe and lock."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

from computronium.lab.defects import open_defects
from computronium.lab.health import Health
from computronium.lab.queue import queue, record_defects
from computronium.lab.store import Store


def _row(primitive: str, task: str, kind: str, value: float | None) -> Health:
    return Health(
        axis="update",
        primitive=primitive,
        task=task,
        status="ok" if kind != "error" else "error",
        kind=kind,  # type: ignore[arg-type]
        value=value,
        bar=0.1,
        box=f"box-{primitive}-{task}",
    )


def test_a_broken_primitive_becomes_an_open_defect(tmp_path: Path) -> None:
    rows = [
        _row("cascade_synapse", "digits", "below_bar", 0.228),
        _row("cascade_synapse", "copy_task", "below_bar", 0.230),
        _row("adam", "digits", "healthy", 0.942),
        _row("adam", "copy_task", "healthy", 0.930),
    ]
    store = Store(tmp_path / "lab.sqlite3")

    opened = record_defects(store, rows)

    assert opened == 2
    defects = open_defects(store)
    assert {defect.task for defect in defects} == {"digits", "copy_task"}
    assert all("cascade_synapse" in defect.probe for defect in defects)
    assert all(
        "test_cascade_synapse_clears_its_bar" in defect.test for defect in defects
    )

    work = queue(rows, defects)
    assert [item.primitive for item in work] == ["cascade_synapse"]
    assert work[0].leverage == 2
    assert work[0].defect is not None
