"""TODO137 kernel-momentum benchmark (measured 2026-12-12, this machine).

Like-for-like rung comparison at fixed coordinate x seed: the digits
feedforward+gradient cell on CUDA at the starting euclidean momentum 0.9
under backend=reference vs backend=kernel vs backend=auto, epochs 2 and
8, plus a momentum=0 kernel ep8 anchor (the TODO136 F7 row). The rung
actually run is recorded in the evaluation params; outcome parity with
the reference trajectory is the contract, walltime is the question.

Run: uv run python scripts/probes/todo137_kernel_momentum_bench.py
"""

from __future__ import annotations

import time
from dataclasses import replace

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
        f"val_loss={evaluation.metrics.get('val_loss', float('nan')):.4f} "
        f"requested={evaluation.params.get('backend_requested')} "
        f"rung={evaluation.params.get('backend_rung')}"
    )


def _schedule(
    backend: str = "auto",
    device: str = "cuda",
    epochs: int = 2,
    batch_limit: int = 0,
) -> Schedule:
    return Schedule(
        fidelity="L1",
        seed=0,
        n_seeds=1,
        epochs=epochs,
        batch_limit=batch_limit,
        budget_id="todo137_bench",
        task_id="digits",
        batch_size=32,
        device=device,
        backend=backend,
        deterministic=True,
    )


def main() -> None:
    base = coordinate_for(
        {
            "substrate": "digital",
            "geometry": "feedforward",
            "dynamics": "instantaneous",
            "plasticity": "null",
            "credit": "gradient",
            "update": "euclidean",
        },
        "digits",
        device="cuda",
    )
    no_momentum = replace(base, params={**base.params, "update.momentum": 0.0})

    # Warmup: CUDA context, task setup, compose caches.
    _run(
        "cuda warmup (untimed row follows)",
        base,
        _schedule("reference", epochs=1, batch_limit=1),
    )

    _run("cuda momentum0.9 reference ep2", base, _schedule("reference"))
    _run("cuda momentum0.9 kernel    ep2", base, _schedule("kernel"))
    _run("cuda momentum0.9 auto      ep2", base, _schedule("auto"))
    _run("cuda momentum0.9 reference ep8", base, _schedule("reference", epochs=8))
    _run("cuda momentum0.9 kernel    ep8", base, _schedule("kernel", epochs=8))
    _run("cuda momentum0.9 auto      ep8", base, _schedule("auto", epochs=8))
    _run("cuda momentum0   kernel    ep8", no_momentum, _schedule("kernel", epochs=8))


if __name__ == "__main__":
    main()
