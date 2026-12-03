"""Probe: find the pc_alm divergence (rung 0, in-process, no store).

The pilot's L1 arms both died at step 29 with ``NaN/Inf detected in
activations (pc_alm compiled)``. This runs the same settle on CPU with the
compiled path on and off, printing the first non-finite step and the
activation norms, so the defect names its path rather than a knob.
"""

import sys

import torch

sys.path.insert(0, "/home/me/computronium")

from computronium.ontology import (
    CreditAssignmentConfig,
    DigitalSubstrate,
    FeedforwardGeometry,
    GeometryConfig,
    PCALMDynamics,
    StateDynamicsConfig,
    SubstrateConfig,
    SystemState,
)


def probe(compiled: bool, steps: int = 60) -> None:
    torch.manual_seed(0)
    geometry = FeedforwardGeometry(
        GeometryConfig.feedforward(
            input_dim=64, output_dim=10, hidden_dims=(128, 128), init_scale=0.1
        )
    )
    substrate = DigitalSubstrate(SubstrateConfig.digital(device="cpu"))
    dynamics = PCALMDynamics(
        StateDynamicsConfig.pc_alm(max_steps=steps, compiled=compiled)
    )
    x = torch.randn(32, 64)
    y = torch.randint(0, 10, (32,))
    state = SystemState(x=x, y=y)
    state.activations = geometry.forward_with_intermediates(x, substrate)
    settled = dynamics.settle(state, geometry, substrate, target=y)
    acts = settled.activations
    norms = [round(float(act.norm()), 4) for act in acts]
    finite = [bool(torch.isfinite(act).all()) for act in acts]
    print(
        f"compiled={compiled!s:5s} steps_used={dynamics._settle_steps_used:3d} "
        f"norms={norms} finite={finite}"
    )


CreditAssignmentConfig.pc_alm()
for flag in (True, False):
    probe(flag)
