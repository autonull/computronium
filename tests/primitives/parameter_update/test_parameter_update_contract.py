"""The parameter-update axis contract, parameterized by spec.

The case/reference seed contract is axis-independent and lives in
``tests/primitives/test_primitive_contract.py``. What is specific to an update
law is the parameter mapping it returns: the input schema preserved, every
value finite, non-weight parameters untouched, and a positive step that moves
at least one learnable weight.
"""

from __future__ import annotations

import pytest
import torch

from computronium.ontology._utils import _learnable_weight_names
from computronium.ontology.update import update_from_config
from computronium.primitives.registry import list_primitives
from tests.primitives._contract import axis_specs, make_case, reference

SPECS = axis_specs("update")
IDS = [spec.id for spec in SPECS]


def _updated(
    spec, seed: int = 0
) -> tuple[dict[str, torch.Tensor], dict[str, torch.Tensor]]:
    """The case's input parameters and the reference step's updated mapping."""
    case = make_case(spec, seed=seed)
    updated = reference(spec, case).state["updated"]
    return case.extra["geometry"].params, updated


@pytest.mark.parametrize("spec", SPECS, ids=IDS)
def test_the_step_preserves_the_parameter_schema(spec) -> None:
    """The updated mapping has the input's keys and shapes, all finite."""
    params, updated = _updated(spec)
    assert set(updated) == set(params), spec.id
    for name, value in updated.items():
        assert value.shape == params[name].shape, (spec.id, name)
        assert torch.isfinite(value.float()).all(), (spec.id, name)


@pytest.mark.parametrize("spec", SPECS, ids=IDS)
def test_non_weight_parameters_pass_through_unchanged(spec) -> None:
    """A law moves learnable weights; a bias or scale parameter is frozen."""
    params, updated = _updated(spec)
    weights = set(_learnable_weight_names(params))
    for name, value in params.items():
        if name in weights:
            continue
        assert torch.equal(updated[name], value), (spec.id, name)


@pytest.mark.parametrize("spec", SPECS, ids=IDS)
def test_a_zero_gradient_step_keeps_the_schema(spec) -> None:
    """The law's own step on zero gradients stays defined and finite.

    A regularizer may move the parameters with no gradient; the contract is
    that the step is still total on the declared schema, never NaN.
    """
    case = make_case(spec, seed=0)
    cell = case.extra["cell"]
    geometry = case.extra["geometry"]
    params = dict(geometry.params)
    zeros = [torch.zeros_like(params[name]) for name in _learnable_weight_names(params)]
    updated = update_from_config(cell.update).step(params, zeros, geometry)
    assert set(updated) == set(params), spec.id
    for name, value in updated.items():
        assert value.shape == params[name].shape, (spec.id, name)
        assert torch.isfinite(value.float()).all(), (spec.id, name)


@pytest.mark.parametrize("spec", SPECS, ids=IDS)
def test_the_step_moves_a_learnable_weight(spec) -> None:
    """A positive declared step size changes at least one learnable weight."""
    params, updated = _updated(spec)
    names = _learnable_weight_names(params)
    assert names, spec.id
    assert any(not torch.equal(updated[name], params[name]) for name in names), spec.id


def test_the_registry_covers_every_update() -> None:
    """The contract runs over the registry's update rows, not a hand-kept list."""
    assert {spec.id for spec in SPECS} == {
        spec.id for spec in list_primitives("update")
    }
