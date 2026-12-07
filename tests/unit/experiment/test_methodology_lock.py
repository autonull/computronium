"""The methodology locks: a ruler per task, an unmeasured hypothesis, a share.

The 2026-12-07 hour cost 55% of its cells to the clock, 0 contrasts to a
missing reference and two "0.000" hero rows to a misread ruler. These locks
hold the fixes that keep the next session from paying them again.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from computronium.experiment.execution.limits import ExecutionLimits
from computronium.experiment.registry.loop import LoopConfig, LoopDriver
from computronium.experiment.schema.metrics import UnmeasuredObjectiveError


def _report_module():
    path = (
        Path(__file__).resolve().parents[3] / "scripts" / "probes" / "todo123_report.py"
    )
    spec = importlib.util.spec_from_file_location("todo123_report", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_regression_task_ruler_is_its_loss_not_accuracy() -> None:
    report = _report_module()
    assert report._ruler("pendulum_state") == "validation_loss"
    assert report._metric_key("validation_loss") == "val_loss"
    assert report._ruler("usps") == "validation_accuracy"
    assert report._metric_key("validation_accuracy") == "val_acc"


def test_a_gpu_share_is_one_workers_share() -> None:
    limits = ExecutionLimits.from_cli(cell_workers=3, gpu_memory_fraction=0.4)
    assert limits.gpu_memory_fraction == pytest.approx(1.0 / 3.0)
    single = ExecutionLimits.from_cli(cell_workers=1, gpu_memory_fraction=0.4)
    assert single.gpu_memory_fraction == pytest.approx(0.4)
    free = ExecutionLimits.from_cli(cell_workers=3)
    assert free.gpu_memory_fraction is None


def test_two_boxes_at_one_replicate_share_a_seed() -> None:
    """A matched box needs the same seed: the sequence is the replicate's."""
    from computronium.experiment.registry.seed import SeedContext

    context = SeedContext(11)
    first = context.replicate_seeds(3)
    second = SeedContext(11).replicate_seeds(3)
    assert first == second
    assert len(set(first)) == 3
    assert set(first) & set(context.confirmation_replicate_seeds(3)) == set()


def test_an_unmeasured_hypothesis_is_a_finding(tmp_path: Path) -> None:
    driver = LoopDriver(
        LoopConfig(
            store_path=tmp_path / "loop.duckdb",
            state_dir=tmp_path / "state",
            stages=("s6_train",),
            param_budget=10_000,
            policy="tpe",
        )
    )
    registry = driver._hypothesis_registry
    hypothesis = registry.list_all()[0]
    results: dict[str, str] = {}

    def _unmeasured(_hyp: object, _records: object) -> object:
        raise UnmeasuredObjectiveError("objective 'forgetting_rate' is unmeasured")

    driver._test_hypothesis = _unmeasured
    driver._filter_records_for_hypothesis = lambda _hyp, _records: [_sentinel()]
    driver._evaluate_single_hypothesis(hypothesis.id, [_sentinel()], results)
    assert results == {hypothesis.id: "unmeasured"}


class _sentinel:
    """One record-shaped stand-in: the hypothesis path reads no field of it."""
