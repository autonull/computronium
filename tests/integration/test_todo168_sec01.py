"""SEC-01: whole-store coverage enumerates all 36 registered tasks."""

from __future__ import annotations

import pytest

from computronium.experiment.registry.task_registry import get_task_registry
from computronium.measure.batch import scan_batches
from computronium.measure.report import coverage_entries

pytestmark = pytest.mark.timeout(300)


def test_coverage_entries_all_tasks() -> None:
    tasks = list(get_task_registry().task_ids())
    assert len(tasks) == 36
    entries = coverage_entries(scan_batches("results/exp"), tasks)
    assert {e["task"] for e in entries} == set(tasks)
