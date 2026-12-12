"""Adjudicate each declared void rule by the sweep's own outcomes (TODO128 R3).

The census in ``lab/legality_drift.py`` says *which* pairings the two
homes answer differently; this probe says which home the measurements
support, rule by rule: **corroborated** when a box the rule refuses ran
and its cells failed, **contradicted** when such a box ran and its cells
landed ``ok``, and **untested** when no such box ran.

It reads the declared rules, not the census's disagreements: a rule both
homes now refuse has left the census, and that is exactly the rule whose
adoption this probe must justify (W1 — the witness prints the number).

Measured 2026-12-09 on ``results/lab/sweep128b.sqlite3`` (1,270 cells):

  rule                                        boxes  rows  verdict
  readout_replacing_plasticity_gradient_credit     2    22  corroborated (error x22)
  surrogate_credit_requires_routing_geometry       1     6  corroborated (error x6)
  sequence_credit_requires_recurrent_geometry      9    27  corroborated (error x27)
  pc_alm_credit_dynamics                           1     6  contradicted (ok x6)
  dynamics_plasticity_compatibility                1     6  contradicted (ok x6)
  complex_substrate_real_compute                   1    14  contradicted (ok x14)

So the holes are not one defect: rules the measurements corroborate
refuse boxes that failed on their own, and the contradicted ones refuse
boxes that trained. An ``ok`` row does not prove the primitive's contract
held — a credit that silently degrades to autograd trains too — so each
contradicted rule is a *semantics* question for its own round.

Usage: ``uv run python scripts/probes/legality_drift_evidence.py <store>``
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import TYPE_CHECKING

ROOT = Path(__file__).resolve().parents[2]

if TYPE_CHECKING:
    from collections.abc import Sequence


def _coordinates(store: Path) -> dict[tuple[str, ...], Counter[str]]:
    """Every coordinate the store ran, and its outcomes."""
    import sqlite3

    from computronium.lab.space import AXES

    connection = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    outcomes: dict[tuple[str, ...], Counter[str]] = defaultdict(Counter)
    for spec, status in connection.execute("select spec, status from cells"):
        box = json.loads(spec)["box"]
        outcomes[tuple(box[axis] for axis in AXES)][status] += 1
    return outcomes


def _verdict(counts: Counter[str]) -> str:
    if counts["ok"]:
        return "contradicted"
    return "corroborated" if counts["error"] else "untested"


def main(argv: Sequence[str]) -> int:
    from computronium.lab.space import AXES

    from computronium.experiment.legality.dsl import CoordinateContext, evaluate
    from computronium.experiment.legality.engine import void_rules
    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.experiment.schema.seed_registries import seed_all_registries

    store = Path(argv[0]) if argv else ROOT / "results/lab/sweep128b.sqlite3"
    outcomes = _coordinates(store)
    seed_all_registries()
    rules = void_rules()
    by_rule: dict[str, Counter[str]] = defaultdict(Counter)
    boxes: dict[str, set[tuple[str, ...]]] = defaultdict(set)
    for key, counts in outcomes.items():
        names = dict(zip(AXES, key, strict=True))
        context = CoordinateContext(Coordinate(**names, params={}))
        for rule in rules:
            if not evaluate(rule.predicate, context):
                by_rule[rule.name].update(counts)
                boxes[rule.name].add(key)
    print(f"{'rule':46} {'boxes':>5} {'rows':>5}  verdict")
    for rule, counts in sorted(by_rule.items()):
        detail = ", ".join(f"{status} x{n}" for status, n in sorted(counts.items()))
        print(
            f"{rule:46} {len(boxes[rule]):>5} {sum(counts.values()):>5}  "
            f"{_verdict(counts)} ({detail or 'no cell'})"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
