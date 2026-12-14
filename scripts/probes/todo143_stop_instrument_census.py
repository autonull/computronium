"""The stop instruments: the store census behind TODO143.

The loop has two instruments that decide when to stop: the claim's interval
(statistical) and a cell's heartbeat (liveness). This reads an ExperimentBatch
store and prints what each instrument sees today.

Every number is the live instrument's own: ``coverage_entries`` classifies the
declared space, ``evaluate_claims`` re-derives each confirm batch's verdict,
and the heartbeat ages are the rows' recorded ``heartbeat_age_s``.

Measured 2026-12-14 at ``b128b4e3`` on ``results/exp``: 48 batches, 4620 rows,
1562 legal entries (645 thin), 2 fixed-n claims, and every timeout killed 15 s
or less after the parent's last beat -- the heartbeat is written by the parent,
so it cannot see a wedged child.
"""

from __future__ import annotations

import argparse
import statistics
from collections import Counter
from pathlib import Path

from computronium.measure.batch import scan_batches
from computronium.measure.claims import evaluate_claims
from computronium.measure.report import coverage_entries, coverage_gate


def _store(snapshots) -> None:
    rows = [row for snap in snapshots for row in snap.results]
    kinds = Counter(str(snap.header.get("kind")) for snap in snapshots)
    statuses = Counter(row.status for row in rows)
    print(
        f"store: {len(snapshots)} batches ({_counts(kinds)}); {len(rows)} rows ({_counts(statuses)})"
    )


def _counts(counter: Counter) -> str:
    return ", ".join(f"{name} {count}" for name, count in counter.most_common())


def _coverage(entries: list[dict[str, object]]) -> None:
    legal = [entry for entry in entries if entry["legal"]]
    illegal = [entry for entry in entries if not entry["legal"]]
    print(
        f"coverage: legal {len(legal)} ({_counts(Counter(entry['classification'] for entry in legal))}); "
        f"illegal {len(illegal)} ({_counts(Counter(entry['classification'] for entry in illegal))})"
    )
    gate = coverage_gate(entries)
    reasons = "; ".join(str(reason) for reason in gate["reasons"]) or "none"
    print(f"gate: {'PASS' if gate['passed'] else 'FAIL'} ({reasons})")
    thin = [entry for entry in legal if entry["classification"] == "thin"]
    measured = {
        entry["task"] for entry in legal if entry["classification"] == "measured"
    }
    all_thin = {entry["task"] for entry in thin} - measured
    print(
        f"thin: {len(thin)} over {len({entry['task'] for entry in thin})} tasks; "
        f"all-thin {len(all_thin)}: {', '.join(sorted(all_thin))}"
    )


def _claims(snapshots) -> None:
    claims = evaluate_claims(snapshots)
    print(f"claims: {len(claims)} confirm batches")
    for claim in claims:
        margin = claim.get("margin")
        mde = claim.get("mde")
        resolves = (
            isinstance(mde, float) and isinstance(margin, float) and mde <= margin
        )
        print(
            f"  n {claim.get('n')}; mde {mde:.6f} margin {margin:.6f} resolves {resolves}; "
            f"verdict {claim.get('verdict')}"
        )


def _heartbeat(snapshots) -> None:
    rows = [row for snap in snapshots for row in snap.results]
    ages = [row.heartbeat_age_s for row in rows if row.heartbeat_age_s is not None]
    timeouts = [row.heartbeat_age_s for row in rows if row.status == "timeout"]
    known = [age for age in timeouts if age is not None]
    span = f"[{min(known):.3f}, {max(known):.3f}]" if known else "none"
    print(
        f"heartbeat: {len(ages)} rows carry an age; timeout rows {len(timeouts)} "
        f"({len(timeouts) - len(known)} without, {len(known)} in {span}); "
        f"max age any row {max(ages, default=0.0):.3f}; median {statistics.median(ages) if ages else 0.0:.3f}"
    )


def _sequences(snapshots) -> None:
    """Each confirm batch's paired differences through the sequence."""
    from computronium.core.statistics import confidence_sequence

    for snap in snapshots:
        if snap.header.get("kind") != "confirm":
            continue
        confirm = snap.header.get("confirm") or {}
        hashes = [meta["system_hash"] for meta in confirm.get("systems", [])]
        scores = {
            (row.seed, row.system_hash): row.score()
            for row in snap.results
            if row.status == "ok"
        }
        diffs = [
            float(scores[seed, hashes[0]]) - float(scores[seed, hashes[1]])
            for seed in sorted({seed for seed, _ in scores})
            if (seed, hashes[0]) in scores and (seed, hashes[1]) in scores
        ]
        if len(diffs) < 2:
            continue
        margin = float(confirm.get("margin", 0.0))
        sequence = confidence_sequence(diffs, looks=len(diffs))
        fixed = confidence_sequence(diffs, looks=1)
        task = (snap.header.get("tasks") or ["?"])[0]
        print(
            f"sequence: {task} {len(diffs)} pairs; decided {sequence.decided(margin)} at margin {margin}; "
            f"final half-width {(sequence.upper[-1] - sequence.lower[-1]) / 2:.4f} "
            f"vs fixed {(fixed.upper[0] - fixed.lower[0]) / 2:.4f}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    args = parser.parse_args()
    snapshots = scan_batches(args.results_dir)
    entries = coverage_entries(snapshots)
    _store(snapshots)
    _coverage(entries)
    _claims(snapshots)
    _sequences(snapshots)
    _heartbeat(snapshots)


if __name__ == "__main__":
    main()
