"""Rung-2 ladder for feedforward + spike_integration + target_inversion (TODO151).

TODO149 measured this companion cell at chance after one epoch (0.078) and
TODO150 showed the dynamics reaches the credit: its pseudo-gradients move with
``spike_integration``. This rung-2 ladder sweeps the primary knob
``credit.feedback_scale`` (the one knob ``TargetInversionCredit.reads``
declares on the default transpose box) at 0.001 / 0.01 / 0.1. The rest of the
box is the default (``geometry.hidden_dim`` 64, ``geometry.num_layers`` 2,
``update.step_size`` 0.01), on digits, L1, 4 epochs, CPU, reference backend.

Measured 2026-12-16: batch ``todo151-spike-ladder`` (4 ok rows) read the
reference at 0.8027777777777778 and the cell at 0.08611111111111111 (0.001),
0.10277777777777777 (0.01) and 0.21944444444444444 (0.1). Batch
``todo151-spike-confirm`` repeated the best point 0.1 on seed 1 at
0.14444444444444443 (seed 0 repeated 0.21944444444444444; reference 0.7416
on seed 1). Both confirmation seeds sit above the task floor 0.100, so the
cell is a provisional coordinate, not a claim.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from computronium.measure.batch import scan_batches  # ruff: ignore[module-import-not-at-top-of-file]

if TYPE_CHECKING:
    from computronium.measure.batch import BatchSnapshot, Result

_LADDER_BATCH = "todo151-spike-ladder"
_CONFIRM_BATCH = "todo151-spike-confirm"
_LADDER_POINTS = (0.001, 0.01, 0.1)


def _snapshot(snapshots: list[BatchSnapshot], batch_id: str) -> BatchSnapshot:
    for snapshot in snapshots:
        if snapshot.id == batch_id:
            return snapshot
    msg = f"missing batch {batch_id!r}; run the TODO151 measure launches first"
    raise FileNotFoundError(msg)


def _rows(snapshot: BatchSnapshot) -> list[Result]:
    return [
        row
        for row in snapshot.results
        if row.task == "digits"
        and row.system.get("credit") == "target_inversion"
        and row.system.get("dynamics") == "spike_integration"
    ]


def _scale(row: Result) -> float:
    params = row.system.get("params", {})
    assert isinstance(params, dict)
    return float(params["credit.feedback_scale"])


def _val_acc(row: Result) -> float:
    return float(row.metrics["val_acc"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    args = parser.parse_args()
    snapshots = scan_batches(args.results_dir)
    ladder = _rows(_snapshot(snapshots, _LADDER_BATCH))
    confirm = _rows(_snapshot(snapshots, _CONFIRM_BATCH))

    by_point = {_scale(row): row for row in ladder if row.status == "ok"}
    missing = [p for p in _LADDER_POINTS if p not in by_point]
    if missing:
        msg = f"ladder is missing ok points {missing}"
        raise AssertionError(msg)
    for scale in _LADDER_POINTS:
        row = by_point[scale]
        print(
            f"ladder: feedback_scale={scale:g} val_acc={_val_acc(row):.4f} walltime={row.walltime_s:.2f}s"
        )

    best_scale = max(_LADDER_POINTS, key=lambda p: _val_acc(by_point[p]))
    confirmation = {
        row.seed: row
        for row in confirm
        if row.status == "ok" and _scale(row) == best_scale
    }
    if len(confirmation) < 2:
        msg = (
            f"best point {best_scale:g} needs two ok seeds, got {sorted(confirmation)}"
        )
        raise AssertionError(msg)
    floor = float(by_point[best_scale].bar or 0.0)
    for seed, row in sorted(confirmation.items()):
        print(
            f"confirm: seed={seed} feedback_scale={best_scale:g} val_acc={_val_acc(row):.4f} walltime={row.walltime_s:.2f}s"
        )
    above = all(_val_acc(row) > floor for row in confirmation.values())
    print(f"best: feedback_scale={best_scale:g} floor={floor:.3f} above_floor={above}")
    if not above:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
