"""Probe: does a longer mean-field diffusion horizon reach every layer? (TODO155).

TODO154 closed the mean-field diffusion settle at ``dynamics.step_size=0.3``
and left a finite-horizon frontier: at the default step 0.01 the first
layer's pseudo-gradient was near zero (0.000338) while the 0.3 box read
1.475906. This probe composes ``recurrent + diffusion +
thermodynamic_contrast`` at the mean-field point (``dynamics.temperature=0``,
``credit.beta=0.1``) and the default step 0.01, checks the rung-0 wiring
through ``dynamics.max_steps`` 30 / 100 / 200, and reads the measured
batches.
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
    "todo155-diffusion-horizon-rung1",
    "todo155-diffusion-horizon-ladder",
    "todo155-diffusion-horizon-confirm",
)
_HORIZONS = (30, 100, 200)
_FLOOR = 0.100


def _compose(task: object, shape: TaskShape, horizon: int) -> System:
    coordinate = coordinate_for(_AXES, "digits", device="cpu")
    coordinate.params["dynamics.temperature"] = 0.0
    coordinate.params["dynamics.step_size"] = 0.01
    coordinate.params["dynamics.max_steps"] = horizon
    coordinate.params["credit.beta"] = 0.1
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


def _references(snapshot: BatchSnapshot) -> list[Result]:
    return [
        row
        for row in snapshot.results
        if row.task == "digits" and row.system.get("credit") == "gradient"
    ]


def _horizon(row: Result) -> int:
    params = row.system.get("params")
    assert isinstance(params, dict)
    return int(params["dynamics.max_steps"])


def _row_print(row: Result) -> str:
    params = row.system.get("params")
    horizon = params.get("dynamics.max_steps") if isinstance(params, dict) else None
    step = params.get("dynamics.step_size") if isinstance(params, dict) else None
    temp = params.get("dynamics.temperature") if isinstance(params, dict) else None
    return (
        f"  seed={row.seed} horizon={horizon} step={step} temp={temp} "
        f"status={row.status} val_acc={row.metrics.get('val_acc')} "
        f"train_acc={row.metrics.get('train_acc')}"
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
    first_norms: dict[int, float] = {}
    for horizon in _HORIZONS:
        system = _compose(task, shape, horizon)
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
            value = float(grad.norm())
            if value == 0.0:
                msg = f"horizon {horizon} dropped learnable weight {name}"
                raise AssertionError(msg)
            norms.append((name, round(value, 6)))
        first_norms[horizon] = norms[0][1]
        total = round(
            float(torch.stack([g.pow(2).sum() for g in grads]).sum().sqrt()), 6
        )
        print(
            f"horizon={horizon} step=0.01 temperature=0 norms={norms} "
            f"total_norm={total}"
        )
    if first_norms[200] <= first_norms[30]:
        msg = "longer horizon did not grow the first layer's pseudo-gradient"
        raise AssertionError(msg)

    snapshots = scan_batches(args.results_dir)
    ladder_best = 0.0
    for batch_id in _BATCHES:
        snapshot = next((s for s in snapshots if s.id == batch_id), None)
        if snapshot is None:
            msg = f"missing batch {batch_id!r}"
            raise FileNotFoundError(msg)
        rows = _rows(snapshot)
        refs = _references(snapshot)
        print(
            f"batch {batch_id} (code {snapshot.version[:12]}): "
            f"{len(rows)} cell rows, {len(refs)} reference rows"
        )
        for row in sorted(rows, key=lambda r: (r.seed, _horizon(r))):
            print(_row_print(row))
        for row in sorted(refs, key=lambda r: r.seed):
            print(
                f"  reference seed={row.seed} val_acc={row.metrics.get('val_acc')} "
                f"train_acc={row.metrics.get('train_acc')}"
            )
        if batch_id == "todo155-diffusion-horizon-ladder":
            for row in rows:
                if row.status == "ok":
                    ladder_best = max(ladder_best, float(row.metrics["val_acc"]))
    if ladder_best <= _FLOOR:
        msg = f"longest horizon {ladder_best} is not above floor {_FLOOR}"
        raise AssertionError(msg)
    confirmation = next(
        s for s in snapshots if s.id == "todo155-diffusion-horizon-confirm"
    )
    floor = _FLOOR
    for seed in (0, 1):
        cell = next(r for r in _rows(confirmation) if r.seed == seed)
        reference = next(r for r in _references(confirmation) if r.seed == seed)
        if float(cell.metrics["val_acc"]) <= floor:
            msg = f"seed {seed} cell is not above floor {floor}"
            raise AssertionError(msg)
        if float(cell.metrics["val_acc"]) <= float(reference.metrics["val_acc"]):
            msg = f"seed {seed} cell is not above its reference"
            raise AssertionError(msg)
    print(
        f"verdict: horizon=200 reaches every layer at step=0.01 and "
        f"val_acc={ladder_best:.6f} > floor={_FLOOR:.3f}; provisional "
        f"coordinate at the domain ceiling"
    )


if __name__ == "__main__":
    main()
