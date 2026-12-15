"""The FA feedback is rebuilt when the geometry changes, and never mis-multiplied.

``tiny_shakespeare`` with ``credit=random_projections`` and a
``causal_transformer`` geometry failed in training:

    RuntimeError: mm: mat1 and mat2 shapes cannot be multiplied
    (4096x40 and 120x40)

at ``RandomProjectionsCredit._transformer_path``, and only on some runs:
the feedback matrices were built once per credit instance and reused, so a
matrix from another geometry decided the outcome. The cache is now keyed by
the weight names and their widths, and a chain its widths cannot support is
refused by name (the layered path's contract), not by a shape error deep in
a matmul.
"""

from __future__ import annotations

import pytest
import torch

from computronium.ontology._utils import _learnable_weight_names
from computronium.ontology.credit import RandomProjectionsCredit
from computronium.ontology.geometry import (
    Geometry,
    GeometryConfig,
    geometry_from_config,
)

ROWS = 8
VOCAB = 3


def _geometry(d_model: int) -> Geometry:
    config = GeometryConfig.causal_transformer(
        vocab_size=VOCAB, d_model=d_model, n_layers=1, n_heads=1, seq_len=ROWS
    )
    return geometry_from_config(config)


def _acts(geometry: Geometry) -> list[torch.Tensor]:
    names = _learnable_weight_names(geometry.params)
    acts = [torch.randn(ROWS, int(geometry.params[name].shape[1])) for name in names]
    acts.append(torch.randn(ROWS, VOCAB))
    return acts


def _walk(credit: RandomProjectionsCredit, geometry: Geometry) -> list[torch.Tensor]:
    names = _learnable_weight_names(geometry.params)
    delta = torch.randn(ROWS, VOCAB)
    try:
        return credit._transformer_path(_acts(geometry), names, delta, geometry)
    except RuntimeError as exc:
        assert "layered FA contract" in str(exc), str(exc)
        return []


@pytest.mark.parametrize("d_model", [4, 8])
def test_a_transformer_walk_never_mis_multiplies_feedback(d_model: int) -> None:
    geometry = _geometry(d_model)
    names = _learnable_weight_names(geometry.params)

    grads = _walk(RandomProjectionsCredit(), geometry)

    for name, grad in zip(names, grads, strict=False):
        assert tuple(grad.shape) == tuple(geometry.params[name].shape)


def test_a_second_geometry_does_not_reuse_the_first_feedback() -> None:
    credit = RandomProjectionsCredit()

    _walk(credit, _geometry(4))
    second = _geometry(8)
    names = _learnable_weight_names(second.params)

    grads = _walk(credit, second)

    for name, grad in zip(names, grads, strict=False):
        assert tuple(grad.shape) == tuple(second.params[name].shape)
