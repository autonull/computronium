"""The substrate axis contract, parameterized by spec.

The case/reference seed contract is axis-independent and lives in
``tests/primitives/test_primitive_contract.py``. What is specific to a
substrate is the operation it realizes: a dense probe weight quantized to the
substrate's declared precision, the forward output as a tensor on the case's
device, and one declared ``IMPOSSIBLE`` row (a complex substrate cannot run
real-valued compute).
"""

from __future__ import annotations

import pytest
import torch

from computronium.primitives.cases import (
    IMPOSSIBLE,
    PrimitiveImpossibleError,
    cell_config,
)
from computronium.primitives.registry import list_primitives
from tests.primitives._contract import axis_specs, make_case, reference

SPECS = tuple(spec for spec in axis_specs("substrate") if spec.id not in IMPOSSIBLE)
IDS = [spec.id for spec in SPECS]


def _step(spec, seed: int = 0):
    case = make_case(spec, seed=seed)
    output = reference(spec, case)
    return case.extra["state"], output.weights[0], output.activations[0]


@pytest.mark.parametrize("spec", SPECS, ids=IDS)
def test_the_step_quantizes_a_probe_and_forwards_it(spec) -> None:
    """The probe weight is dense and square; the output keeps the input shape."""
    x, weight, output = _step(spec)
    width = x.shape[-1]
    assert weight.shape == (width, width), spec.id
    assert output.shape == x.shape, spec.id
    assert weight.numel() > 0 and output.numel() > 0, spec.id


@pytest.mark.parametrize("spec", SPECS, ids=IDS)
def test_the_step_stays_finite_on_the_case_device(spec) -> None:
    """Every output tensor is finite and lives where the case placed it."""
    x, weight, output = _step(spec)
    assert weight.device == x.device, spec.id
    assert output.device == x.device, spec.id
    assert torch.isfinite(weight.float()).all(), spec.id
    assert torch.isfinite(output.float()).all(), spec.id


@pytest.mark.parametrize("spec", SPECS, ids=IDS)
def test_the_step_follows_the_case_seed(spec) -> None:
    """The probe and its noise are seeded: two seeds move the output."""
    from computronium.acceleration.parity import digest

    first = reference(spec, make_case(spec, seed=0))
    second = reference(spec, make_case(spec, seed=1))
    assert digest(first) != digest(second), spec.id


def test_complex_is_the_declared_impossible_row() -> None:
    """A substrate the space refuses names its constraint, and only complex does."""
    assert IMPOSSIBLE == {
        "primitive.substrate.complex": "complex_substrate_real_compute"
    }
    spec = next(
        spec
        for spec in list_primitives("substrate")
        if spec.id == "primitive.substrate.complex"
    )
    with pytest.raises(PrimitiveImpossibleError) as refused:
        cell_config(spec)
    assert refused.value.constraint == IMPOSSIBLE[spec.id]


def test_the_registry_covers_every_substrate() -> None:
    """The contract runs over the registry's substrate rows, not a hand-kept list."""
    assert {spec.id for spec in SPECS} == {
        spec.id for spec in list_primitives("substrate") if spec.id not in IMPOSSIBLE
    }
