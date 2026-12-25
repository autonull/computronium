"""``permuted_mnist`` is the second registered continual task."""

import pytest

from computronium.domains.factory import create_task
from computronium.experiment.kernel.evaluate import evaluate_cell
from computronium.experiment.registry.task_registry import get_task_registry
from computronium.experiment.schema.coordinate import Schedule
from computronium.measure.systems import coordinate_for, refusal_for


def _schedule(task_id: str, continual_tasks: int) -> Schedule:
    return Schedule(
        fidelity="L0",
        seed=0,
        n_seeds=1,
        epochs=1,
        batch_limit=4,
        budget_id="permuted_mnist_lock",
        task_id=task_id,
        batch_size=32,
        device="cpu",
        deterministic=True,
        continual_tasks=continual_tasks,
    )


@pytest.mark.timeout(300)
def test_permuted_mnist_is_registered_and_measures_continual_matrix() -> None:
    assert "permuted_mnist" in get_task_registry().task_ids()
    axes = {
        "substrate": "digital",
        "geometry": "feedforward",
        "dynamics": "instantaneous",
        "plasticity": "null",
        "credit": "gradient",
        "update": "euclidean",
    }
    coordinate = coordinate_for(axes, "permuted_mnist", device="cpu")
    assert refusal_for(coordinate, "permuted_mnist") is None
    evaluation = evaluate_cell(coordinate, _schedule("permuted_mnist", 2))
    entries = {key for key in evaluation.metrics if key.startswith("cl_acc_")}
    assert entries == {"cl_acc_0_0", "cl_acc_0_1", "cl_acc_1_1"}
    task = create_task("permuted_mnist", device="cpu", quick_mode=True)
    assert callable(getattr(task, "set_task", None))
