"""TODO130 V15: the next mechanism — the library names the legal moves.

The `digits` queue's 8 open arms cleared 0 or 1 of 2 seeds under
`geometry=attention`, so they need a new mechanism, not another retest of
the same box. The library (the capability freeze) is the gate: a candidate
is one axis moved to a declared value, and it is legal when no void rule
fires on it (`triage.rule_for_box`), priced before a cell is spent.

This probe reads the open defects, enumerates the freeze's declared values
per axis and prints the legal one-axis moves per open arm. It spends no
cell; the screen of a named candidate is the next run. It informed
``docs/pilot/todo130/V15.md``.

    uv run python scripts/probes/todo130_candidates.py \\
        --store results/lab/todo130/digits.sqlite3 --task digits
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from computronium.lab.capability import FREEZE_PATH
from computronium.lab.defects import open_defects
from computronium.lab.space import AXES, Box
from computronium.lab.store import Store
from computronium.lab.triage import rule_for_box


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TODO130 V15: the next mechanism")
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--task", required=True)
    return parser


def _values(primitives: dict[str, object]) -> dict[str, list[str]]:
    """The freeze's declared values per axis, from its primitive ids."""
    values: dict[str, list[str]] = {axis: [] for axis in AXES}
    for pid, spec in primitives.items():
        if isinstance(spec, dict) and spec.get("axis") in values:
            value = pid.rsplit(".", 1)[-1]
            if value not in values[str(spec["axis"])]:
                values[str(spec["axis"])].append(value)
    return {axis: sorted(found) for axis, found in values.items()}


def _legal(arm: Box, values: dict[str, list[str]]) -> list[str]:
    """The legal one-axis moves of one arm, named as ``axis=value``."""
    found = []
    for axis, levels in values.items():
        for level in levels:
            if level == getattr(arm, axis):
                continue
            candidate = arm.with_(**{axis: level})
            if rule_for_box(candidate.to_dict()) is None:
                found.append(f"{axis}={level}")
    return found


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    values = _values(json.loads(FREEZE_PATH.read_text(encoding="utf-8"))["primitives"])
    store = Store(args.store)
    defects = [
        defect for defect in open_defects(store, task=args.task) if defect.cause == "ok"
    ]
    if not defects:
        print(f"no open training defect at {args.task}")
        return 0
    counts: Counter[str] = Counter()
    for defect in defects:
        arm = Box.from_dict(defect.box)
        legal = _legal(arm, values)
        counts.update(legal)
        head = f"{defect.key[:8]} {arm.update} {arm.params_dict()}"
        print(f"## {head}")
        print(f"- legal one-axis moves: {len(legal)}")
        for axis in AXES:
            named = [move for move in legal if move.startswith(f"{axis}=")]
            if named:
                print(f"- {axis}: {', '.join(named)}")
    print(json.dumps({"arms": len(defects), "moves": sum(counts.values())}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
