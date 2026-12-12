"""TODO130 V9: the audit — a resolved defect closes only on a moved retest.

The V4 fix lane closed three below-bar defects on "green" retests. This
probe reads each resolved row's evidence and reopens the ones whose
retest did not clear its own bar, so the ledger's count is the moved
cells. It informed ``docs/pilot/todo130/V9.md``.

Run::

    uv run python scripts/probes/todo130_v9_audit.py \\
        --store results/lab/todo130/v1.sqlite3 --task breast_cancer
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.lab.defects import TABLE, reopen
from computronium.lab.store import Store

if TYPE_CHECKING:
    from computronium.lab.cell import CellResult

__all__ = ["main"]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TODO130 V9: the retest audit")
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--task", required=True)
    return parser


def _cleared(row: CellResult) -> bool:
    if row.status != "ok" or row.bar is None or row.ruler is None:
        return False
    value = row.score(row.ruler)
    if value is None:
        return False
    return value > row.bar if row.direction == "maximize" else value < row.bar


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    store = Store(args.store)
    rows = {
        result.spec.key(): result
        for result in store.results()
        if result.spec.task == args.task
    }
    with store.connect() as connection:
        connection.executescript(TABLE)
        resolved = connection.execute(
            "SELECT key, cause, evidence FROM defects "
            "WHERE status = 'resolved' AND task = ?",
            (args.task,),
        ).fetchall()
    for key, cause, evidence in resolved:
        row = rows.get(evidence or "")
        if cause != "ok":
            print(f"- {key}: a refusal's quarantine; keep")
            continue
        if row is None:
            print(f"- {key}: evidence {evidence} is absent; reopen")
            reopen(store, key, "the evidence row is absent")
            continue
        value = row.score(row.ruler or "")
        print(
            f"- {key}: evidence {evidence} "
            f"{row.ruler}={value:.4f} bar={row.bar:.4f}; "
            f"{'keep' if _cleared(row) else 'reopen'}"
        )
        if not _cleared(row):
            reopen(store, key, f"{value:.4f} at the bar {row.bar:.4f}")
    print(json.dumps({"task": args.task, "resolved": len(resolved)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
