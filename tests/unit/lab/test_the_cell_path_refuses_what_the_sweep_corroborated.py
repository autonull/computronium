"""Lock R3's first slices (TODO128): the cell path adopts corroborated voids.

Until now only the search space refused the registry's structural void
rules; a box the rule refuses was still offered to the cell path. The
sweep adjudicated each rule by its own outcomes (measured 2026-12-09 on
``sweep128b``): corroborated rules ran and every cell failed (165, 45
and 27 rows, no ``ok``), and contradicted rules trained ``ok`` (105, 45
and 45 rows), so their refusal is a semantics question for its own
round and is *not* adopted.

These locks pin both directions: each corroborated refusal is derived
from the registry (its name and description come from the rule, never a
retyped message), and the contradicted rules keep composing. The
time-major credit keeps its numeric half too: the registry cannot read
the raw ``geometry.sequence`` flag, so a recurrent geometry the composer
built without that flag is still refused by the cell path's own message.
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


def _recurrent_system(*, sequence: bool) -> SystemConfig:
    return SystemConfig(
        substrate=SubstrateConfig.digital(),
        geometry=GeometryConfig.recurrent(
            input_dim=64,
            output_dim=10,
            hidden_dims=(32,),
            sequence=sequence,
        ),
        dynamics=StateDynamicsConfig.instantaneous(),
        plasticity=PlasticityConfig.null(),
        credit=CreditAssignmentConfig.eligibility_prop(),
        update=ParameterUpdateConfig.euclidean(),
    )


def test_a_time_major_credit_without_a_recurrent_geometry_is_refused() -> None:
    """The structural half is the registry's, so the refusal names its rule.

    The sweep's three time-major credits on feedforward ran nine cells each
    and every one failed (27 error rows, no ``ok``), corroborating
    ``sequence_credit_requires_recurrent_geometry`` (TODO128 R3).
    """
    with pytest.raises(StructuralVoidError) as raised:
        _system(CreditAssignmentConfig.eligibility_prop()).validate()

    assert "sequence_credit_requires_recurrent_geometry" in str(raised.value)


def test_the_raw_sequence_flag_stays_the_cell_paths_numeric_half() -> None:
    """A recurrent geometry the composer built without the flag is refused.

    The registry cannot read ``geometry.sequence``, so this half stays in
    ``SystemConfig.validate``; the composed path always sets the flag from
    the credit's own declaration (TODO128 R3).
    """
    with pytest.raises(StructuralVoidError, match="sequence=False"):
        _recurrent_system(sequence=False).validate()

    _recurrent_system(sequence=True).validate()
