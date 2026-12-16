"""The failure-map states a future round reads (TODO146).

Reads ``results/exp`` with the live coverage entries and the failure map.
Before TODO146 the map had 1,037 clusters: 298 resolved, 739 live; the
report finding named 739 live clusters, largest ``geometry × task shape
disagreement`` — an illegal constraint refusal.

Measured 2026-12-16: 1,037 clusters = 720 expected, 298 resolved, 19 live.
The 720 expected are illegal under current legality; findings name 19 live
legal clusters, largest ``instrument`` (11 clusters; the memristor
``dynamics=lazy`` cluster has 7 rows). The other live causes are illegal 3,
timeout 3 and numerical 2. Seven live clusters are legal coverage pairs
already measured at both seeds; the other twelve are legal search /
parameter-variant clusters outside the every-option catalogue.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from computronium.measure.batch import scan_batches
from computronium.measure.report import _failure_map, coverage_entries


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    args = parser.parse_args()
    snapshots = scan_batches(args.results_dir)
    entries = coverage_entries(snapshots)
    failures = _failure_map(snapshots, entries)
    states = Counter(str(cluster["state"]) for cluster in failures)
    print(f"failure clusters: {len(failures)}")
    print("states: " + ", ".join(f"{name} {states[name]}" for name in sorted(states)))
    live = [cluster for cluster in failures if cluster["state"] == "live"]
    causes = Counter(str(cluster["cause"]) for cluster in live)
    largest = live[0]["cause"] if live else "-"
    print(f"live legal clusters: {len(live)}; largest: {largest}")
    print(
        "live causes: " + ", ".join(f"{name} {causes[name]}" for name in sorted(causes))
    )


if __name__ == "__main__":
    main()
