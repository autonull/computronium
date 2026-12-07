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
    driver._filter_records_for_hypothesis = lambda _hyp, _records: [_Sentinel()]
    driver._evaluate_single_hypothesis(hypothesis.id, [_Sentinel()], results)
    assert results == {hypothesis.id: "unmeasured"}


class _Sentinel:
    """One record-shaped stand-in: the hypothesis path reads no field of it."""


def test_the_explore_spec_declares_the_reference_box(tmp_path: Path) -> None:
    """R2: the loop's explore cycle pairs every cell against the base box."""
    from computronium.experiment.schema import StructuralAxis

    driver = LoopDriver(
        LoopConfig(
            store_path=tmp_path / "loop.duckdb",
            state_dir=tmp_path / "state",
            stages=("s6_train",),
            param_budget=10_000,
            policy="round_robin_grid",
            substrate="digital",
        )
    )
    axes = driver._explore_axes()
    spec = driver._build_spec("digits", "explore", 0, axes, master_seed=1)
    assert set(spec.reference) == {axis.value for axis in StructuralAxis}
    assert spec.reference == {
        "substrate": "digital",
        "geometry": "feedforward",
        "dynamics": "instantaneous",
        "plasticity": "null",
        "credit": "gradient",
        "update": "euclidean",
    }
    exploit = driver._build_spec("digits", "exploit", 1, axes, master_seed=1)
    assert exploit.reference == {}


def test_the_reference_is_not_a_frontier_proposal() -> None:
    """R2: the control is the ruler every treatment pairs against."""
    from types import SimpleNamespace

    from computronium.experiment.registry.loop import _is_reference

    reference = {
        "substrate": "digital",
        "geometry": "feedforward",
        "dynamics": "instantaneous",
        "plasticity": "null",
        "credit": "gradient",
        "update": "euclidean",
    }
    assert _is_reference(SimpleNamespace(**reference), reference)
    treatment = SimpleNamespace(**{**reference, "credit": "random_projections"})
    assert not _is_reference(treatment, reference)


def test_a_checkpoint_registry_does_not_outlive_its_store(tmp_path: Path) -> None:
    """R9: the registry is built from the cycle's store, not cached on the driver."""
    from computronium.experiment.evidence.store import RecordStore, StoreConfig

    driver = LoopDriver(
        LoopConfig(
            store_path=tmp_path / "loop.duckdb",
            state_dir=tmp_path / "state",
            stages=("s6_train",),
            param_budget=10_000,
            policy="round_robin_grid",
        )
    )
    assert not hasattr(driver, "_model_registry")
    for _ in range(2):
        with RecordStore(StoreConfig(path=tmp_path / "loop.duckdb")) as store:
            driver._register_model_checkpoints(store, [])


def test_the_frontier_reads_one_task_with_its_reference() -> None:
    """R11: the frontier is one ruler and one task, not a top across tasks."""
    report = _report_module()
    rows = [
        {"task": "digits", "credit": "gradient", "val_acc": 0.9, "param_count": 10},
        {
            "task": "digits",
            "credit": "target_inversion",
            "val_acc": 0.95,
            "param_count": 12,
        },
        {"task": "usps", "credit": "gradient", "val_acc": 0.99, "param_count": 8},
        {
            "task": "wine",
            "credit": "target_inversion",
            "val_acc": 0.99,
            "param_count": 9,
        },
    ]
    assert report._frontier_task(rows) == "digits"


def test_the_loop_export_writes_the_repo_ledger(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R6: the export writes ``ceec/ceec.sqlite3``, never the package's ledger."""
    from computronium.experiment.evidence.ceec_export import _get_ceec_ledger_path

    root = Path(__file__).resolve().parents[3]
    monkeypatch.chdir(root)
    monkeypatch.delenv("CEEC_LEDGER_PATH", raising=False)
    monkeypatch.delenv("CEEC_ARTIFACTS_DIR", raising=False)
    path, artifacts = _get_ceec_ledger_path()
    assert path is not None and artifacts is not None
    assert path == Path("ceec/ceec.sqlite3")
    assert "packages" not in path.parts


def test_a_failed_cell_names_its_box_fidelity_and_phase() -> None:
    """R5: a timeout record says which box, fidelity and phase it died in."""
    from computronium.experiment.kernel.evaluate import (
        EvaluationError,
        cell_record,
    )
    from computronium.experiment.schema import Coordinate, Provenance, Schedule

    coordinate = Coordinate(
        substrate="digital",
        geometry="feedforward",
        dynamics="instantaneous",
        plasticity="null",
        credit="gradient",
        update="euclidean",
        params={"update.step_size": 0.01},
    )
    schedule = Schedule(
        fidelity="L0",
        seed=3,
        n_seeds=1,
        epochs=1,
        batch_limit=2,
        budget_id="L0_initial",
        task_id="digits",
    )
    provenance = Provenance(
        env={},
        dataset="digits",
        dataset_version="1.0",
        code_sha="test",
        policy="test",
        links={},
    )

    def _fail(*_args: object, **_kwargs: object) -> None:
        raise EvaluationError("timeout", "deadline", context={"phase": "evaluate"})

    import computronium.experiment.kernel.evaluate as kernel

    original = kernel.evaluate_cell
    kernel.evaluate_cell = _fail
    try:
        record = cell_record(coordinate, schedule, provenance)
    finally:
        kernel.evaluate_cell = original

    payload = record.payload
    assert payload["cause"] == "timeout"
    assert payload["fidelity"] == "L0"
    assert payload["phase"] == "evaluate"
    assert payload["seed"] == 3
    assert payload["box"]["credit"] == "gradient"
    assert payload["box"] == {
        "substrate": "digital",
        "geometry": "feedforward",
        "dynamics": "instantaneous",
        "plasticity": "null",
        "credit": "gradient",
        "update": "euclidean",
    }
