"""TODO136 F7 rung benchmark (measured 2026-12-12, this machine).

Like-for-like rung comparison at fixed coordinate x seed: the digits
feedforward+gradient cell on CUDA under backend=reference vs
backend=kernel vs backend=auto (the rung the cell actually ran is
recorded in the evaluation params), plus the compiled-settle variant
(energy_minimization with the compiled flag) against its eager twin
on CPU. Outcome parity is the contract (kernel attach is parity-gated
in evaluate_cell); walltime is the question.

Method notes (measured confounds, 2026-12-12):
- The composed euclidean update carries momentum 0.9 at starting
  settings, and the kernel rung refuses momentum outright — kernel
  rows therefore set update.momentum=0.0 explicitly.
- A tiny warmup cell runs first so CUDA context / compile caches do
  not land in the first timed row; the compiled-settle pair runs in
  both orders' favour by timing eager, compiled, then eager again.
- Schedule.batch_size is not honored by the digits trainer path
  (batch32 and batch256 gave bit-identical metrics), so the size
  axis here is epochs, not batch size.

Run: uv run python scripts/probes/todo136_kernel_rung_bench.py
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
        budget_id="f7_bench",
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
    _run("cuda momentum0   reference ep2", no_momentum, _schedule("reference"))
    _run("cuda momentum0   kernel    ep2", no_momentum, _schedule("kernel"))
    _run("cuda momentum0   auto      ep2", no_momentum, _schedule("auto"))
    _run(
        "cuda momentum0   reference ep8", no_momentum, _schedule("reference", epochs=8)
    )
    _run("cuda momentum0   kernel    ep8", no_momentum, _schedule("kernel", epochs=8))

    settle_base = coordinate_for(
        {
            "substrate": "digital",
            "geometry": "feedforward",
            "dynamics": "energy_minimization",
            "plasticity": "null",
            "credit": "gradient",
            "update": "euclidean",
        },
        "digits",
        device="cpu",
    )
    compiled = replace(
        settle_base,
        params={**settle_base.params, "dynamics.compiled": True},
    )
    _run(
        "cpu EM eager (1st)",
        settle_base,
        _schedule("auto", "cpu", epochs=1, batch_limit=8),
    )
    _run(
        "cpu EM compiled   ",
        compiled,
        _schedule("auto", "cpu", epochs=1, batch_limit=8),
    )
    _run(
        "cpu EM eager (2nd)",
        settle_base,
        _schedule("auto", "cpu", epochs=1, batch_limit=8),
    )
    _run(
        "cpu EM compiled   ",
        compiled,
        _schedule("auto", "cpu", epochs=1, batch_limit=8),
    )


if __name__ == "__main__":
    main()
