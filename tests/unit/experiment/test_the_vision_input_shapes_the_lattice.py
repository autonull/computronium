"""Lock W16: a vision input shapes the lattice; the budget ladders it.

A box's params are floats, so a tuple dimension cannot be declared in one.
The geometry builder refused every `spatial_lattice` cell without an
explicit `lattice_dims` (2 of 3 cifar10 cells at 1 epoch were
`spatial_lattice topology requires lattice_dims`), and the vision input now
supplies the shape: the lattice starts from the declared dims and the budget
constrains depth, then width.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.experiment.kernel._geometry_builders import (
    DEFAULT_LATTICE_DIMS,
    build_geometry_config_dispatch,
)

if TYPE_CHECKING:
    from computronium.ontology.geometry import GeometryConfig


def _lattice(**geometry: object) -> GeometryConfig:
    return build_geometry_config_dispatch(
        "spatial_lattice",
        input_shape=(3, 32, 32),
        output_dim=10,
        param_budget=50_000,
        geometry=geometry,
    )


def test_a_vision_input_starts_the_declared_lattice() -> None:
    """No box names a tuple, so the builder starts from the declared dims."""
    config = _lattice()
    assert len(config.lattice_dims) == len(DEFAULT_LATTICE_DIMS)
    assert all(size >= 1 for size in config.lattice_dims)


def test_a_declared_lattice_still_wins() -> None:
    config = _lattice(lattice_dims=(1, 1, 1))
    assert config.lattice_dims == (1, 1, 1)


def test_a_budget_constrains_the_lattice_not_the_declaration() -> None:
    """The budget narrows the dims; the declaration is the start."""
    declared = (2, 2, 2)
    tight = build_geometry_config_dispatch(
        "spatial_lattice",
        input_shape=(3, 32, 32),
        output_dim=10,
        param_budget=5_000,
        geometry={"lattice_dims": declared},
    )
    assert tight.lattice_dims != declared
    assert all(a <= b for a, b in zip(tight.lattice_dims, declared, strict=True))
