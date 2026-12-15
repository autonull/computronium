"""Lock R3's first slices (TODO128): the cell path adopts corroborated voids.

Until now only the search space refused the registry's structural void
rules; a box the rule refuses was still offered to the cell path. The
sweep adjudicated each rule by its own outcomes (measured 2026-12-09 on
``sweep128b``): corroborated rules ran and every cell failed (165, 45
and 27 rows, no ``ok``), and contradicted rules trained ``ok`` (105, 45
and 45 rows), so their refusal is a semantics question for its own
round and is *not* adopted.

The sweep is not the only witness: three inert-axis rules were adopted
from their own stored measurements — goodness through an unrolled
settle diverged, random projections returned all-zero pseudo-gradients
on four layered geometries, and NTM reproduced the digital loss on every
non-digital substrate. Their refused boxes did not run in ``sweep128b``,
so the census, not the sweep, is what moved.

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


def test_the_pc_alm_credit_refuses_other_dynamics_by_name() -> None:
    """PC-ALM credit reads dual variables only PC-ALM dynamics writes.

    The stored digits/mnist/split_mnist/xor rows under instantaneous
    dynamics stayed at chance (0.14, 0.10, 0.54-0.73, 0.51) where the
    starting system trained (0.80, 0.96, 0.999, 1.0), even though every
    row landed ``ok`` (measured 2026-12-12, TODO143).
    """
    with pytest.raises(StructuralVoidError) as raised:
        _system(CreditAssignmentConfig.pc_alm()).validate()

    assert "pc_alm_credit_dynamics" in str(raised.value)


def test_the_pc_alm_credit_still_composes_on_pc_alm_dynamics() -> None:
    _composed(
        dynamics=StateDynamicsConfig.pc_alm(),
        credit=CreditAssignmentConfig.pc_alm(beta=0.05),
    ).validate()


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


def _composed(
    *,
    substrate: SubstrateConfig | None = None,
    geometry: GeometryConfig | None = None,
    dynamics: StateDynamicsConfig | None = None,
    plasticity: PlasticityConfig | None = None,
    credit: CreditAssignmentConfig | None = None,
    update: ParameterUpdateConfig | None = None,
) -> SystemConfig:
    """The lab's default box with the named axes moved."""
    return SystemConfig(
        substrate=substrate or SubstrateConfig.digital(),
        geometry=geometry
        or GeometryConfig.feedforward(input_dim=64, output_dim=10, hidden_dims=(32,)),
        dynamics=dynamics or StateDynamicsConfig.instantaneous(),
        plasticity=plasticity or PlasticityConfig.null(),
        credit=credit or CreditAssignmentConfig.gradient(),
        update=update or ParameterUpdateConfig.euclidean(),
    )


def test_an_inert_goodness_settle_is_refused_by_name() -> None:
    """A goodness contrast differentiates through an unrolled settle.

    The rule's own measurement (2026-11-12, TODO88 N9) diverged on
    energy_minimization while instantaneous trained, so the cell path
    adopts the registry's refusal (TODO128 R3).
    """
    system = _composed(
        dynamics=StateDynamicsConfig.energy_minimization(),
        credit=CreditAssignmentConfig.local_goodness(),
    )
    with pytest.raises(StructuralVoidError) as raised:
        system.validate()

    assert "local_goodness_energy_minimization" in str(raised.value)


def test_the_goodness_rule_still_composes_on_instantaneous_dynamics() -> None:
    _composed(credit=CreditAssignmentConfig.local_goodness()).validate()


def test_an_inert_feedback_alignment_geometry_is_refused_by_name() -> None:
    """Attention carries no width-aligned act chain for the FA contract."""
    system = _composed(
        geometry=GeometryConfig.attention(input_dim=64, output_dim=10, hidden_dim=32),
        credit=CreditAssignmentConfig.random_projections(),
    )
    with pytest.raises(StructuralVoidError) as raised:
        system.validate()

    assert "random_projections_layered_geometry" in str(raised.value)


def test_the_projector_rule_still_composes_on_a_feedforward_geometry() -> None:
    _composed(credit=CreditAssignmentConfig.random_projections()).validate()


def test_the_gated_mixture_refuses_random_projections_by_name() -> None:
    """Routing's hard top-k mixture has no layered chain for FA feedback.

    Measured 2026-12-15: digits / routing / random_projections returned
    all-zero pseudo-gradients for all 31 weights, so the cell cannot train.
    """
    system = _composed(
        geometry=GeometryConfig.routing(input_dim=64, output_dim=10, hidden_dims=(32,)),
        credit=CreditAssignmentConfig.random_projections(),
    )
    with pytest.raises(StructuralVoidError) as raised:
        system.validate()

    assert "routing_geometry_random_projections" in str(raised.value)


def test_the_routing_rule_still_composes_with_gradient_credit() -> None:
    _composed(
        geometry=GeometryConfig.routing(input_dim=64, output_dim=10, hidden_dims=(32,)),
        credit=CreditAssignmentConfig.gradient(),
    ).validate()


def test_an_inert_ntm_substrate_is_refused_by_name() -> None:
    """NTM's stock LSTM controller calls no substrate operator."""
    system = _composed(
        substrate=SubstrateConfig.analog(),
        geometry=GeometryConfig.ntm(input_dim=64, output_dim=10),
    )
    with pytest.raises(StructuralVoidError) as raised:
        system.validate()

    assert "ntm_substrate_inert" in str(raised.value)


def test_the_ntm_rule_still_composes_on_a_digital_substrate() -> None:
    _composed(geometry=GeometryConfig.ntm(input_dim=64, output_dim=10)).validate()


def test_fast_weights_are_not_refused_by_instantaneous_dynamics() -> None:
    """The removed dynamics/plasticity rule contradicted its own stored rows.

    Measured 2026-12-12: digits/mnist/split_mnist/xor with `fast_weights`
    trained at baseline (0.41/0.96/0.9995/1.0) and ran ~10x the starting
    system's wall time on mnist (296 s against 30 s). FastWeightPlasticity
    reads the pipeline's settled pre/post and updates ψ per batch; dynamics
    is not its carrier (TODO143).
    """
    from dataclasses import replace

    from computronium.measure.systems import reference_system, refusal_for

    ref = reference_system("xor", device="cpu")
    assert (
        refusal_for(replace(ref, plasticity="fast_weights"), "xor", device="cpu")
        is None
    )
    _composed(plasticity=PlasticityConfig.fast_weights()).validate()
