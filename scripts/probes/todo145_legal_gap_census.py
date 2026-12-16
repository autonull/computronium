"""The legal pairs a failed attempt hides from the loop (TODO145).

Reads ``results/exp`` with the live coverage instruments. A legal entry
classified ``blocked`` (instrument kill) or ``unattributed`` (an error or
timeout with no scored ok row) is not a measurement, but ``coverage_gate``
passes over it and ``_stage_for`` never queues it.

Measured 2026-12-16 at ``35ab1579``: 86 batches, 5,752 rows; 1,594 legal
(1,557 measured, 34 blocked, 3 unattributed); gate PASS; 37 legal entries
unfinished, stored price 2,231.6 s. The 34 blocked are all instrument
kills; the 3 unattributed are two ``closed_form_ridge`` graph runtime
errors and one ``conv`` timeout. The failure map has 1,036 clusters;
259 have a later ok row for the same task/system, 777 do not.

After the round (``da7cd885``): 102 batches, 5,900 rows; 1,594 legal
measured; gate PASS; 0 legal unfinished; failure clusters 1,037, 298
resolved with a later ok row / 739 without; unresolved error/timeout
rows: instrument 17, numerical 2, runtime_error 3, timeout 3 (plus 70
illegal errors).
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from computronium.measure.batch import scan_batches
from computronium.measure.report import coverage_entries, coverage_gate, order_entries


def _price(entries: list[dict[str, object]]) -> float:
    return sum(
        float(entry["price_s"])
        for entry in entries
        if isinstance(entry.get("price_s"), int | float)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    args = parser.parse_args()
    snapshots = scan_batches(args.results_dir)
    rows = [row for snap in snapshots for row in snap.results]
    entries = coverage_entries(snapshots)
    gate = coverage_gate(entries)
    legal = [entry for entry in entries if entry.get("legal")]
    illegal = [entry for entry in entries if not entry.get("legal")]
    print(f"store: {len(snapshots)} batches; {len(rows)} rows")
    print(
        "status: "
        + ", ".join(
            f"{k} {v}" for k, v in sorted(Counter(row.status for row in rows).items())
        )
    )
    for label, group in (("legal", legal), ("illegal", illegal)):
        counts = Counter(str(entry.get("classification")) for entry in group)
        print(
            f"{label}: {len(group)} ("
            + ", ".join(f"{name} {counts[name]}" for name in sorted(counts))
            + ")"
        )
    print(f"gate: {'PASS' if gate['passed'] else 'FAIL'}; {gate['reasons']}")
    unfinished = [
        entry
        for entry in entries
        if entry.get("legal")
        and entry.get("classification") in {"blocked", "unattributed"}
    ]
    print(
        f"legal unfinished: {len(unfinished)} entries; price {_price(unfinished):.1f} s"
    )
    for label, classification in (
        ("blocked", "blocked"),
        ("unattributed", "unattributed"),
    ):
        selected = [
            entry
            for entry in unfinished
            if entry.get("classification") == classification
        ]
        causes = Counter(str(entry.get("cause")) for entry in selected)
        print(
            f"  {label}: {len(selected)} entries; price {_price(selected):.1f} s; "
            + ", ".join(f"{k} {v}" for k, v in sorted(causes.items()))
        )
    print(
        "by task: "
        + ", ".join(
            f"{k} {v}"
            for k, v in Counter(str(e["task"]) for e in unfinished).most_common()
        )
    )
    print(
        "by option: "
        + ", ".join(
            f"{k}={v} {n}"
            for (k, v), n in Counter(
                (str(e["axis"]), str(e["value"])) for e in unfinished
            ).most_common()
        )
    )
    for entry in order_entries(unfinished):
        price = entry.get("price_s")
        price_text = f"{float(price):.1f}" if isinstance(price, int | float) else "-"
        print(
            f"  {entry['task']} {entry['axis']}={entry['value']} "
            f"{entry['classification']} cause={entry['cause']} price={price_text}s"
        )
    latest_ok: dict[tuple[str, str], str] = {}
    latest_failed: dict[tuple[str, str], str] = {}
    clusters: set[tuple[str, str, str]] = set()
    for row in rows:
        created = str(getattr(row, "created", ""))
        system_key = (row.task, row.system_hash)
        if row.status == "ok":
            if created >= latest_ok.get(system_key, ""):
                latest_ok[system_key] = created
            continue
        if created >= latest_failed.get(system_key, ""):
            latest_failed[system_key] = created
        clusters.add((str(row.cause or row.status), row.task, row.system_hash))
    resolved = sum(
        1
        for _, task, system_hash in clusters
        if (task, system_hash) in latest_ok
        and latest_ok[task, system_hash] >= latest_failed.get((task, system_hash), "")
    )
    print(
        f"failure clusters: {len(clusters)}; resolved with a later ok row: {resolved}; "
        f"without: {len(clusters) - resolved}"
    )
    live_pairs = {
        key
        for key, failed in latest_failed.items()
        if key not in latest_ok or latest_ok[key] < failed
    }
    unresolved = Counter(
        str(row.cause or row.status)
        for row in rows
        if (row.task, row.system_hash) in live_pairs
        and row.status in {"error", "timeout"}
    )
    print(
        "unresolved error/timeout rows: "
        + ", ".join(f"{k} {v}" for k, v in sorted(unresolved.items()))
    )


if __name__ == "__main__":
    main()
