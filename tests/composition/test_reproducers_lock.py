"""Per-commit G0 lock: every observed reproducer composes or is refused.

Cheap by construction: five cells, one step each. The full stratified gate
lives in ``test_legal_space_composes.py`` and runs at a fix batch or round
close, not on every commit.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import torch

from computronium.core.plasticity import FastWeightPlasticity
from computronium.experiment.evidence.composition_gate import reproducer_verdicts

pytestmark = pytest.mark.timeout(300)


def test_every_reproducer_composes_or_is_refused_by_name() -> None:
    """No observed cell is ``legal ∧ raises``; a refusal names its rule."""
    verdicts = reproducer_verdicts()
    raises = [v for v in verdicts if v.status == "raises"]
    assert not raises, "\n".join(f"{v.layer}: {v.defect}" for v in raises)


def test_d2_is_refused_by_the_readout_replacing_rule() -> None:
    """The gradient credit cannot reach a readout the ψ law replaces."""
    verdict = next(v for v in reproducer_verdicts() if v.layer == "D2")
    assert verdict.refused, verdict.defect
    assert verdict.defect is not None
    assert "readout_replacing_plasticity_gradient_credit" in verdict.defect


def test_fast_weights_modulate_a_single_readout_activation() -> None:
    """A single settled tensor is the readout, not layout layer 0.

    The layout carries every layer's feature width (input 21, hidden 64,
    hidden 64, readout 8); a single activation of width 8 used to be matched
    against layer 0's width 21 and raised. This is D1's live unit falsifier.
    """
    law = FastWeightPlasticity(fast_weight_dim=21)
    layout = SimpleNamespace(
        layers=[
            SimpleNamespace(feature_shape=(21,), batch_mode="sample"),
            SimpleNamespace(feature_shape=(64,), batch_mode="sample"),
            SimpleNamespace(feature_shape=(64,), batch_mode="sample"),
            SimpleNamespace(feature_shape=(8,), batch_mode="sample"),
        ],
        spatial_dims=None,
    )
    activation = torch.randn(4, 8)
    out = law.modulate(activation, {"fast_weights": torch.randn(4, 512)}, layout)
    assert isinstance(out, torch.Tensor)
    assert out.shape == (4, 8)
