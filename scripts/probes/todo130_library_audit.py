"""TODO130 V14: the library audit — every stored task and box resolves.

The stores hold cells measured over the six axes and tasks whose rulers,
bars and floors live in the capability freeze. This probe reads each
store's distinct tasks and boxes and checks both against the freeze: a
task must have a row with a bar, and every axis value of a measured box
must be a declared primitive for that axis. A gap is a defect row — the
library is the index, and a box that does not resolve is illegal at
compose, not a training defect. It informed
``docs/pilot/todo130/V14.md``.

    uv run python scripts/probes/todo130_library_audit.py \\
        --store results/lab/todo130/v1.sqlite3 --store ...
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

from computronium.lab.capability import FREEZE_PATH
from computronium.lab.space import AXES


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TODO130 V14: the library audit")
    parser.add_argument("--store", type=Path, action="append", required=True)
    return parser


def _names(primitives: dict[str, object], axis: str) -> set[str]:
    """The declared axis values for one axis, from the freeze's primitive ids.

    A row's display name is not the value a box carries: the id's last
    segment is (``primitive.geometry.feedforward`` -> ``feedforward``).
    """
    return {
        pid.rsplit(".", 1)[-1]
        for pid, spec in primitives.items()
        if isinstance(spec, dict) and spec.get("axis") == axis
    }


def _tasks(connection: sqlite3.Connection) -> set[str]:
    """Every task the store knows, from its cells and its ledger."""
    found = {task for (task,) in connection.execute("select distinct task from cells")}
    with contextlib.suppress(sqlite3.OperationalError):
        found |= {
            task for (task,) in connection.execute("select distinct task from defects")
        }
    return found


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    freeze = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
    tasks = freeze["tasks"]
    declared = {axis: _names(freeze["primitives"], axis) for axis in AXES}
    gaps = 0
    for path in args.store:
        with sqlite3.connect(path) as connection:
            stored = _tasks(connection)
            boxes = [
                json.loads(spec)["box"]
                for (spec,) in connection.execute("select distinct spec from cells")
            ]
        missing = [task for task in sorted(stored) if task not in tasks]
        no_bar = [
            task
            for task in sorted(stored)
            if task in tasks and tasks[task].get("bar") is None
        ]
        unresolved: defaultdict[tuple[str, str], int] = defaultdict(int)
        for box in boxes:
            for axis in AXES:
                value = str(box.get(axis, ""))
                if value and value not in declared[axis]:
                    unresolved[axis, value] += 1
        gaps += len(missing) + len(no_bar) + len(unresolved)
        print(f"## {path.name}: {len(boxes)} box(es), {len(stored)} task(s)")
        print(f"- tasks missing from the freeze: {missing or 'none'}")
        print(f"- tasks without a bar: {no_bar or 'none'}")
        for (axis, value), count in sorted(unresolved.items()):
            print(f"- unresolved {axis}={value} in {count} box(es)")
    print(json.dumps({"store(s)": len(args.store), "gaps": gaps}, indent=2))
    return 1 if gaps else 0


if __name__ == "__main__":
    raise SystemExit(main())
