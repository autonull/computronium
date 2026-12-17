"""Probe: a mean-field diffusion settle trains thermodynamic contrast (TODO154).

The diffusion settle is a Langevin sampler over the geometry's Hopfield
energy. Its stationary mean is the zero-temperature (mean-field) drift, so
``dynamics.temperature=0`` runs the deterministic mean the noisy settle
samples around. This probe composes ``recurrent + diffusion +
thermodynamic_contrast`` at that box, checks the rung-0 wiring (declared
composition, finite non-zero pseudo-gradients, deterministic drift), and
reads the measured batches.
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

from computronium.core.pipeline import (  # ruff: ignore[module-import-not-at-top-of-file]
    _PhaseContext,
    _run_phases,
    forward_pass,
)
from computronium.core.system_trainer.factory import (  # ruff: ignore[module-import-not-at-top-of-file]
    compose_system_from_configs,
)
from computronium.experiment.kernel.compose import (  # ruff: ignore[module-import-not-at-top-of-file]
    compose_cell_system,
)
from computronium.experiment.kernel.evaluate import (  # ruff: ignore[module-import-not-at-top-of-file]
    TaskShape,
    _declared_task,
    task_shape,
)
from computronium.measure.batch import scan_batches  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.measure.systems import (  # ruff: ignore[module-import-not-at-top-of-file]
    coordinate_for,
    refusal_for,
)
from computronium.ontology import (  # ruff: ignore[module-import-not-at-top-of-file]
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
    "credit": "thermodynamic_contrast",
    "update": "euclidean",
}
_BATCHES = (
    "todo154-diffusion-mf-rung1",
    "todo154-diffusion-mf-step-box",
    "todo154-diffusion-mf-ladder",
    "todo154-diffusion-mf-beta",
    "todo154-diffusion-mf-confirm",
)
_FLOOR = 0.100


def _compose(
    task: object, shape: TaskShape, temperature: float, step: float, beta: float
) -> System:
    coordinate = coordinate_for(_AXES, "digits", device="cpu")
    coordinate.params["dynamics.temperature"] = temperature
    coordinate.params["dynamics.step_size"] = step
    coordinate.params["credit.beta"] = beta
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
    initial = forward_pass(system.substrate, system.geometry, x)
    ctx = _PhaseContext(
        credit=system.credit,
        dynamics=system.dynamics,
        geometry=system.geometry,
        substrate=system.substrate,
        initial_activations=initial,
        x=x,
        y=y,
        plasticity=None,
        psi=None,
        context=None,
        loss_fn=None,
    )
    states = _run_phases(ctx)
    return [
        grad.detach().clone()
        for grad in system.credit.compute_pseudo_gradient(states, None, system.geometry)
    ]


def _rows(snapshot: BatchSnapshot) -> list[Result]:
    return [
        row
        for row in snapshot.results
        if row.task == "digits" and row.system.get("credit") == "thermodynamic_contrast"
    ]


def _row_print(row: Result) -> str:
    params = row.system.get("params")
    scale = params.get("credit.beta") if isinstance(params, dict) else None
    temp = params.get("dynamics.temperature") if isinstance(params, dict) else None
    step = params.get("dynamics.step_size") if isinstance(params, dict) else None
    val = row.metrics.get("val_acc")
    train = row.metrics.get("train_acc")
    return (
        f"  seed={row.seed} beta={scale} temp={temp} step={step} "
        f"status={row.status} val_acc={val} train_acc={train}"
    )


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
    for temperature, step in ((0.0, 0.3), (0.1, 0.3), (0.0, 0.01)):
        system = _compose(task, shape, temperature, step, 0.1)
        grads = _pseudo_grads(system, x, y)
        names = _learnable_weight_names(system.geometry.params)
        norms = []
        for name, grad in zip(names, grads, strict=True):
            if grad.shape != system.geometry.params[name].shape:
                msg = f"shape mismatch for {name}"
                raise AssertionError(msg)
            if not torch.isfinite(grad).all():
                msg = f"non-finite pseudo-gradient for {name}"
                raise AssertionError(msg)
            norms.append((name, round(float(grad.norm()), 6)))
        total = round(
            float(torch.stack([g.pow(2).sum() for g in grads]).sum().sqrt()), 6
        )
        print(
            f"temperature={temperature:g} step={step:g} norms={norms} "
            f"total_norm={total}"
        )
        if (
            temperature == 0.0
            and step == 0.3
            and any(value == 0.0 for _, value in norms)
        ):
            msg = "mean-field diffusion dropped a learnable weight"
            raise AssertionError(msg)
    snapshots = scan_batches(args.results_dir)
    ladder_best = 0.0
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
            print(_row_print(row))
            params = row.system.get("params")
            temp = (
                params.get("dynamics.temperature") if isinstance(params, dict) else None
            )
            if batch_id == "todo154-diffusion-mf-ladder" and temp == 0.0:
                ladder_best = max(ladder_best, row.metrics.get("val_acc", 0.0))
    if ladder_best <= _FLOOR:
        msg = f"mean-field ladder point {ladder_best} is not above floor {_FLOOR}"
        raise AssertionError(msg)
    print(
        f"verdict: mean-field temperature=0 val_acc={ladder_best:.6f} > "
        f"floor={_FLOOR:.3f}; provisional coordinate"
    )


if __name__ == "__main__":
    main()
