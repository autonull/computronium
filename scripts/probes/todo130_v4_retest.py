"""TODO130 V4: the first repair — the defect, its quarantine and its retest.

The store's defect ledger is the judge's own classification of the cells:
an illegal box (a structural void the freeze refuses at compose) is a
quarantine, not a training defect. This probe re-measures the first open
illegal box, requires the fresh refusal to name the same rule, and closes
the defect only then. It informed ``docs/pilot/todo130/V4.md``.

Run::

    uv run python scripts/probes/todo130_v4_retest.py \\
        --store results/lab/todo130/v1.sqlite3 --task breast_cancer
"""

from __future__ import annotations

import argparse
from pathlib import Path

from computronium.lab.cell import CellSpec
from computronium.lab.defects import open_defects, quarantine
from computronium.lab.space import Box
from computronium.lab.store import Store
from computronium.lab.triage import rule_named

__all__ = ["main"]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TODO130 V4: the first repair")
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--task", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    from computronium.lab.cli import _per_box_specs, _run
    from computronium.lab.config import LabConfig

    store = Store(args.store)
    open_now = [
        d for d in open_defects(store, task=args.task) if rule_named(d.mechanism)
    ]
    if not open_now:
        print("no open illegal defect: nothing to quarantine")
        return 1
    defect = open_now[0]
    box = Box.from_dict(defect.box)
    spec = CellSpec(box=box, task=defect.task, seed=0, epochs=10)
    print(f"- defect: `{defect.key}` {defect.cause} {defect.mechanism}")
    print(f"- lock: `{defect.test}`")
    config = LabConfig(task=defect.task, store=args.store, workers=1, threads=1)
    rows = _run(
        config,
        store,
        _per_box_specs(config, [box], (spec.seed,), epochs=spec.epochs),
        refresh=True,
    )
    refusal = next(
        (row for row in rows if (row.error or "").startswith(defect.mechanism)),
        None,
    )
    print(
        f"- retest: {len(rows)} row(s); "
        + (
            "the refusal names the rule"
            if refusal is not None
            else "no refusal named the rule"
        )
    )
    closed = quarantine(
        store,
        defect.task,
        defect.box,
        mechanism=defect.mechanism,
        test_passed=refusal is not None,
        refusal=refusal,
    )
    remaining = [d for d in open_defects(store, task=args.task) if d.cause == "illegal"]
    print(f"- quarantine: {closed} defect(s) closed; {len(remaining)} illegal open")
    return 0 if closed else 1


if __name__ == "__main__":
    raise SystemExit(main())
