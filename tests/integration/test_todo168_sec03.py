"""SEC-03: graph_classification rung 0-2 clean, below-bar cell is a capability gap."""

from __future__ import annotations

from computronium.measure.batch import scan_batches
from computronium.measure.report import coverage_entries
from computronium.measure.systems import ruler_for


def test_graph_classification_rung0_clean_and_gap_named() -> None:
    task = "graph_classification"
    entries = [
        e for e in coverage_entries(scan_batches("results/exp"), [task]) if e["legal"]
    ]
    assert len(entries) == 37
    assert all(e["classification"] == "measured" for e in entries)
    metric, direction, bar = ruler_for(task)
    rows = [
        r
        for s in scan_batches("results/exp")
        for r in s.results
        if r.task == task and r.status == "ok" and r.score() is not None
    ]
    assert rows
    assert all(r.metric == metric and r.direction == direction for r in rows)
    assert not any(
        r.score() > bar if direction == "maximize" else r.score() < bar for r in rows
    )
