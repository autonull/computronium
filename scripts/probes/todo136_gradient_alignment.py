"""TODO136 F9 gradient-alignment audit (measured 2026-12-12).

One fixed real digits batch (first 32 sklearn digits rows, scaled to
[0, 1]), digital substrate, seeded-identical geometry init
(``torch.manual_seed(0)`` before every compose). For each
credit x dynamics pairing: settle the credit's phases, read its
pseudo-gradient, and compare against the exact backprop gradient of
the cross-entropy task loss on the same batch (cosine, norm ratio,
and a one-step loss-descent check at a relative step). Gradient x
instantaneous is the control (cos must be 1.0 — it validates the
parameter ordering). Settle pairings use their W3-legal partners and
run a second, longer-settle variant.

Classification (pre-registered here): cos >= 0.5 aligned;
0.1 <= cos < 0.5 weakly aligned; |cos| < 0.1 near-orthogonal
(structurally not backprop, or a defect if the family claims the
backprop limit and descent fails). Verdicts land in TODO136.md (F9).

Run: uv run python scripts/probes/todo136_gradient_alignment.py
"""

from __future__ import annotations

import torch
from sklearn.datasets import load_digits
from torch.nn import functional

from computronium.core.pipeline import (
    _owned_free_state,
    _PhaseContext,
    _prepare_output_state,
    _run_phases,
)
from computronium.core.system_trainer.spec import compose_system_from_configs
from computronium.ontology._utils import _learnable_weight_names
from computronium.ontology.credit import CreditAssignmentConfig
from computronium.ontology.dynamics import StateDynamicsConfig
from computronium.ontology.geometry import GeometryConfig
from computronium.ontology.substrate import SubstrateConfig
from computronium.ontology.system import SystemState
from computronium.ontology.update import ParameterUpdateConfig

SEED = 0
STEP_FRACTION = 0.05


def _batch() -> tuple[torch.Tensor, torch.Tensor]:
    images, labels = load_digits(return_X_y=True)
    x = torch.tensor(images[:32], dtype=torch.float32) / 16.0
    y = torch.tensor(labels[:32], dtype=torch.long)
    return x, y


def _geometry(recurrent: bool) -> GeometryConfig:
    if recurrent:
        return GeometryConfig.recurrent(input_dim=64, output_dim=10, hidden_dims=(64,))
    return GeometryConfig.feedforward(input_dim=64, output_dim=10, hidden_dims=(64, 64))


def _compose(credit_config, dynamics_config, recurrent: bool = False):
    torch.manual_seed(SEED)
    return compose_system_from_configs(
        SubstrateConfig.digital(),
        _geometry(recurrent),
        dynamics_config,
        credit_config,
        ParameterUpdateConfig.euclidean(step_size=0.01),
    )


def _backprop_grads(
    system, x: torch.Tensor, y: torch.Tensor
) -> tuple[torch.Tensor, float]:
    names = _learnable_weight_names(system.geometry.params)
    for name in names:
        param = system.geometry.params[name]
        param.grad = None
    loss = functional.cross_entropy(system.geometry.forward(x, system.substrate), y)
    loss.backward()
    grads = torch.cat([system.geometry.params[name].grad.flatten() for name in names])
    return grads, loss.item()


def _pseudo_grads(system, x, y) -> torch.Tensor | None:
    # Mirror the pipeline exactly: owned free pass for free-pass-owner
    # credits, autograd settle context per requires_autograd, loss via
    # the pipeline's own output-state preparation.
    credit = system.credit
    ctx = _PhaseContext(
        credit=credit,
        dynamics=system.dynamics,
        geometry=system.geometry,
        substrate=system.substrate,
        initial_activations=None,
        x=x,
        y=y,
        plasticity=None,
        psi=None,
        context=None,
        owned_free=_owned_free_state(system.substrate, system.geometry, credit, x, y),
    )
    states = _run_phases(ctx)
    _, loss, _ = _prepare_output_state(
        states, None, x, y, system.dynamics, system.geometry
    )
    grads = credit.compute_pseudo_gradient(states, loss, system.geometry)
    names = _learnable_weight_names(system.geometry.params)
    if len(grads) != len(names):
        return None
    return torch.cat([g.flatten() for g in grads])


def _descent(system, x, y, pseudo: torch.Tensor) -> bool:
    names = _learnable_weight_names(system.geometry.params)
    params = [system.geometry.params[name] for name in names]
    theta = torch.cat([p.detach().flatten() for p in params])
    before = functional.cross_entropy(
        system.geometry.forward(x, system.substrate), y
    ).item()
    step = STEP_FRACTION * theta.norm() / pseudo.norm().clamp(min=1e-12)
    with torch.no_grad():
        offset = 0
        for param in params:
            numel = param.numel()
            param.add_(
                (step * pseudo[offset : offset + numel]).view_as(param), alpha=-1.0
            )
            offset += numel
        after = functional.cross_entropy(
            system.geometry.forward(x, system.substrate), y
        ).item()
    return after < before


def _row(label, credit_config, dynamics_config, recurrent: bool = False) -> None:
    x, y = _batch()
    ref = _compose(CreditAssignmentConfig.gradient(), dynamics_config, recurrent)
    exact, exact_loss = _backprop_grads(ref, x, y)
    system = _compose(credit_config, dynamics_config, recurrent)
    # Same-init guard: first weight must match the reference exactly.
    first = _learnable_weight_names(system.geometry.params)[0]
    assert torch.equal(system.geometry.params[first], ref.geometry.params[first]), (
        f"{label}: init mismatch"
    )
    pseudo = _pseudo_grads(system, x, y)
    if pseudo is None:
        print(f"{label}: grad-shape mismatch (see lengths in probe)")
        return
    cosine = functional.cosine_similarity(pseudo, exact, dim=0).item()
    ratio = (pseudo.norm() / exact.norm().clamp(min=1e-12)).item()
    descends = _descent(system, x, y, pseudo)
    print(
        f"{label}: cos={cosine:+.4f} norm_ratio={ratio:.4g} "
        f"descent={'yes' if descends else 'NO'} (exact loss {exact_loss:.4f})"
    )


def _spike_debug() -> None:
    """Why temporal_trace x spike_integration returned a zero gradient."""
    x, y = _batch()
    system = _compose(
        CreditAssignmentConfig.temporal_trace(),
        StateDynamicsConfig.spike_integration(),
    )
    state = SystemState(x=x, y=y)
    settled = system.dynamics.settle(
        state, system.geometry, system.substrate, target=None
    )
    counts = getattr(settled, "spike_counts", None)
    acts = settled.activations
    print(
        "spike debug: "
        f"spike_counts={'None' if counts is None else [float(c.sum()) for c in counts]} "
        f"max|act|={[float(a.abs().max()) for a in acts] if isinstance(acts, list) else 'tensor'} "
        f"threshold={system.dynamics.config.threshold}"
    )


def main() -> None:
    inst = StateDynamicsConfig.instantaneous()
    _row("gradient x instantaneous (control)", CreditAssignmentConfig.gradient(), inst)
    for label, config in [
        ("random_projections", CreditAssignmentConfig.random_projections()),
        ("pepita", CreditAssignmentConfig.pepita()),
        ("forward_tangent", CreditAssignmentConfig.forward_tangent()),
        ("score_function", CreditAssignmentConfig.score_function()),
        ("zeroth_order", CreditAssignmentConfig.zeroth_order()),
        ("homeostatic", CreditAssignmentConfig.homeostatic()),
        ("temporal_trace", CreditAssignmentConfig.temporal_trace()),
        ("target_inversion", CreditAssignmentConfig.target_inversion()),
        ("local_supervision", CreditAssignmentConfig.local_supervision()),
        ("hybrid", CreditAssignmentConfig.hybrid()),
        ("local_contrastive", CreditAssignmentConfig.local_contrastive()),
    ]:
        _row(f"{label} x instantaneous", config, inst)

    _row(
        "thermodynamic_contrast x energy_minimization",
        CreditAssignmentConfig.thermodynamic_contrast(),
        StateDynamicsConfig.energy_minimization(),
    )
    _row(
        "thermodynamic_contrast x energy_minimization (long settle)",
        CreditAssignmentConfig.thermodynamic_contrast(),
        StateDynamicsConfig.energy_minimization(max_steps=100),
    )
    _row(
        "thermodynamic_contrast x energy_minimization (beta=0.05 limit)",
        CreditAssignmentConfig.thermodynamic_contrast(),
        StateDynamicsConfig.energy_minimization(beta=0.05),
    )
    _row(
        "thermodynamic_contrast x energy_minimization (long settle, step 0.005)",
        CreditAssignmentConfig.thermodynamic_contrast(),
        StateDynamicsConfig.energy_minimization(max_steps=100, step_size=0.005),
    )
    _row(
        "forward_tangent x instantaneous (256 samples)",
        CreditAssignmentConfig.forward_tangent(estimator_samples=256),
        inst,
    )
    _row(
        "zeroth_order x instantaneous (256 samples)",
        CreditAssignmentConfig.zeroth_order(estimator_samples=256),
        inst,
    )
    _row(
        "score_function x instantaneous (256 samples)",
        CreditAssignmentConfig.score_function(estimator_samples=256),
        inst,
    )
    _spike_debug()
    _row(
        "local_goodness x predictive_settling",
        CreditAssignmentConfig.local_goodness(),
        StateDynamicsConfig.predictive_settling(),
    )
    _row(
        "pc_alm x pc_alm dynamics",
        CreditAssignmentConfig.pc_alm(),
        StateDynamicsConfig.pc_alm(),
    )
    _row(
        "temporal_trace x spike_integration",
        CreditAssignmentConfig.temporal_trace(),
        StateDynamicsConfig.spike_integration(),
    )
    _row(
        "temporal_trace x spike_integration (threshold 0.2)",
        CreditAssignmentConfig.temporal_trace(),
        StateDynamicsConfig.spike_integration(threshold=0.2),
    )
    _row(
        "temporal_trace x diffusion (recurrent)",
        CreditAssignmentConfig.temporal_trace(),
        StateDynamicsConfig.diffusion(),
        recurrent=True,
    )


if __name__ == "__main__":
    main()
