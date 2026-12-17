"""Wider feedback-scale ladder for feedforward + spike_integration + target_inversion (TODO152).

TODO151 found the cell viable at the 3-point ladder's upper edge
``credit.feedback_scale=0.1`` (0.2194 on seed 0, 0.1444 on seed 1, floor
0.100), but named no peak. This wider rung-2 ladder extends the knob to the
declared domain bounds ``1.0`` and ``10.0``, holding the box fixed (digits,
L1, 4 epochs, seed 0, CPU, reference; ``geometry.hidden_dim`` 64,
``geometry.num_layers`` 2, ``update.step_size`` 0.01). The 0.1 point repeats
under the current code.

Measured 2026-12-16: batch ``todo152-spike-wide-ladder`` (4 ok rows, code
``9c327f43d193``) read the reference at 0.802778 and the cell at 0.219444
(0.1), 0.788889 (1.0) and 0.816667 (10.0). Batch
``todo152-spike-wide-confirm`` (4 ok rows) repeated the best point 10.0 on
seed 1 at 0.694444 (seed 0 repeated 0.816667; reference seed 1 0.741667).
The best declared point is the domain ceiling 10.0, so no peak inside the
declared domain is named: the cell is at reference level on a 4-epoch L1
screen, a coordinate, not a claim.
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

_WIDE_BATCH = "todo152-spike-wide-ladder"
_WIDE_CONFIRM = "todo152-spike-wide-confirm"
_WIDE_POINTS = (0.1, 1.0, 10.0)


def _snapshot(snapshots: list[BatchSnapshot], batch_id: str) -> BatchSnapshot:
    for snapshot in snapshots:
        if snapshot.id == batch_id:
            return snapshot
    msg = f"missing batch {batch_id!r}; run the TODO152 measure launches first"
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
    ladder = _rows(_snapshot(snapshots, _WIDE_BATCH))
    confirm = _rows(_snapshot(snapshots, _WIDE_CONFIRM))

    by_point = {_scale(row): row for row in ladder if row.status == "ok"}
    missing = [point for point in _WIDE_POINTS if point not in by_point]
    if missing:
        msg = f"wide ladder is missing ok points {missing}"
        raise AssertionError(msg)
    for point in _WIDE_POINTS:
        row = by_point[point]
        print(
            f"wide: feedback_scale={point:g} val_acc={_val_acc(row):.4f} "
            f"walltime={row.walltime_s:.2f}s"
        )

    best_point = max(_WIDE_POINTS, key=lambda point: _val_acc(by_point[point]))
    confirmation = {
        row.seed: row
        for row in confirm
        if row.status == "ok" and _scale(row) == best_point
    }
    if len(confirmation) < 2:
        msg = (
            f"best point {best_point:g} needs two ok seeds, got {sorted(confirmation)}"
        )
        raise AssertionError(msg)
    floor = float(by_point[best_point].bar or 0.0)
    for seed, row in sorted(confirmation.items()):
        print(
            f"confirm: seed={seed} feedback_scale={best_point:g} "
            f"val_acc={_val_acc(row):.4f} walltime={row.walltime_s:.2f}s"
        )
    above = all(_val_acc(row) > floor for row in confirmation.values())
    print(f"best: feedback_scale={best_point:g} floor={floor:.3f} above_floor={above}")
    if not above:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
