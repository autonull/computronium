"""TODO170 G170-01/G170-03: positive controls clear the re-derived graph bars."""

from __future__ import annotations

from pathlib import Path

from computronium.measure.systems import ruler_for
from scripts.analyze import load
from scripts.preflight import audit, heldout_stats

STORE = Path("results/exp")
PLAN = Path("results/plan/todo170")


def test_proteins_bar_is_above_majority_and_preflight_passes() -> None:
    split = heldout_stats("proteins")
    assert split["n_val"] == 223
    assert ruler_for("proteins")[2] > split["majority"]
    result = audit(PLAN, STORE)
    assert result["passed"], result["refusals"]


def test_positive_controls_exist_above_each_graph_bar() -> None:
    rows = list(load(STORE, unique=False))
    for task in ("graph_classification", "proteins"):
        _, _, bar = ruler_for(task)
        above = [
            r
            for r in rows
            if r["task"] == task
            and r["status"] == "ok"
            and r["metrics"].get("val_acc", 0) > bar
        ]
        assert above, f"no positive control above {task} bar {bar}"
    majority = heldout_stats("proteins")["majority"]
    constant_majority = [
        r
        for r in rows
        if r["task"] == "proteins"
        and r["status"] == "ok"
        and abs(r["metrics"].get("val_acc", 0) - majority) < 1e-9
    ]
    assert constant_majority, "baseline rows must exist to prove the bar refuses them"
    assert all(
        r["metrics"]["val_acc"] <= ruler_for("proteins")[2] for r in constant_majority
    )
