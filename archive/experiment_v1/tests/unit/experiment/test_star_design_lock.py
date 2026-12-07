"""Lock: the loop's search pairs every move with its reference (TODO124 R2).

The 2026-12-07 hour returned 0 contrasts: a factorial walk varies several axes
per cell, so no two cells at one seed differ in a single axis. The star spends
one cell at the declared reference box, then moves one axis per cell from it,
and the contrast design's control is that same box. Both halves are read from
the spec's one ``reference`` declaration.
"""

from __future__ import annotations

from itertools import islice

from computronium.experiment.execution.contrast_design import (
    Factor,
    create_ofat_design,
)
from computronium.experiment.execution.stages_impl import _design_factors
from computronium.experiment.kernel.search_space import (
    iter_candidates,
    search_space_from_spec,
)
from computronium.experiment.schema import AxisSelection, RunSpec, StructuralAxis

_REFERENCE = {
    "substrate": "digital",
    "geometry": "feedforward",
    "dynamics": "instantaneous",
    "plasticity": "null",
    "credit": "gradient",
    "update": "euclidean",
}


def _star_spec() -> RunSpec:
    """A task's star design: the base box and the axes it may move."""
    return RunSpec(
        profile="star-lock",
        task="digits",
        objectives=("validation_accuracy",),
        fidelity="L0",
        n_seeds=1,
        epochs=1,
        budget_seconds=60.0,
        param_budget=10_000,
        policy="round_robin_grid",
        axes=(
            AxisSelection(
                axis=StructuralAxis.SUBSTRATE, primitives=("digital", "sparse")
            ),
            AxisSelection(
                axis=StructuralAxis.GEOMETRY, primitives=("feedforward", "recurrent")
            ),
            AxisSelection(
                axis=StructuralAxis.DYNAMICS,
                primitives=("instantaneous", "energy_minimization"),
            ),
            AxisSelection(axis=StructuralAxis.PLASTICITY, primitives=("null",)),
            AxisSelection(
                axis=StructuralAxis.CREDIT,
                primitives=("gradient", "random_projections"),
            ),
            AxisSelection(axis=StructuralAxis.UPDATE, primitives=("euclidean", "adam")),
        ),
        reference=dict(_REFERENCE),
    )


def test_the_first_cell_is_the_reference_box() -> None:
    """The stream's head is the control the surface pairs against."""
    spec = _star_spec()
    cells = list(
        islice(
            iter_candidates(
                spec,
                search_space_from_spec(spec),
                check_composable=False,
                use_void_cache=False,
            ),
            1,
        )
    )
    coordinate, schedule = cells[0]
    assert schedule.task_id == "digits"
    assert {name: getattr(coordinate, name) for name in _REFERENCE} == _REFERENCE


def test_every_star_cell_moves_one_axis_from_the_reference() -> None:
    """One axis per cell, and no hyperparameter moves with it."""
    spec = _star_spec()
    cells = [
        coordinate
        for coordinate, _schedule in islice(
            iter_candidates(
                spec,
                search_space_from_spec(spec),
                check_composable=False,
                use_void_cache=False,
            ),
            6,
        )
    ]
    reference_cell, moves = cells[0], cells[1:]
    moved = [
        [name for name in _REFERENCE if getattr(cell, name) != _REFERENCE[name]]
        for cell in moves
    ]
    assert all(len(axes) == 1 for axes in moved)
    assert {axes[0] for axes in moved} == {
        "substrate",
        "geometry",
        "dynamics",
        "credit",
        "update",
    }
    # No sweep rides along: a moved axis changes only its own hyperparameters,
    # and every other param stays the reference box's.
    assert all(
        {
            key: value
            for key, value in cell.params.items()
            if not key.startswith(f"{axes[0]}.")
        }
        == {
            key: value
            for key, value in reference_cell.params.items()
            if not key.startswith(f"{axes[0]}.")
        }
        for cell, axes in zip(moves, moved, strict=True)
    )


def test_the_designs_control_is_the_declared_reference() -> None:
    """The design's base level is the reference, not the alphabet's first."""
    spec = _star_spec()
    design = create_ofat_design(
        _design_factors(search_space_from_spec(spec)),
        base_levels=dict(spec.reference),
        seed=0,
    )
    control, treated = design.assignments[0], design.assignments[1:]
    assert control.matched_group == "control"
    assert control.factor_assignments == _REFERENCE
    moved = [
        {
            name
            for name, value in assignment.factor_assignments.items()
            if value != _REFERENCE[name]
        }
        for assignment in treated
    ]
    assert all(len(axes) == 1 for axes in moved)
    assert {next(iter(axes)) for axes in moved} == {
        "substrate",
        "geometry",
        "dynamics",
        "credit",
        "update",
    }


def test_a_reference_level_the_design_lists_later_is_the_control() -> None:
    """A base level is skipped by value, not by position (the OFAT defect)."""
    design = create_ofat_design(
        [Factor(name="update", levels=("adam", "euclidean"))],
        base_levels={"update": "euclidean"},
    )
    assert design.assignments[0].factor_assignments == {"update": "euclidean"}
    assert [a.factor_assignments["update"] for a in design.assignments[1:]] == ["adam"]


def test_a_reference_the_run_does_not_declare_is_refused() -> None:
    """A base box outside the run's primitives fails at the boundary."""
    import pytest

    with pytest.raises(ValueError, match="not one of the run's primitives"):
        _star_spec().model_copy(
            update={"reference": {**_REFERENCE, "geometry": "convolutional"}}
        ).model_validate(
            _star_spec()
            .model_copy(
                update={"reference": {**_REFERENCE, "geometry": "convolutional"}}
            )
            .model_dump()
        )
