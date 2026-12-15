"""The legal refusals the loop cannot revisit (TODO144).

The fast-weight dynamics rule was removed on 2026-12-15. The stored rows
that refused ``plasticity=fast_weights`` under instantaneous dynamics are
still in ``results/exp``; this probe reads the store with the live
instruments (``coverage_entries``, ``coverage_gate``) and reports:

- every legal pair whose only rows are refusals;
- whether the gate calls those refusals finished;
- the fast-weight pairs that already carry a successful row.

Measured 2026-12-15 at ``fc0515da`` on ``results/exp``: 1,594 legal pairs
(1,527 measured, 30 refused, 34 blocked, 3 unattributed); the 30 refused
are all ``plasticity=fast_weights`` under the retired
``dynamics_plasticity_compatibility`` rule; the gate PASSes because
``refused`` is not in ``_UNFINISHED``.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from computronium.measure.batch import scan_batches
from computronium.measure.report import coverage_entries, coverage_gate


def _classes(entries: list[dict[str, object]]) -> Counter[str]:
    return Counter(str(entry["classification"]) for entry in entries)


def _print_classes(label: str, counts: Counter[str]) -> None:
    parts = ", ".join(f"{name} {counts[name]}" for name in sorted(counts))
    print(f"{label}: {sum(counts.values())} ({parts})")


def _fast_weight(entry: dict[str, object]) -> bool:
    return entry.get("axis") == "plasticity" and entry.get("value") == "fast_weights"


def _count(entry: dict[str, object]) -> int:
    value = entry.get("rows")
    return value if isinstance(value, int) else 0


def _price(entry: dict[str, object]) -> float:
    value = entry.get("price_s")
    return float(value) if isinstance(value, int | float) else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    args = parser.parse_args()
    snapshots = scan_batches(args.results_dir)
    entries = coverage_entries(snapshots)
    gate = coverage_gate(entries)
    legal = [entry for entry in entries if entry.get("legal")]
    illegal = [entry for entry in entries if not entry.get("legal")]
    rows = sum(len(snapshot.results) for snapshot in snapshots)
    print(f"store: {len(snapshots)} batches; {rows} rows")
    _print_classes("legal", _classes(legal))
    _print_classes("illegal", _classes(illegal))
    print(f"gate: {'PASS' if gate['passed'] else 'FAIL'}; {gate['reasons']}")
    stale = [entry for entry in legal if entry.get("classification") == "refused"]
    causes = Counter(str(entry.get("cause")) for entry in stale)
    print(
        f"stale refusals: {len(stale)} entries; "
        f"{sum(_count(entry) for entry in stale)} rows; "
        f"price {sum(_price(entry) for entry in stale):.1f} s"
    )
    for cause, count in sorted(causes.items()):
        print(f"  cause {cause}: {count}")
    for entry in stale:
        print(
            f"  {entry['task']} {entry['axis']}={entry['value']} "
            f"rows={_count(entry)} price={_price(entry):.1f}s"
        )
    measured_fast = [
        entry
        for entry in legal
        if entry.get("classification") == "measured" and _fast_weight(entry)
    ]
    print(
        f"legal measured fast-weight entries: {len(measured_fast)} "
        f"({', '.join(sorted(str(entry['task']) for entry in measured_fast))})"
    )


if __name__ == "__main__":
    main()
