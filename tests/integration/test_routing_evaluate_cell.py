"""A routing-geometry cell trains on the one training path (TODO135)."""

import pytest

from computronium.experiment.kernel.evaluate import evaluate_cell
from computronium.experiment.schema.coordinate import Schedule
from computronium.measure.systems import coordinate_for

_AXES = {
    "substrate": "digital",
    "geometry": "routing",
    "dynamics": "instantaneous",
    "plasticity": "null",
    "credit": "gradient",
    "update": "euclidean",
}


@pytest.mark.timeout(300)
def test_a_routing_cell_trains_through_evaluate_cell() -> None:
    coordinate = coordinate_for(_AXES, "xor", device="cpu")
    evaluation = evaluate_cell(
        coordinate,
        Schedule(
            fidelity="L0",
            seed=0,
            n_seeds=1,
            epochs=1,
            batch_limit=4,
            budget_id="routing_lock",
            task_id="xor",
            batch_size=32,
            device="cpu",
            deterministic=True,
        ),
    )
    assert evaluation.epochs_completed == 1
    assert 0.0 <= evaluation.metrics["val_acc"] <= 1.0
    assert not evaluation.nonfinite_metrics
