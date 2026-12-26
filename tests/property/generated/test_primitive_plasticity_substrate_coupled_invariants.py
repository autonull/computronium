"""Property tests for invariants of primitive.plasticity.substrate_coupled (C73)."""

# Generated invariant test — CAP-06 substrate-owned σ parity.

import torch

from computronium.core.joint.transition import PlasticityConfig
from computronium.core.plasticity import plasticity_from_config
from computronium.primitives.registry import REGISTRY
from tests.primitives._contract import make_case, reference

SPEC = REGISTRY["primitive.plasticity.substrate_coupled"]


def test_sigma_readout_is_bounded_and_does_not_mutate_substrate() -> None:
    for seed in range(5):
        case = make_case(SPEC, seed=seed)
        joint = case.extra["state"]
        before = {k: v.detach().clone() for k, v in joint.substrate.items()}
        out = reference(SPEC, case)
        sigma = out.state["psi"]["sigma"]
        assert torch.isfinite(sigma).all()
        assert sigma.abs() <= 1.0 + 1e-6
        for k, tensor in before.items():
            assert torch.equal(tensor, joint.substrate[k])


def test_modulate_scales_activations_and_is_deterministic() -> None:
    law = plasticity_from_config(PlasticityConfig.substrate_coupled())
    psi = {"sigma": torch.tensor([0.42])}
    acts = [torch.randn(4, 8), torch.randn(4, 4)]
    once = law.modulate(acts, psi)
    twice = law.modulate(acts, psi)
    assert isinstance(once, list) and len(once) == len(acts)
    for a, b in zip(once, twice, strict=True):
        assert torch.equal(a, b)
        assert a.shape == b.shape
    assert not torch.equal(once[0], acts[0])
