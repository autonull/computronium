"""SEC-05: every failed status is named in the raw-data census."""

from __future__ import annotations

from collections import Counter

from computronium.measure.batch import scan_batches
from scripts.todo168_analyze import census, load


def test_failed_statuses_are_censused() -> None:
    snapshots = scan_batches("results/exp")
    result = census("results/exp", snapshots=snapshots)
    rows = load("results/exp", unique=True, snapshots=snapshots)
    counted = sum(result["outcome_census"]["status"].values())
    assert counted == len(rows)
    failures = [r for r in rows if r["status"] != "ok"]
    causes = result["outcome_census"]["cause"]
    assert sum(causes.values()) == len(failures)
    assert Counter(r["cause"] or r["status"] for r in failures) == Counter(causes)
