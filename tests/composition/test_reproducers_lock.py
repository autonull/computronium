"""Per-commit G0 lock: every observed reproducer composes or is refused.

Cheap by construction: five cells, one step each. The full stratified gate
lives in ``test_legal_space_composes.py`` and runs at a fix batch or round
close, not on every commit.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import torch

from computronium.core.plasticity import FastWeightPlasticity, RoutingPlasticity
from computronium.experiment.evidence.composition_gate import (
    REPRODUCERS,
    reproducer_verdicts,
)
from computronium.experiment.execution.pipeline._admission_gate import (
    passes_admission_gate,
)
from computronium.experiment.schema import Coordinate, Schedule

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


def test_routing_modulates_time_major_activations() -> None:
    """A per-time gate mask broadcasts across the batch axis of a sequence."""
    law = RoutingPlasticity()
    psi = {"gate_logits": torch.zeros(3, 64)}
    activation = torch.randn(3, 4, 8)
    out = law.modulate([activation], psi)
    assert isinstance(out, list)
    assert out[0].shape == (3, 4, 8)


def test_graph_cells_pass_admission() -> None:
    """A legal graph cell is admitted; its edge_index comes from the task."""
    d5 = next(r for r in REPRODUCERS if r.name == "D5")
    coordinate = Coordinate(**dict(d5.selection), params={})
    schedule = Schedule(
        fidelity="L0",
        seed=0,
        n_seeds=1,
        epochs=1,
        budget_id="g0",
        task_id=d5.task,
        param_budget=0,
        batch_limit=0,
        device="cpu",
    )
    passed, message = passes_admission_gate(coordinate, schedule, d5.task)
    assert passed, message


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
