"""Diffusion refuses a time-major credit by its declared rule (TODO148).

A time-major credit asks the composer for a sequence geometry, which
unrolls a second time axis beside diffusion's one-batch settle. The registry
must refuse the pairing before the cell runs, not only the cell path's
runtime validation.
"""

from __future__ import annotations

import pytest

from computronium.core.exceptions import StructuralVoidError
from computronium.experiment.kernel.evaluate import task_shape
from computronium.experiment.kernel.search_space import task_refusal
from computronium.experiment.schema.coordinate import DEFAULT_AXES, Coordinate
from computronium.measure.systems import coordinate_for
from computronium.ontology.credit import CreditAssignmentConfig
from computronium.ontology.dynamics import StateDynamicsConfig
from computronium.ontology.geometry import GeometryConfig
from computronium.ontology.substrate import SubstrateConfig
from computronium.ontology.system import SystemConfig
from computronium.ontology.update import ParameterUpdateConfig
from computronium.state import PlasticityConfig


def _coordinate() -> Coordinate:
    return coordinate_for(
        {
            **DEFAULT_AXES,
            "geometry": "recurrent",
            "dynamics": "diffusion",
            "credit": "eligibility_prop",
        },
        "delayed_cue",
        device="cpu",
    )


def test_the_registry_refuses_diffusion_with_a_time_major_credit() -> None:
    refusal = task_refusal(
        _coordinate(),
        task_shape("delayed_cue", "cpu"),
        "delayed_cue",
    )
    assert refusal is not None
    assert "diffusion_dynamics_sequence_credit" in refusal


def test_the_cell_path_refuses_the_same_pairing() -> None:
    system = SystemConfig(
        substrate=SubstrateConfig.digital(),
        geometry=GeometryConfig.recurrent(
            input_dim=64,
            output_dim=10,
            hidden_dims=(32,),
            sequence=True,
        ),
        dynamics=StateDynamicsConfig.diffusion(),
        plasticity=PlasticityConfig.null(),
        credit=CreditAssignmentConfig.eligibility_prop(),
        update=ParameterUpdateConfig.euclidean(),
    )
    with pytest.raises(StructuralVoidError, match="time-major geometry"):
        system.validate()
