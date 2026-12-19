"""TODO160 pass 2: re-read the three cheap TODO159 Pareto cells at L1.

The TODO159 report
(`docs/report/todo159/report.md`) carries three cells below 0.2 s:
``digits`` 0.6861@0.19 s, ``breast_cancer`` 0.9561@0.08 s and ``cora``
0.0580@0.02 s. They were screening reads; this probe re-measures the same
system hashes at L1 on seeds 0-2 and prints the L0/L1 contrast. The cora
cell was a 1-epoch L0 read, so its L1 row is a schedule change as well as
a price check.

Stages spend no rows by themselves:

1. ``--stage`` writes one ``cheap-<task>.json`` per cell.
2. Run ``comp measure`` on each file (``--no-reference``, ``--seeds 3``,
   L1, 3 epochs).
3. ``--report`` prints the L0 read and the L1 score/price with intervals.

Measured 2026-12-19 at code ``3a37259634ab…``: 3 cells x 3 seeds = 9 rows,
the pass-2 cap.
"""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.measure.batch import scan_batches
from computronium.validation.statistics import bootstrap_percentile_ci

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.measure.batch import BatchSnapshot, Result

L0_QUESTION = "TODO159 pass 3: 32 legal"
L1_QUESTION = "TODO160 pass 2"
OUT = Path("/tmp/opencode/todo160-pass2")


@dataclass(frozen=True, slots=True)
class Cheap:
    """One TODO159 Pareto cell: task, full system hash and its L0 epochs."""

    task: str
    system_hash: str
    l0_epochs: int


CHEAP: tuple[Cheap, ...] = (
    Cheap(
        "digits",
        "ea6c31089c2acfbcc756d4ddb0bb38b9bdfd8655a9ca95bde1bf65cac9ec8390",
        3,
    ),
    Cheap(
        "breast_cancer",
        "ea6c31089c2acfbcc756d4ddb0bb38b9bdfd8655a9ca95bde1bf65cac9ec8390",
        3,
    ),
    Cheap(
        "cora",
        "dbc14e4affcb0643af3dabda5930fd914a89713ad6b3563a3cceb7d3e9fd350e",
        1,
    ),
)


def _rows(
    snapshots: Sequence[BatchSnapshot], question: str, cheap: Cheap
) -> list[Result]:
    return [
        row
        for snap in snapshots
        if str(snap.header.get("question", "")).startswith(question)
        for row in snap.results
        if row.task == cheap.task
        and row.system_hash == cheap.system_hash
        and row.status == "ok"
        and row.score() is not None
    ]


def _score(row: Result) -> float:
    score = row.score()
    if score is None:
        msg = f"row {row.key} has no score"
        raise ValueError(msg)
    return float(score)


def stage(results_dir: Path, out: Path) -> int:
    snapshots = scan_batches(results_dir)
    out.mkdir(parents=True, exist_ok=True)
    for cheap in CHEAP:
        l0 = [
            row
            for row in _rows(snapshots, L0_QUESTION, cheap)
            if row.seed == 0 and row.epochs_run == cheap.l0_epochs
        ]
        if len(l0) != 1:
            msg = f"{cheap.task}: {len(l0)} L0 rows at {cheap.l0_epochs} epochs"
            raise ValueError(msg)
        path = out / f"cheap-{cheap.task}.json"
        payload = {
            "systems": [{"system": l0[0].system, "task": cheap.task}],
        }
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(f"staged {path} (L0 {_score(l0[0]):.4f})")
    return 0


def _interval(values: Sequence[float]) -> tuple[float, float]:
    lo, hi = bootstrap_percentile_ci(list(values), alpha=0.05, n_boot=10_000, seed=0)
    return float(lo), float(hi)


def report(results_dir: Path) -> int:
    snapshots = scan_batches(results_dir)
    print(
        "| task | L0 score | L0 s | L1 score | L1 95% CI | L1 s median "
        "| L1 s range | seeds |"
    )
    print("|---|---:|---:|---:|---|---:|---|---:|")
    for cheap in CHEAP:
        l0 = [
            row
            for row in _rows(snapshots, L0_QUESTION, cheap)
            if row.seed == 0 and row.epochs_run == cheap.l0_epochs
        ]
        l1 = _rows(snapshots, L1_QUESTION, cheap)
        if len(l0) != 1 or not l1:
            msg = f"{cheap.task}: {len(l0)} L0 / {len(l1)} L1 rows"
            raise ValueError(msg)
        scores = [_score(row) for row in l1]
        prices = [row.walltime_s for row in l1 if row.walltime_s > 0]
        low, high = _interval(scores)
        print(
            f"| {cheap.task} "
            f"| {_score(l0[0]):.4f} | {l0[0].walltime_s:.2f} "
            f"| {statistics.fmean(scores):.4f} | [{low:.4f}, {high:.4f}] "
            f"| {statistics.median(prices):.2f} "
            f"| {min(prices):.2f}-{max(prices):.2f} "
            f"| {len(scores)} |"
        )
    print()
    print("L1 is 3 epochs, seeds 0-2; the L0 read is the TODO159 Pareto row.")
    print("Score is val_acc (larger is better); price is wall time on this host.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--out", type=Path, default=OUT)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--stage", action="store_true")
    group.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.stage:
        return stage(args.results_dir, args.out)
    return report(args.results_dir)


if __name__ == "__main__":
    raise SystemExit(main())
