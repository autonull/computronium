"""Probe: is the pc_alm credit wired at each dynamics (rung 0, in-process).

A credit whose law reads state it never receives produces zero updates: both
arms of a pilot would then be the same cell (the P5 phantom lesson). This
runs one settle step per dynamics and prints the pseudo-gradient norm and
the dual-variable norm the law reads.
"""

import sys

import torch

sys.path.insert(0, "/home/me/computronium")

from computronium.ontology import (
    CreditAssignmentConfig,
    DigitalSubstrate,
    EnergyMinimizationDynamics,
    FeedforwardGeometry,
    GeometryConfig,
    InstantaneousDynamics,
    PCALMCredit,
    PCALMDynamics,
    Phase,
    SubstrateConfig,
    SystemState,
)


def get_activations(geometry, substrate, x):
    return geometry.forward_with_intermediates(x, substrate)


def probe(dynamics_cls, beta: float = 0.5) -> None:
    torch.manual_seed(0)
    geometry = FeedforwardGeometry(
        GeometryConfig.feedforward(
            input_dim=8, output_dim=8, hidden_dims=(16,), init_scale=0.1
        )
    )
    substrate = DigitalSubstrate(SubstrateConfig.digital(device="cpu"))
    dynamics = dynamics_cls()
    credit = PCALMCredit(CreditAssignmentConfig.pc_alm(beta=beta))
    x = torch.randn(32, 8)
    y = torch.randint(0, 8, (32,))
    with torch.enable_grad():
        state = SystemState(x=x, y=y)
        state.activations = get_activations(geometry, substrate, x)
        free = dynamics.settle(state, geometry, substrate)
        nudged = dynamics.settle(free, geometry, substrate, target=y)
        grads = credit.compute_pseudo_gradient(
            {Phase.FREE: free, Phase.NUDGED: nudged}, None, geometry
        )
    norms = [round(float(grad.norm()), 6) for grad in grads]
    metrics = getattr(nudged, "metrics", None) or {}
    dual = {
        name: round(float(torch.as_tensor(value).norm()), 6)
        for name, value in metrics.items()
        if "dual" in name
    }
    print(f"{dynamics_cls.__name__:28s} grads={norms} dual={dual}")


for cls in (InstantaneousDynamics, EnergyMinimizationDynamics, PCALMDynamics):
    probe(cls)
