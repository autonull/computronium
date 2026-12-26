"""Property tests for invariants of primitive.plasticity.rule_state (C74)."""

# Generated invariant test — CAP-06 ψ-selected operator parity.

import torch

from computronium.core.joint.transition import PlasticityConfig
from computronium.core.plasticity import plasticity_from_config
from computronium.primitives.registry import REGISTRY
from tests.primitives._contract import make_case, reference

SPEC = REGISTRY["primitive.plasticity.rule_state"]


def test_selected_operator_modulates_activity_with_frozen_theta() -> None:
    law = plasticity_from_config(PlasticityConfig.rule_state())
    for seed in range(5):
        case = make_case(SPEC, seed=seed)
        out = reference(SPEC, case)
        psi = out.state["psi"]
        assert "operator_logits" in psi and "controller_state" in psi
        theta = law.operator_embeddings.detach().clone()
        acts = [case.extra["state"].activity["h"], case.extra["state"].activity["y"]]
        modulated = law.modulate(acts, psi)
        assert isinstance(modulated, list) and len(modulated) == len(acts)
        assert torch.equal(law.operator_embeddings.detach(), theta)
        assert any(not torch.equal(a, b) for a, b in zip(modulated, acts, strict=True))


def test_modulate_is_deterministic_for_fixed_psi() -> None:
    law = plasticity_from_config(PlasticityConfig.rule_state())
    psi = law.initial_psi(None, batch_size=3)
    psi["operator_logits"] = torch.randn(3, law.num_operators)
    x = torch.randn(3, 8)
    assert torch.equal(law.modulate(x, psi), law.modulate(x, psi))
