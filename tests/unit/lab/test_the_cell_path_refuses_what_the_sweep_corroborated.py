"""Lock R3's first slice (TODO128): the cell path adopts corroborated voids.

Until now only the search space refused the registry's structural void
rules; a box the rule refuses was still offered to the cell path. The
sweep adjudicated each rule by its own outcomes (measured 2026-12-09 on
``sweep128b``): two are corroborated — the boxes they refuse ran and
every cell failed (165 and 45 rows), and three are contradicted — the
boxes trained ``ok``, so their refusal is a semantics question for its
own round and is *not* adopted.

These locks pin both directions: the corroborated refusal is derived
from the registry (its name and description come from the rule, never a
retyped message), and the contradicted rules keep composing.
"""

from __future__ import annotations

import pytest

from computronium.core.exceptions import StructuralVoidError
from computronium.ontology.credit import CreditAssignmentConfig
from computronium.ontology.dynamics import StateDynamicsConfig
from computronium.ontology.geometry import GeometryConfig
from computronium.ontology.substrate import SubstrateConfig
from computronium.ontology.system import SystemConfig
from computronium.ontology.update import ParameterUpdateConfig
from computronium.state import PlasticityConfig


def _system(credit: CreditAssignmentConfig, routing: bool = False) -> SystemConfig:
    geometry = (
        GeometryConfig.routing(input_dim=64, output_dim=10, hidden_dims=(32,))
        if routing
        else GeometryConfig.feedforward(input_dim=64, output_dim=10, hidden_dims=(32,))
    )
    return SystemConfig(
        substrate=SubstrateConfig.digital(),
        geometry=geometry,
        dynamics=StateDynamicsConfig.instantaneous(),
        plasticity=PlasticityConfig.null(),
        credit=credit,
        update=ParameterUpdateConfig.euclidean(),
    )


def test_a_corroborated_void_is_refused_by_name() -> None:
    with pytest.raises(StructuralVoidError) as raised:
        _system(CreditAssignmentConfig.surrogate()).validate()

    assert "surrogate_credit_requires_routing_geometry" in str(raised.value)


def test_the_rule_it_names_still_composes() -> None:
    _system(CreditAssignmentConfig.surrogate(), routing=True).validate()


def test_a_contradicted_rule_still_composes() -> None:
    """The sweep's boxes trained ``ok``, so the refusal is not adopted.

    ``pc_alm_credit_dynamics`` refuses PC-ALM's dual-phase credit under
    instantaneous dynamics; that box ran 45 cells and every one landed.
    Adopting it would refuse what measured fine, so the census keeps it
    counted instead (TODO128 R3).
    """
    _system(CreditAssignmentConfig.pc_alm()).validate()
