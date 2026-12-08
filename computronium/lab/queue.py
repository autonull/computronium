"""The ranked work list: what the health matrix says to fix, by leverage.

A health row is a measurement; the queue turns it into work. Leverage is the
number of measured cells a fix unblocks, so a primitive broken on three tasks
outranks one broken on one, and a primitive that is broken everywhere is a
defect with a probe and a test, not a sentence in a TODO.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.lab.defects import Defect
    from computronium.lab.health import Health
    from computronium.lab.store import Store

__all__ = ["Work", "queue", "record_defects", "render"]

#: The kinds that name a mechanism, in the words the queue prints.
MECHANISM = {
    "below_bar": "does not train above the midpoint of the bar and the control",
    "illegal": "the ontology refuses this box as declared",
    "error": "raised inside the cell",
    "timeout": "over its watchdog at the task's learning floor",
    "crash": "the worker died",
}


@dataclass(frozen=True, slots=True)
class Work:
    """One primitive to fix: the tasks it blocks, its probe and its lock."""

    axis: str
    primitive: str
    tasks: tuple[str, ...]
    kinds: tuple[str, ...]
    leverage: int
    mechanism: str
    probe: str
    test: str
    defect: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "axis": self.axis,
            "primitive": self.primitive,
            "tasks": list(self.tasks),
            "kinds": list(self.kinds),
            "leverage": self.leverage,
            "mechanism": self.mechanism,
            "probe": self.probe,
            "test": self.test,
            "defect": self.defect,
        }


def _probe(axis: str, tasks: Sequence[str], primitive: str) -> str:
    return (
        f"uv run comp health --axis {axis} --tasks {','.join(tasks)} "
        f"--primitive {primitive} --refresh --seeds 5"
    )


def _test(primitive: str) -> str:
    return f"tests/unit/lab/test_health.py::test_{primitive}_clears_its_bar"


def queue(rows: Sequence[Health], defects: Sequence[Defect] = ()) -> list[Work]:
    """Rank the broken primitives by how many measured cells a fix unblocks.

    A primitive that is broken on some tasks but healthy on another is not a
    primitive defect: it is task-dependence, and the patterns table is where
    that belongs. Only a primitive broken on every task it was measured on
    enters the queue, and an instrument row is not a measurement: the machine
    refused that task, the primitive was never placed (TODO128 R0).
    """
    grouped: dict[tuple[str, str], list[Health]] = {}
    for row in rows:
        if row.is_work:
            grouped.setdefault((row.axis, row.primitive), []).append(row)
    work: list[Work] = []
    for (axis, primitive), broken in grouped.items():
        tasks = tuple(sorted({row.task for row in broken}))
        measured = {
            row.task
            for row in rows
            if (row.axis, row.primitive) == (axis, primitive)
            and row.kind != "instrument"
        }
        if measured != set(tasks):
            continue
        kinds = tuple(sorted({row.kind for row in broken}))
        work.append(
            Work(
                axis=axis,
                primitive=primitive,
                tasks=tasks,
                kinds=kinds,
                leverage=len(broken),
                mechanism="; ".join(MECHANISM.get(kind, kind) for kind in kinds),
                probe=_probe(axis, tasks, primitive),
                test=_test(primitive),
            )
        )
    known = {
        (
            defect.task,
            (
                defect.box if isinstance(defect.box, dict) else json.loads(defect.box)
            ).get("axis"),
            (
                defect.box if isinstance(defect.box, dict) else json.loads(defect.box)
            ).get("primitive"),
        ): defect.key
        for defect in defects
    }
    work.sort(key=lambda item: (-item.leverage, item.axis, item.primitive))
    return [
        Work(
            axis=item.axis,
            primitive=item.primitive,
            tasks=item.tasks,
            kinds=item.kinds,
            leverage=item.leverage,
            mechanism=item.mechanism,
            probe=item.probe,
            test=item.test,
            defect=next(
                (
                    known[task, item.axis, item.primitive]
                    for task in item.tasks
                    if (task, item.axis, item.primitive) in known
                ),
                None,
            ),
        )
        for item in work
    ]


def record_defects(store: Store, rows: Sequence[Health]) -> int:
    """Open a defect for every primitive the matrix reports broken everywhere.

    The defect carries the three things that make it a claim: the mechanism in
    words, the command that probes it, and the test that must exist. The box
    is the row's own box, so a green re-run of that box resolves it.
    """
    from computronium.lab.defects import Defect, open_defects, record

    existing = {(defect.task, defect.key) for defect in open_defects(store)}
    opened = 0
    for item in queue(rows):
        for task in item.tasks:
            row = next(
                row
                for row in rows
                if (row.axis, row.primitive, row.task)
                == (item.axis, item.primitive, task)
            )
            key = record(
                store,
                Defect(
                    task=task,
                    box={
                        "box": row.box,
                        "axis": item.axis,
                        "primitive": item.primitive,
                    },
                    cause=row.kind,
                    mechanism=MECHANISM.get(row.kind, row.kind),
                    probe=item.probe,
                    test=item.test,
                ),
            )
            opened += int((task, key) not in existing)
    return opened


def render(work: Sequence[Work]) -> str:
    """The queue, ranked, with the probe and the lock for each entry."""
    lines = [
        "# Work queue",
        "",
        "- ranked by leverage: the measured cells a fix unblocks",
        "- a primitive broken on one task but healthy on another is task-dependence,"
        " not a defect",
        "",
        "| rank | axis | primitive | tasks | leverage | kind | probe | test |",
        "|---:|---|---|---|---:|---|---|---|",
    ]
    for index, item in enumerate(work, start=1):
        lines.append(
            f"| {index} | {item.axis} | {item.primitive} | {', '.join(item.tasks)} | "
            f"{item.leverage} | {', '.join(item.kinds)} | `{item.probe}` | "
            f"`{item.test}` |"
        )
    if not work:
        lines.append("| — | — | (none) | — | 0 | — | — | — |")
    return "\n".join(lines) + "\n"


def dump(work: Sequence[Work]) -> str:
    """The queue as JSON, for a script that claims the first entry."""
    return json.dumps([item.to_dict() for item in work], indent=2)
