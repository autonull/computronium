"""``Schedule.continual_tasks``: segmented continual training (TODO135).

One training path, segmented: a continual cell trains the task's
declared sub-tasks in order on one composed system through
``evaluate_cell``, measuring the accuracy matrix between segments.
The transfer/forgetting summaries are the continual runner's own
definitions, shared from ``core.continual.metrics``.
"""

import pytest

from computronium.experiment.kernel.evaluate import EvaluationError, evaluate_cell
from computronium.experiment.schema.coordinate import Schedule
from computronium.experiment.schema.record import FailureCause
from computronium.measure.systems import coordinate_for

_AXES = {
    "substrate": "digital",
    "geometry": "feedforward",
    "dynamics": "instantaneous",
    "plasticity": "null",
    "credit": "gradient",
    "update": "euclidean",
}


def _schedule(task_id: str, continual_tasks: int) -> Schedule:
    return Schedule(
        fidelity="L0",
        seed=0,
        n_seeds=1,
        epochs=1,
        batch_limit=4,
        budget_id="continual_lock",
        task_id=task_id,
        batch_size=32,
        device="cpu",
        deterministic=True,
        continual_tasks=continual_tasks,
    )


@pytest.mark.timeout(300)
def test_a_continual_cell_measures_its_accuracy_matrix() -> None:
    coordinate = coordinate_for(_AXES, "split_mnist", device="cpu")
    evaluation = evaluate_cell(coordinate, _schedule("split_mnist", 2))
    metrics = evaluation.metrics

    assert evaluation.epochs_completed == 2
    entries = {key: metrics[key] for key in metrics if key.startswith("cl_acc_")}
    assert set(entries) == {"cl_acc_0_0", "cl_acc_0_1", "cl_acc_1_1"}
    assert all(0.0 <= value <= 1.0 for value in entries.values())
    # The summaries are the shared definitions over the measured matrix.
    assert metrics["backward_transfer"] == entries["cl_acc_0_1"] - entries["cl_acc_0_0"]
    assert metrics["avg_forgetting"] == pytest.approx(
        (max(entries["cl_acc_0_0"], entries["cl_acc_0_1"]) - entries["cl_acc_0_1"]) / 2
    )
    assert metrics["last_task_acc"] == entries["cl_acc_1_1"] == metrics["val_acc"]
    assert metrics["mean_final_acc"] == pytest.approx(
        (entries["cl_acc_0_1"] + entries["cl_acc_1_1"]) / 2
    )
    assert not evaluation.nonfinite_metrics


def test_continual_tasks_on_a_plain_task_is_an_illegal_refusal() -> None:
    coordinate = coordinate_for(_AXES, "xor", device="cpu")
    with pytest.raises(EvaluationError) as exc:
        evaluate_cell(coordinate, _schedule("xor", 2))
    assert exc.value.cause == FailureCause.ILLEGAL


def test_continual_tasks_are_part_of_the_measurement() -> None:
    coordinate = coordinate_for(_AXES, "xor", device="cpu")
    plain = _schedule("xor", 0)
    continual = _schedule("xor", 2)

    assert coordinate.measurement_key(plain) != coordinate.measurement_key(continual)
    assert Schedule.from_dict(plain.to_dict()) == plain
    assert Schedule.from_dict(continual.to_dict()) == continual
