"""Continual task boundaries must consolidate the 6-axis update primitive."""

import pytest

from computronium.experiment.kernel.evaluate import evaluate_cell
from computronium.experiment.schema.coordinate import Schedule
from computronium.measure.systems import coordinate_for
from computronium.ontology.update import ElasticConsolidationUpdate


def _schedule(task_id: str, continual_tasks: int) -> Schedule:
    return Schedule(
        fidelity="L0",
        seed=0,
        n_seeds=1,
        epochs=1,
        batch_limit=4,
        budget_id="continual_boundary_lock",
        task_id=task_id,
        batch_size=32,
        device="cpu",
        deterministic=True,
        continual_tasks=continual_tasks,
    )


@pytest.mark.timeout(300)
def test_continual_boundary_consolidates_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []
    original = ElasticConsolidationUpdate.consolidate

    def counted(
        self: ElasticConsolidationUpdate, *args: object, **kwargs: object
    ) -> None:
        calls.append(1)
        original(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(ElasticConsolidationUpdate, "consolidate", counted)
    axes = {
        "substrate": "digital",
        "geometry": "feedforward",
        "dynamics": "instantaneous",
        "plasticity": "null",
        "credit": "gradient",
        "update": "elastic_consolidation",
    }
    coordinate = coordinate_for(axes, "split_mnist", device="cpu")
    evaluate_cell(coordinate, _schedule("split_mnist", 2))
    assert calls, "task boundaries never called update.consolidate()"
