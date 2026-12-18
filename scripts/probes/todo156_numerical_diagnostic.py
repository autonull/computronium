"""Probe: the two remaining char_ngram numerical boxes (TODO156).

The fast-weight runaway and the lazy settle divergence are guarded in
``fast_weights.py`` and ``dynamics/_dynamics.py``. The other two
char_ngram boxes are knob overshoots, not a missing credit:

* ``5a631ac2cecb`` (geometry=recurrent, hidden_dim=582, num_layers=9,
  geometry.init_scale=2.098) starts at a 2e16 loss; lowering the init
  scale to the declared default 0.1 reads a 3.29 loss / 26.4 val_ppl.
* ``bf23b196798f`` (local_supervision + ortho_adam, hidden_dim=1840,
  num_layers=11) reads a 3.3e7 val_loss after one update at
  update.ortho_lr=0.5916; lowering ortho_lr to its declared default
  0.003 reads a 3.29 val_loss / 26.7 val_ppl.

The probe composes each stored failing coordinate, overrides the named
knob, and prints the one-batch reading. No results are written.
"""

from __future__ import annotations

import math
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from computronium.experiment.kernel import evaluate as ev  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.experiment.schema.coordinate import (  # ruff: ignore[module-import-not-at-top-of-file]
    Coordinate,
    Schedule,
)
from computronium.measure.batch import scan_batches  # ruff: ignore[module-import-not-at-top-of-file]

_KEYS = ("loss", "train_loss", "val_loss", "val_ppl", "val_acc", "train_acc")
_CASES = (
    ("5a631ac2cecb", {"geometry.init_scale": 0.1}),
    ("bf23b196798f", {"update.ortho_lr": 0.003}),
)


def _keep_nonfinite(metrics: dict[str, float], coordinate: Coordinate, task: str):
    """Keep the non-finite sentinel in the diagnostic reading."""
    _ = coordinate, task
    return tuple(sorted(k for k, v in metrics.items() if not math.isfinite(v)))


def _failed_coordinate(prefix: str) -> Coordinate:
    for snap in scan_batches(ROOT / "results" / "exp"):
        for row in snap.results:
            if (
                row.task == "char_ngram"
                and row.status != "ok"
                and row.system_hash.startswith(prefix)
            ):
                return Coordinate.from_dict(dict(row.system))
    msg = f"no char_ngram failure row for {prefix}"
    raise LookupError(msg)


def _read(coord: Coordinate) -> dict[str, float]:
    schedule = Schedule(
        fidelity="L1",
        seed=0,
        n_seeds=1,
        epochs=1,
        batch_limit=1,
        batch_size=32,
        budget_id="L1_measure",
        task_id="char_ngram",
        param_budget=50_000,
        device="cpu",
        backend="auto",
    )
    result = ev.evaluate_cell(coord, schedule)
    return {k: float(result.metrics[k]) for k in _KEYS if k in result.metrics}


def main() -> int:
    ev._validate_metrics_finite = _keep_nonfinite  # pyright: ignore[reportPrivateUsage]  # ruff: ignore[private-member-access]
    for prefix, overrides in _CASES:
        coord = _failed_coordinate(prefix)
        start = time.monotonic()
        baseline = _read(coord)
        base_elapsed = time.monotonic() - start
        start = time.monotonic()
        control = _read(replace(coord, params={**coord.params, **overrides}))
        control_elapsed = time.monotonic() - start
        print(
            f"{prefix} baseline {baseline} ({base_elapsed:.1f} s) "
            f"control {overrides} {control} ({control_elapsed:.1f} s)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
