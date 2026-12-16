"""The live legal clusters after reading the TODO147 map (TODO148).

Before TODO148 the failure map had 21 live legal clusters. Retrying the
stale instrument cells under the current code resolved the six loop-pass
coverage-pair kills and the memristor ``dynamics=lazy`` seed 1 kill.
Fixing the odd-width sinusoidal positional encoding resolved the
causal-transformer shape errors and their earlier instrument kills.

Measured 2026-12-16: 1,077 clusters = 756 expected, 311 resolved, 10
live. The 10 live legal clusters are 3 illegal ``digits`` pc_alm boxes, 2 old
instrument kills superseded by the numerical/timeout repeats, 2 numerical
``lazy`` cells and 3 timeouts.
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
    print(
        "live causes: " + ", ".join(f"{name} {causes[name]}" for name in sorted(causes))
    )
    for cluster in live:
        print(
            f"live {cluster['cause']:10} {cluster['task']:20} "
            f"{str(cluster['system_hash'])[:12]} {cluster['option']}"
        )


if __name__ == "__main__":
    main()
