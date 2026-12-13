"""TODO137 per-family kernel-momentum benchmark (measured 2026-12-12).

For each newly declaring family, the cell that carries its claim runs on
CUDA at the starting euclidean momentum 0.9 under backend=reference vs
backend=kernel (epochs 2): pepita on cifar10 (the TODO136 M5b cell), FA
(random_projections) on digits, PC (predictive_settling +
local_goodness) on digits, FF (local_goodness) on digits, TP
(predictive_settling + target_inversion) on digits — TP added 2026-12-13
(TODO137 Phase 4) once its cell composed and its bound step reproduced
the reference step; Hebbian (temporal_trace) on digits added 2026-12-13
(TODO137 Phase 5) — at the starting equal gains both steps are zero and
the parity gate's zero-vs-zero agreement keeps the rung; MEP (routing +
gradient) on digits added 2026-12-13 (TODO137 Phase 6) once its NaN
(beta threading) was fixed and its bound step reproduced the reference
step; EqProp (energy_minimization + thermodynamic_contrast) on digits
added 2026-12-13 (TODO137 Phase 7) once its bound step reproduced the
reference settle + contrast step; SNN (spike_integration +
temporal_trace) on digits added 2026-12-13 (TODO137 Phase 8) once its
bound settle + timing-STDP step reproduced the reference (both inert
at starting gains on digits — zero spikes, zero step). The rung
actually run is recorded in the evaluation params; walltime and val_acc
comparability are the questions. The SNN cell is inert at starting
settings on digits (TODO136 F9/F10, TODO137 Phase 8 diag: zero spikes
at init scale, identical zero step both rungs).

Run: uv run python scripts/probes/todo137_kernel_families_bench.py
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


def _schedule(backend: str, task: str, epochs: int = 2) -> Schedule:
    return Schedule(
        fidelity="L1",
        seed=0,
        n_seeds=1,
        epochs=epochs,
        batch_limit=0,
        budget_id="todo137_families",
        task_id=task,
        batch_size=32,
        device="cuda",
        backend=backend,
        deterministic=True,
    )


def _coordinate(task: str, **axes: str):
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
        task,
        device="cuda",
    )


def main() -> None:
    cells = [
        ("pepita/cifar10", _coordinate("cifar10", credit="pepita"), "cifar10"),
        (
            "fa/digits",
            _coordinate("digits", credit="random_projections"),
            "digits",
        ),
        (
            "ff/digits",
            _coordinate("digits", credit="local_goodness"),
            "digits",
        ),
        (
            "pc/digits",
            _coordinate(
                "digits",
                dynamics="predictive_settling",
                credit="local_goodness",
            ),
            "digits",
        ),
        (
            "tp/digits",
            _coordinate(
                "digits",
                dynamics="predictive_settling",
                credit="target_inversion",
            ),
            "digits",
        ),
        (
            "hebbian/digits",
            _coordinate("digits", credit="temporal_trace"),
            "digits",
        ),
        (
            "mep/digits",
            _coordinate("digits", plasticity="routing"),
            "digits",
        ),
        (
            "eqprop/digits",
            _coordinate(
                "digits",
                dynamics="energy_minimization",
                credit="thermodynamic_contrast",
            ),
            "digits",
        ),
        (
            "snn/digits",
            _coordinate(
                "digits",
                dynamics="spike_integration",
                credit="temporal_trace",
            ),
            "digits",
        ),
    ]
    for label, coordinate, task in cells:
        _run(f"{label} reference ep2", coordinate, _schedule("reference", task))
        _run(f"{label} kernel    ep2", coordinate, _schedule("kernel", task))


if __name__ == "__main__":
    main()
