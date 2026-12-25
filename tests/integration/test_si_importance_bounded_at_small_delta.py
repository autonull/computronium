"""SEC-02: SI importance must stay finite at near-zero parameter delta."""

from __future__ import annotations

import torch
from torch import nn

from computronium.core.continual.losses import SynapticIntelligence


class _Model(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.weight = nn.Parameter(torch.full((16, 16), 1e-3))


def test_si_importance_bounded_at_small_delta() -> None:
    model = _Model()
    si = SynapticIntelligence(model, xi=0.1)
    si.start_task()
    param = next(model.parameters())
    pid = id(param)
    si.W[pid] = torch.full_like(param, 1e38)
    with torch.no_grad():
        param.add_(1e-9)
    si.update_importance()
    assert torch.isfinite(si.omega[pid]).all()
    assert (si.omega[pid] >= 0).all()
    assert torch.isfinite(si.regularization_loss())


def test_si_importance_is_nonnegative_for_negative_path_integral() -> None:
    model = _Model()
    si = SynapticIntelligence(model, xi=0.1)
    si.start_task()
    param = next(model.parameters())
    pid = id(param)
    si.W[pid] = torch.full_like(param, -1e20)
    with torch.no_grad():
        param.add_(1e-9)
    si.update_importance()
    assert (si.omega[pid] >= 0).all()


def test_si_importance_uses_adaptive_damping() -> None:
    small = _Model()
    large = _Model()
    si_small, si_large = SynapticIntelligence(small), SynapticIntelligence(large)
    si_small.start_task()
    si_large.start_task()
    p_small, p_large = next(small.parameters()), next(large.parameters())
    for si, param, shift in ((si_small, p_small, 1e-9), (si_large, p_large, 1e-2)):
        si.W[id(param)] = torch.full_like(param, 1.0)
        with torch.no_grad():
            param.add_(shift)
        si.update_importance()
    assert (
        si_small.omega[id(p_small)].abs().max()
        < si_large.omega[id(p_large)].abs().max() * 100
    )
