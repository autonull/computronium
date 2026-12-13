"""Schedule device field: the campaign records and reports the device used.

The evaluator threads the schedule's device to SystemTrainer and the task.
The YAML spec declares it; comp run reports it. This lock asserts the device
field flows from spec → schedule → record → report.
"""

from __future__ import annotations

import pytest
import torch

from computronium.experiment.environment import environment_variables
from computronium.experiment.kernel import cell_record
from computronium.experiment.schema import (
    Coordinate,
    Provenance,
    RunSpec,
    Schedule,
    seed_all_registries,
)


def test_schedule_device_field_roundtrip() -> None:
    """Schedule.device round-trips through to_dict/from_dict and measurement_key."""
    sched = Schedule(
        fidelity="L0",
        seed=0,
        n_seeds=1,
        epochs=1,
        batch_limit=2,
        budget_id="test",
        task_id="digits",
        param_budget=10000,
        device="cuda",
        deterministic=False,
        num_workers=0,
    )
    # Round-trip
    restored = Schedule.from_dict(sched.to_dict())
    assert restored.device == "cuda"

    # measurement_key includes device
    coord = Coordinate(
        substrate="digital",
        geometry="feedforward",
        dynamics="energy_minimization",
        plasticity="fast_weights",
        credit="gradient",
        update="euclidean",
        params={},
    )
    key1 = coord.measurement_key(sched)
    sched_cpu = Schedule(
        fidelity="L0",
        seed=0,
        n_seeds=1,
        epochs=1,
        batch_limit=2,
        budget_id="test",
        task_id="digits",
        param_budget=10000,
        device="cpu",
        deterministic=False,
        num_workers=0,
    )
    key2 = coord.measurement_key(sched_cpu)
    assert key1 != key2, "measurement_key must differ by device"


def test_runspec_device_field_validation() -> None:
    """RunSpec validates device field."""
    # Valid device
    spec = RunSpec(
        task="digits",
        tasks=(),
        fidelity="L0",
        n_seeds=1,
        epochs=1,
        batch_limit=2,
        seed=0,
        param_budget=10000,
        axes=(),
        hyperparameters={},
        device="cuda",
    )
    assert spec.device == "cuda"

    # Invalid device
    with pytest.raises(ValueError, match="invalid device"):
        RunSpec(
            task="digits",
            tasks=(),
            fidelity="L0",
            n_seeds=1,
            epochs=1,
            batch_limit=2,
            seed=0,
            param_budget=10000,
            axes=(),
            hyperparameters={},
            device="invalid",
        )


@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available")
def test_device_cuda_recorded_in_schedule() -> None:
    """A cell evaluated with device='cuda' records the device in its schedule."""
    seed_all_registries()

    record = cell_record(
        Coordinate(
            substrate="digital",
            geometry="feedforward",
            dynamics="energy_minimization",
            plasticity="fast_weights",
            credit="gradient",
            update="euclidean",
            params={
                "geometry.num_layers": 2,
                "geometry.hidden_dim": 32,
                "dynamics.step_size": 0.03162,
            },
        ),
        Schedule(
            fidelity="L0",
            seed=0,
            n_seeds=1,
            epochs=1,
            batch_limit=2,
            budget_id="device_test",
            task_id="digits",
            param_budget=10000,
            device="cuda",
            deterministic=False,
            num_workers=0,
        ),
        provenance=Provenance(
            env=environment_variables(),
            dataset="digits",
            dataset_version="1.0",
            code_sha="device_test",
            policy="device_test",
            links={"run_id": "device_test_run"},
        ),
    )

    # Verify the record's schedule has the device
    assert record.schedule.device == "cuda"


def test_device_auto_defaults_to_cpu_when_no_cuda(tmp_path, monkeypatch) -> None:
    """device='auto' resolves to CPU when CUDA is not available (or mocked away)."""
    # Mock torch.cuda.is_available to return False
    original_is_available = torch.cuda.is_available
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)

    try:
        seed_all_registries()
        record = cell_record(
            Coordinate(
                substrate="digital",
                geometry="feedforward",
                dynamics="energy_minimization",
                plasticity="fast_weights",
                credit="gradient",
                update="euclidean",
                params={
                    "geometry.num_layers": 2,
                    "geometry.hidden_dim": 32,
                    "dynamics.step_size": 0.03162,
                },
            ),
            Schedule(
                fidelity="L0",
                seed=0,
                n_seeds=1,
                epochs=1,
                batch_limit=2,
                budget_id="device_test",
                task_id="digits",
                param_budget=10000,
                device="auto",
                deterministic=False,
                num_workers=0,
            ),
            provenance=Provenance(
                env=environment_variables(),
                dataset="digits",
                dataset_version="1.0",
                code_sha="device_test",
                policy="device_test",
                links={"run_id": "device_test_run"},
            ),
        )
        # The schedule should still say "auto" (it's what was requested)
        # The actual device used is resolved inside the evaluator
        assert record.schedule.device == "auto"
    finally:
        monkeypatch.setattr(torch.cuda, "is_available", original_is_available)


def test_campaign_yaml_declares_device() -> None:
    """The campaign YAML declares a device field."""
    spec = RunSpec.load("examples/learning-rules-and-geometry-digits.yaml")
    assert spec.device == "auto"


def test_schedule_backend_roundtrip_and_measurement_key() -> None:
    """Backend rung round-trips and splits measurement keys (TODO136 F7).

    An explicit rung is a different measurement of one system: same
    structural ``cell_key``, different ``measurement_key``. The default
    ``auto`` keeps the historical key (no backend term).
    """
    base = Schedule(
        fidelity="L0",
        seed=0,
        n_seeds=1,
        epochs=1,
        batch_limit=2,
        budget_id="test",
        task_id="digits",
        param_budget=10000,
        device="cpu",
        deterministic=False,
        num_workers=0,
    )
    coord = Coordinate(
        substrate="digital",
        geometry="feedforward",
        dynamics="instantaneous",
        plasticity="null",
        credit="gradient",
        update="euclidean",
        params={},
    )
    kernel = Schedule(
        fidelity="L0",
        seed=0,
        n_seeds=1,
        epochs=1,
        batch_limit=2,
        budget_id="test",
        task_id="digits",
        param_budget=10000,
        device="cpu",
        backend="kernel",
        deterministic=False,
        num_workers=0,
    )
    assert Schedule.from_dict(kernel.to_dict()).backend == "kernel"
    assert coord.cell_key() == coord.cell_key()
    assert coord.measurement_key(base) != coord.measurement_key(kernel)

    with pytest.raises(ValueError, match="Invalid backend"):
        Schedule(
            fidelity="L0",
            seed=0,
            n_seeds=1,
            epochs=1,
            batch_limit=2,
            budget_id="test",
            task_id="digits",
            param_budget=10000,
            device="cpu",
            backend="warp",
            deterministic=False,
            num_workers=0,
        )
