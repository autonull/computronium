"""Probe: do estimator credits read a settling dynamics? (TODO150, rung 0).

The estimator family evaluates the geometry's forward closure at ``(x, y)``
and never reads the settled state. This probe composes the same geometry,
credit and seed with ``dynamics=instantaneous`` and with a settling dynamics,
bypassing the legality gate, and compares the pseudo-gradients. It also prints
the current legality refusal for the pair.

Measured 2026-12-16, digits, recurrent geometry, batch 8, seed 7 init,
seed 11 estimator: ``forward_tangent`` max abs difference 0.0 (norms
18.151297 / 18.132013 / 7.125009 / 18.165281 on both arms);
``score_function`` max abs difference 0.0 (2.074164 / 2.633627 / 2.205375 /
3.463733 on both arms); ``zeroth_order`` max abs difference 0.0 (16.45647 /
16.445337 / 6.445947 / 16.509691 on both arms). The control
``target_inversion`` on feedforward geometry differs between instantaneous
and spike_integration (max abs difference 0.0028904308565; instantaneous
norms 0.056743 / 0.011509 / 0.003526, spike norms 0.045564 / 0.008747 /
0.003431). The declared rule ``estimator_credit_requires_instantaneous_dynamics``
refuses the three estimator pairs.
"""

from __future__ import annotations

import sys
from pathlib import Path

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
from computronium.experiment.schema.coordinate import (  # ruff: ignore[module-import-not-at-top-of-file]
    Coordinate,
)
from computronium.measure.systems import (  # ruff: ignore[module-import-not-at-top-of-file]
    coordinate_for,
    refusal_for,
)
from computronium.ontology.dynamics import (  # ruff: ignore[module-import-not-at-top-of-file]
    StateDynamicsConfig,
)
from computronium.ontology.system import Phase, System, SystemState  # ruff: ignore[module-import-not-at-top-of-file]


def _compose_both(
    geometry: str, credit: str, dynamics: StateDynamicsConfig
) -> tuple[System, System]:
    task_id = "digits"
    task = _declared_task(task_id, "cpu")
    shape = task_shape(task_id, "cpu")
    coordinate = Coordinate(
        substrate="digital",
        geometry=geometry,
        dynamics="instantaneous",
        plasticity="null",
        credit=credit,
        update="euclidean",
        params={
            "update.step_size": 0.01,
            "geometry.hidden_dim": 64,
            "geometry.num_layers": 2,
        },
    )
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
    instant = compose_system_from_configs(
        config.substrate, config.geometry, config.dynamics, config.credit, config.update
    )
    torch.manual_seed(7)
    settled = compose_system_from_configs(
        config.substrate, config.geometry, dynamics, config.credit, config.update
    )
    return instant, settled


def _pseudo_grads(
    system: System, credit: str, x: torch.Tensor, y: torch.Tensor
) -> list[torch.Tensor]:
    state = SystemState(x=x, y=y)
    state.activations = forward_pass(system.substrate, system.geometry, x)
    if credit == "target_inversion":
        free = system.dynamics.settle(
            state, system.geometry, system.substrate, target=None
        )
        nudged = system.dynamics.settle(
            SystemState(x=x, y=y, activations=state.activations),
            system.geometry,
            system.substrate,
            target=y,
        )
        states = {Phase.FREE: free, Phase.NUDGED: nudged}
    else:
        states = {Phase.FREE: state}
    torch.manual_seed(11)
    return [
        g.detach().clone()
        for g in system.credit.compute_pseudo_gradient(states, None, system.geometry)
    ]


def _norms(grads: list[torch.Tensor]) -> list[float]:
    return [round(float(g.norm()), 6) for g in grads]


def main() -> None:
    task = _declared_task("digits", "cpu")
    x, y = task.get_batch("train", batch_size=8)
    failed = False
    for credit in ("forward_tangent", "score_function", "zeroth_order"):
        instant, settled = _compose_both(
            "recurrent", credit, StateDynamicsConfig.diffusion()
        )
        g1 = _pseudo_grads(instant, credit, x, y)
        g2 = _pseudo_grads(settled, credit, x, y)
        diff = max(float((a - b).abs().max()) for a, b in zip(g1, g2, strict=True))
        refusal = refusal_for(
            coordinate_for(
                {
                    "substrate": "digital",
                    "geometry": "recurrent",
                    "dynamics": "diffusion",
                    "plasticity": "null",
                    "credit": credit,
                    "update": "euclidean",
                },
                "digits",
                device="cpu",
            ),
            "digits",
            device="cpu",
        )
        print(
            f"{credit:16s} instant={_norms(g1)} diffusion={_norms(g2)} "
            f"maxdiff={diff:.12g} refusal={refusal}"
        )
        if diff != 0.0 or refusal != (
            "void constraint: estimator_credit_requires_instantaneous_dynamics"
        ):
            failed = True

    instant, settled = _compose_both(
        "feedforward", "target_inversion", StateDynamicsConfig.spike_integration()
    )
    g1 = _pseudo_grads(instant, "target_inversion", x, y)
    g2 = _pseudo_grads(settled, "target_inversion", x, y)
    diff = max(float((a - b).abs().max()) for a, b in zip(g1, g2, strict=True))
    print(
        f"target_inversion instant={_norms(g1)} spike={_norms(g2)} maxdiff={diff:.12g}"
    )
    if diff == 0.0:
        failed = True
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
