"""SEC-06 / CAP-06: both plasticity laws modulate the standard training step."""

from __future__ import annotations

import torch

from computronium.core.joint.transition import PlasticityConfig
from computronium.core.plasticity import plasticity_from_config
from computronium.experiment.kernel.compose import compose_cell_system
from computronium.experiment.schema.coordinate import Coordinate
from computronium.experiment.schema.gaps import GAPS
from computronium.measure.capabilities import _unavailable


def _one_step_delta(plasticity: str) -> float:
    torch.manual_seed(0)
    torch.cuda.manual_seed_all(0)
    coordinate = Coordinate(
        substrate="digital",
        geometry="feedforward",
        dynamics="instantaneous",
        plasticity=plasticity,
        credit="gradient",
        update="euclidean",
        params={"update.step_size": 0.01},
    )
    cell = compose_cell_system(
        coordinate=coordinate,
        geometry={"hidden_dim": 16, "num_layers": 1},
        input_shape=(16,),
        output_dim=4,
    )
    system = cell.system.to("cuda")
    before = {k: v.detach().clone() for k, v in system.geometry.params.items()}
    x = torch.randn(8, 16, device="cuda")
    y = torch.randint(0, 4, (8,), device="cuda")
    system.train_step(x, y)
    return (
        sum(
            float((system.geometry.params[k].detach() - before[k]).pow(2).sum())
            for k in before
        )
        ** 0.5
    )


def test_plasticity_capability_gaps_are_closed() -> None:
    assert GAPS == {}
    assert _unavailable() == []


def test_both_laws_declare_modulate() -> None:
    for name in ("rule_state", "substrate_coupled"):
        law = plasticity_from_config(PlasticityConfig(plasticity_type=name))
        assert callable(getattr(law, "modulate", None))


def test_one_step_fingerprint_differs_from_null() -> None:
    baseline = _one_step_delta("null")
    for name in ("rule_state", "substrate_coupled"):
        assert _one_step_delta(name) != baseline
