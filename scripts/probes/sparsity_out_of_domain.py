"""I9 probe — does an out-of-domain sparsity point compose, or refuse?

Question (TODO127 I9, defect D19's refusal half): a ``sparse`` box naming
``substrate.sparsity`` 5.0 — outside the declared domain (0.0, 0.99) —
composed and failed inside training. Is it refused at compose now?

MEASURED 2026-12-08 (``results/lab/sweep126.sqlite3``, digits matrix):

- The stored ladder points at sparsity 5.0 and 50.0 both read
  ``status=error, cause=runtime_error``: "Training failed:
  GradientCredit: no gradient reached target indices [0, 1, 2, 3, 4, 5, 6]"
  — the point pruned every weight (keep-fraction <= 0) and died in training
  instead of being refused as illegal.
- This probe composes the same boxes directly (no training): 0.5 composes,
  5.0 and 50.0 raise ``StructuralVoidError`` from ``SystemConfig.validate``,
  which the cell's compose path reads as ``cause="illegal"`` — locked by
  ``tests/unit/lab/test_an_out_of_domain_point_is_illegal_at_compose.py``.

VERDICT: the declaration refuses at compose. The ladder clamp (landed with
D19) only ever kept new ladders inside; a box naming the point directly now
reads ``illegal`` before any training runs.
"""

from __future__ import annotations

from computronium.lab.space import Box

from computronium.core.exceptions import StructuralVoidError
from computronium.experiment.kernel.compose import compose_cell_system
from computronium.experiment.schema.coordinate import Coordinate


def main() -> None:
    for sparsity in (0.5, 5.0, 50.0):
        box = Box(substrate="sparse").with_(
            params={"substrate.sparsity": sparsity, "update.step_size": 0.1}
        )
        try:
            compose_cell_system(
                coordinate=Coordinate(**box.structural(), params=box.params_dict()),
                geometry={},
                input_shape=(784,),
                output_dim=10,
                param_budget=0,
            )
        except StructuralVoidError as exc:
            print(f"sparsity={sparsity:g} refused at compose: {exc}", flush=True)
        else:
            print(f"sparsity={sparsity:g} composed", flush=True)


if __name__ == "__main__":
    main()
