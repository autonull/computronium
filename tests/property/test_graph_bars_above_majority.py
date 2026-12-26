"""Every graph pass bar sits strictly above its stratified held-out majority."""

from __future__ import annotations

import json
from pathlib import Path

from computronium.measure.systems import ruler_for
from scripts.preflight import heldout_stats

PLAN = Path("results/plan/todo170")


def _graph_tasks() -> list[str]:
    from computronium.experiment.registry.task_registry import get_task_registry

    return sorted(
        task
        for task in get_task_registry().task_ids()
        if "graph_classification" in get_task_registry().get(task).tags
    )


def test_graph_bars_strictly_above_majority() -> None:
    tasks = _graph_tasks()
    assert tasks == ["graph_classification", "proteins"]
    for task in tasks:
        _, _, bar = ruler_for(task)
        split = heldout_stats(task)
        assert bar is not None
        assert bar > split["majority"], (
            f"{task}: bar {bar} <= majority {split['majority']}"
        )


def test_graph_confirm_margins_resolve_one_graph() -> None:
    plan = json.loads((PLAN / "preregistration.json").read_text(encoding="utf-8"))
    splits = {task: heldout_stats(task) for task in _graph_tasks()}
    confirms = [
        s for s in plan["stages"] if s["kind"] == "confirm" and s["task"] in splits
    ]
    assert len(confirms) >= 4
    for stage in confirms:
        split = splits[stage["task"]]
        assert stage["margin"] >= split["resolution"]
        assert stage["margin"] >= max(0.01, split["resolution"])
