"""Adjudicate the two legality homes by the sweep's own outcomes (TODO128 R3).

The census in ``lab/legality_drift.py`` says *which* pairings the homes
answer differently; this probe says which home the measurements support,
rule by rule: **corroborated** when a box the rule refuses ran and its
cells failed, **contradicted** when such a box ran and its cells landed
``ok``, **untested** when no such box ran.

Measured 2026-12-09 on ``results/lab/sweep128b.sqlite3`` (1,270 cells;
30 of the 296 registry-only disagreements ran, in 6 boxes):

  rule                                        boxes  rows  verdict
  readout_replacing_plasticity_gradient_credit     2    22  corroborated (error x22)
  surrogate_credit_requires_routing_geometry       1     6  corroborated (error x6)
  pc_alm_credit_dynamics                           1     6  contradicted (ok x6)
  dynamics_plasticity_compatibility                1     6  contradicted (ok x6)
  complex_substrate_real_compute                   1    14  contradicted (ok x14)

So the 296 holes are not one defect: 2 rules the measurements corroborate
(28 rows that failed on their own), and 3 the measurements contradict
(26 rows that trained). An ``ok`` row does not prove the primitive's
contract held — a credit that silently degrades to autograd trains too —
so the contradicted rules are a *semantics* question for their own round,
and the corroborated ones are refusals ``validate`` lacks.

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
    from computronium.lab.legality_drift import drift
    from computronium.lab.space import AXES, Box

    store = Path(argv[0]) if argv else ROOT / "results/lab/sweep128b.sqlite3"
    outcomes = _coordinates(store)
    defaults = {axis: getattr(Box(), axis) for axis in AXES}
    by_rule: dict[str, Counter[str]] = defaultdict(Counter)
    boxes: dict[str, set[tuple[str, ...]]] = defaultdict(set)
    for item in drift():
        if item.registry != "illegal":
            continue
        axis_a, axis_b = item.section.split("|")
        names = dict(defaults)
        names[axis_a] = item.name_a
        names[axis_b] = item.name_b
        key = tuple(names[axis] for axis in AXES)
        if key not in outcomes:
            continue
        for rule in item.rules:
            by_rule[rule].update(outcomes[key])
            boxes[rule].add(key)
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
