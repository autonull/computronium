"""TODO131 W2: close one reproduced error cause on its moved retest.

The raise probe names the frame; this one spends the retest. A box the
declared space refuses is quarantined on its fresh refusal (the rule is
its mechanism), a box that dies in the pool is re-run on a fresh pool and
resolved on the green row, and a box that still raises stays open with
the new message. It informed ``docs/pilot/todo131/W2.md``.

    uv run python scripts/probes/todo131_retest.py \\
        --store results/lab/todo130/v1.sqlite3 --task char_ngram \\
        --key 135fe0a30e8c49e0 --key c74dbd048600098b
"""

from __future__ import annotations

import argparse
from pathlib import Path

from computronium.lab.cell import CellSpec
from computronium.lab.defects import Defect, open_defects, quarantine, resolve_box
from computronium.lab.pool import Pool
from computronium.lab.space import Box
from computronium.lab.store import Store
from computronium.lab.triage import rule_for_row


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TODO131 W2: the retest")
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--key", action="append", default=[])
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=1)
    return parser


def _close(store: Store, task: str, defect: Defect, row) -> str:
    """Close the defect on one retest; the rule's refusal or the green row."""
    rule = rule_for_row(row)
    if rule is not None:
        closed = quarantine(
            store,
            task,
            defect.box,
            mechanism=rule,
            test_passed=True,
            refusal=row,
        )
        return f"quarantined {rule} ({closed})"
    if row.status != "ok":
        return f"stays open on {row.error or row.status}"
    closed = resolve_box(store, task, defect.box, test_passed=True, retests=[row])
    return f"ok ({closed} closed)"


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    store = Store(args.store)
    open_now = open_defects(store, task=args.task)
    defects = (
        [
            defect
            for defect in open_now
            if any(defect.key.startswith(prefix) for prefix in args.key)
        ]
        if args.key
        else [defect for defect in open_now if defect.cause != "ok"]
    )
    if not defects:
        print(f"no open defect at {args.task} for {args.key}")
        return 1
    by_box: dict[str, list[Defect]] = {}
    for defect in defects:
        by_box.setdefault(Box.from_dict(defect.box).key(), []).append(defect)
    specs = [
        CellSpec(
            box=Box.from_dict(defect.box),
            task=args.task,
            seed=args.seed,
            epochs=10,
            threads=1,
        )
        for defect in defects
    ]
    print("| defect | cause | retest | closure |")
    print("|---|---|---|---|")
    with Pool(workers=args.workers, timeout_s=600.0) as pool:
        for row in pool.map(specs):
            for defect in by_box[row.spec.box.key()]:
                closure = _close(store, args.task, defect, row)
                message = (row.error or "ok").splitlines()[0][:70]
                print(f"| `{defect.key[:8]}` | {row.status} | {message} | {closure} |")
    left = len(open_defects(store, task=args.task))
    print(f"retest: {len(defects)} defect(s), {left} open at {args.task}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
