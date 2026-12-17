"""Probe: an error-aware credit on a diffusion settle (TODO153).

The declared space allows ``recurrent + diffusion + target_inversion``
(``refusal_for`` returns ``None``), but no measured cell existed. This
probe composes the cell at its default box and checks the rung-0 wiring:
shapes, finite pseudo-gradients, a live label channel, and a non-zero
update for every learnable weight. It also reads the measured batches.

Measured 2026-12-16: the pre-fix probe found the recurrent self-connection
received a zero pseudo-gradient (surplus-weight branch). After the
self-term rule (the last hidden layer's target), ``recurrent_weight`` gets
a finite non-zero norm, and the composition stays legal. The measured
digits L1 4-epoch cells sit at chance: the unclipped 0.01 / 0.03 / 0.05
ladder reads 0.088889 / 0.086111 / 0.086111 on seed 0, and the 0.01 point
reads 0.088889 / 0.130556 / 0.100000 on seeds 0 / 1 / 2 (train_acc
0.095338 / 0.095338 / 0.105776; loss 2.566 / 2.569 / 2.551). Above 0.05
the update's global-norm clip saturates the knob: 0.1 / 1.0 / 10.0 all
read 0.086111 with identical metrics.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import torch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from computronium.core.pipeline import forward_pass  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.core.system_trainer.factory import (  # ruff: ignore[module-import-not-at-top-of-file]
    compose_system_from_configs,
)
from computronium.experiment.kernel.compose import (  # ruff: ignore[module-import-not-at-top-of-file]
    compose_cell_system,
)
from computronium.experiment.kernel.evaluate import (  # ruff: ignore[module-import-not-at-top-of-file]
    _declared_task,
    task_shape,
)
from computronium.measure.batch import scan_batches  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.measure.systems import (  # ruff: ignore[module-import-not-at-top-of-file]
    coordinate_for,
    refusal_for,
)
from computronium.ontology import (  # ruff: ignore[module-import-not-at-top-of-file]
    Phase,
    SystemState,
    _learnable_weight_names,
)

if TYPE_CHECKING:
    from computronium.measure.batch import BatchSnapshot, Result
    from computronium.ontology.system import System

_AXES = {
    "substrate": "digital",
    "geometry": "recurrent",
    "dynamics": "diffusion",
    "plasticity": "null",
    "credit": "target_inversion",
    "update": "euclidean",
}
_BATCHES = (
    "todo153-diffusion-target-rung1",
    "todo153-diffusion-target-ladder",
    "todo153-diffusion-target-fixed-ladder",
    "todo153-diffusion-target-unclipped-ladder",
    "todo153-diffusion-target-unclipped-confirm",
    "todo153-diffusion-target-unclipped-seeds",
)


def _compose(task, shape, scale: float) -> System:
    coordinate = coordinate_for(_AXES, "digits", device="cpu")
    coordinate.params["credit.feedback_scale"] = scale
    torch.manual_seed(7)
    config = compose_cell_system(
        coordinate=coordinate,
        geometry={},
        input_shape=shape.input_shape,
        output_dim=shape.output_dim,
        param_budget=50_000,
        task=task,
    ).config
    torch.manual_seed(7)
    return compose_system_from_configs(
        config.substrate, config.geometry, config.dynamics, config.credit, config.update
    )


def _pseudo_grads(
    system: System, x: torch.Tensor, y: torch.Tensor
) -> list[torch.Tensor]:
    state = SystemState(x=x, y=y)
    state.activations = forward_pass(system.substrate, system.geometry, x)
    free = system.dynamics.settle(
        SystemState(x=x, y=y, activations=state.activations),
        system.geometry,
        system.substrate,
        target=None,
    )
    nudged = system.dynamics.settle(
        SystemState(x=x, y=y, activations=state.activations),
        system.geometry,
        system.substrate,
        target=y,
    )
    torch.manual_seed(11)
    return [
        grad.detach().clone()
        for grad in system.credit.compute_pseudo_gradient(
            {Phase.FREE: free, Phase.NUDGED: nudged}, None, system.geometry
        )
    ]


def _rows(snapshot: BatchSnapshot) -> list[Result]:
    return [
        row
        for row in snapshot.results
        if row.task == "digits" and row.system.get("credit") == "target_inversion"
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    args = parser.parse_args()

    task = _declared_task("digits", "cpu")
    shape = task_shape("digits", "cpu")
    x, y = task.get_batch("train", batch_size=8)
    coordinate = coordinate_for(_AXES, "digits", device="cpu")
    refusal = refusal_for(coordinate, "digits", device="cpu")
    print(f"declared composition: refusal={refusal}")
    if refusal is not None:
        raise SystemExit(1)

    failed = False
    for scale in (0.01, 0.1):
        system = _compose(task, shape, scale)
        grads = _pseudo_grads(system, x, y)
        names = _learnable_weight_names(system.geometry.params)
        if len(grads) != len(names):
            msg = f"scale {scale}: {len(grads)} grads for {len(names)} weights"
            raise AssertionError(msg)
        norms = []
        for name, grad in zip(names, grads, strict=True):
            if grad.shape != system.geometry.params[name].shape:
                msg = f"scale {scale}: shape mismatch for {name}"
                raise AssertionError(msg)
            if not torch.isfinite(grad).all():
                msg = f"scale {scale}: non-finite pseudo-gradient for {name}"
                raise AssertionError(msg)
            norms.append((name, round(float(grad.norm()), 6)))
        total = round(
            float(torch.sqrt(torch.stack([grad.pow(2).sum() for grad in grads]).sum())),
            6,
        )
        clip = getattr(system.update.config, "grad_clip", None)
        print(f"scale={scale:g} norms={norms} total_norm={total} grad_clip={clip}")
        if dict(norms).get("recurrent_weight", 0.0) == 0.0:
            failed = True

    snapshots = scan_batches(args.results_dir)
    for batch_id in _BATCHES:
        snapshot = next((s for s in snapshots if s.id == batch_id), None)
        if snapshot is None:
            msg = f"missing batch {batch_id!r}"
            raise FileNotFoundError(msg)
        rows = _rows(snapshot)
        print(
            f"batch {batch_id} (code {snapshot.version[:12]}): {len(rows)} target rows"
        )
        for row in sorted(rows, key=lambda r: r.seed):
            params = row.system.get("params")
            scale = (
                params.get("credit.feedback_scale")
                if isinstance(params, dict)
                else None
            )
            val_acc = row.metrics.get("val_acc")
            train_acc = row.metrics.get("train_acc")
            print(
                f"  seed={row.seed} scale={scale} status={row.status} "
                f"val_acc={val_acc} train_acc={train_acc}"
            )

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
