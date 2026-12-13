"""TODO137 Phase 12 focused bench: PC/TP/FA kernel walls after wiring.

Re-runs the families whose short-cell wall regressed when their bound
steps started launching triton kernels, in a fresh process (triton
disk cache warm from the wiring test suites). Compares backend=reference
vs backend=kernel at momentum 0.9, epochs 2, digits/CUDA.

Run: uv run python scripts/probes/todo137_phase12_bench.py
"""

from __future__ import annotations

import time

from computronium.experiment.kernel.evaluate import evaluate_cell
from computronium.experiment.schema.coordinate import Schedule
from computronium.measure.systems import coordinate_for


def _run(label: str, coordinate, schedule: Schedule) -> None:
    started = time.monotonic()
    evaluation = evaluate_cell(coordinate, schedule)
    wall = time.monotonic() - started
    print(
        f"{label}: wall={wall:.2f}s "
        f"val_acc={evaluation.metrics.get('val_acc', float('nan')):.4f} "
        f"requested={evaluation.params.get('backend_requested')} "
        f"rung={evaluation.params.get('backend_rung')}"
    )


def _schedule(backend: str) -> Schedule:
    return Schedule(
        fidelity="L1",
        seed=0,
        n_seeds=1,
        epochs=2,
        batch_limit=0,
        budget_id="todo137_phase12",
        task_id="digits",
        batch_size=32,
        device="cuda",
        backend=backend,
        deterministic=True,
    )


def _coordinate(**axes: str):
    return coordinate_for(
        {
            "substrate": "digital",
            "geometry": "feedforward",
            "dynamics": "instantaneous",
            "plasticity": "null",
            "credit": "gradient",
            "update": "euclidean",
            **axes,
        },
        "digits",
        device="cuda",
    )


def main() -> None:
    cells = [
        ("fa", _coordinate(credit="random_projections")),
        (
            "pc",
            _coordinate(dynamics="predictive_settling", credit="local_goodness"),
        ),
        (
            "tp",
            _coordinate(dynamics="predictive_settling", credit="target_inversion"),
        ),
    ]
    for label, coordinate in cells:
        _run(f"{label}/digits reference ep2", coordinate, _schedule("reference"))
        _run(f"{label}/digits kernel    ep2", coordinate, _schedule("kernel"))


if __name__ == "__main__":
    main()
