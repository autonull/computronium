"""Lock: a declared parameter ceiling sizes the cell, and the cell honours it.

TODO46 §8 session 6, the first of the remaining-work items. Three claims, each
of which was false before:

* a spec's ceiling reaches the composition **and** the space, so the space
  never screens a small cell for a run that will train a large one
* derived sizing is fitted against the built module's parameter count, not
  against an estimate of it — the estimators under-counted conv (channels
  alone, no spatial extent) and NTM (memory slots alone), so a cell was
  declared legal at four times its ceiling
* a cell that cannot honour its ceiling does not pass the gate, and says so

The geometry rows are here too, because a registered primitive the kernel cannot
train is a claim the run makes and then withdraws per cell (``tile`` had a
backend alias and no factory; ``nca`` has a state-grid contract the trainer
does not meet, and is retired with its reason recorded).
"""

from __future__ import annotations

import pytest

from computronium.experiment.execution import (
    TaskShape,
    cell_record,
    compose_cell_system,
    generate_candidates,
    geometry_param_count,
    search_space_from_spec,
    task_shape,
)
from computronium.experiment.schema import (
    AXES_REGISTRIES,
    CONSTRAINTS_REGISTRY,
    MEASURED_PARAM_BUDGET,
    PARAM_BUDGET_TOLERANCE,
    Coordinate,
    FailureCause,
    GateVerdict,
    InactiveHyperparameterError,
    Provenance,
    RunSpec,
    Schedule,
    StructuralAxis,
)

_TRAINABLE_TOPOLOGIES = (
    "feedforward",
    "recurrent",
    "attention",
    "causal_transformer",
    "tile",
    "tile_mesh",
    "conv",
    "spatial_lattice",
    "ntm",
)

# A cell over this ceiling cannot be composed at any budget: the floor of a
# geometry is larger than the budget itself, which is how the gate is exercised
# without a huge cell.
_UNREACHABLE_CEILING = 10


def _spec(param_budget: int = MEASURED_PARAM_BUDGET) -> RunSpec:
    return RunSpec(
        profile="ceiling",
        task="digits",
        objectives=("validation_accuracy",),
        epochs=1,
        param_budget=param_budget,
    )


def _coordinate(topology: str, **params: object) -> Coordinate:
    # Topologies with a separate output projection cannot receive gradient under
    # instantaneous dynamics; a local credit reaches those weights (TODO61 §1.1).
    # causal_transformer rejects target_inversion/temporal_trace (activation chain
    # carries inputs only); use random_projections instead.
    output_proj = {
        "recurrent",
        "attention",
        "tile",
        "tile_mesh",
        "conv",
        "spatial_lattice",
    }
    if topology == "causal_transformer":
        credit = "random_projections"
    elif topology in output_proj:
        credit = "target_inversion"
    else:
        credit = "gradient"
    return Coordinate(
        substrate="digital",
        geometry=topology,
        dynamics="instantaneous",
        plasticity="null",
        credit=credit,
        update="euclidean",
        params={f"geometry.{k}": v for k, v in params.items()},
    )


def _schedule(param_budget: int = MEASURED_PARAM_BUDGET) -> Schedule:
    return Schedule(
        fidelity="L0",
        seed=0,
        n_seeds=1,
        epochs=1,
        batch_limit=2,
        budget_id="ceiling",
        task_id="digits",
        param_budget=param_budget,
    )


def _provenance() -> Provenance:
    return Provenance(
        env={},
        dataset="digits",
        dataset_version="1.0",
        code_sha="test",
        policy="test",
        links={"run_id": "ceiling"},
    )


@pytest.mark.parametrize("topology", _TRAINABLE_TOPOLOGIES)
def test_a_ceiling_bounds_every_trainable_geometry(topology: str) -> None:
    """Derived sizing is fitted to the built module, so every cell fits."""
    # causal_transformer is token-only; it cannot build against an image shape.
    shape = (
        TaskShape((128,), 65)
        if topology == "causal_transformer"
        else task_shape("digits")
    )
    # The lattice factory refuses to invent an extent; the fixture names it.
    geometry = {"lattice_dims": (4, 4, 4)} if topology == "spatial_lattice" else {}
    cell = compose_cell_system(
        coordinate=_coordinate(topology),
        geometry=geometry,
        input_shape=shape.input_shape,
        output_dim=shape.output_dim,
        param_budget=MEASURED_PARAM_BUDGET,
    )
    assert cell.param_count <= MEASURED_PARAM_BUDGET * (1 + PARAM_BUDGET_TOLERANCE)
    assert cell.param_count == geometry_param_count(cell.config.geometry)


def test_the_space_screens_at_the_size_the_run_will_train() -> None:
    """A proposed cell is one the evaluator can build *and* afford."""
    spec = _spec()
    cells = generate_candidates(
        spec, search_space_from_spec(spec), shape=task_shape, limit=8
    )
    assert cells
    shape = task_shape("digits")
    for coordinate, schedule in cells:
        assert schedule.param_budget == MEASURED_PARAM_BUDGET
        cell = compose_cell_system(
            coordinate=coordinate,
            geometry={},
            input_shape=shape.input_shape,
            output_dim=shape.output_dim,
            param_budget=schedule.param_budget,
        )
        assert cell.param_count <= MEASURED_PARAM_BUDGET * (1 + PARAM_BUDGET_TOLERANCE)


def test_a_ceiling_changes_the_measurement_not_the_cell() -> None:
    """The ceiling is part of the schedule, so cells differing only by it differ."""
    coordinate = _coordinate("feedforward")
    bounded, unbounded = _schedule(), _schedule(0)
    assert coordinate.cell_key() == coordinate.cell_key()
    assert coordinate.measurement_key(bounded) != coordinate.measurement_key(unbounded)
    assert bounded.to_dict()["param_budget"] == MEASURED_PARAM_BUDGET
    assert Schedule.from_dict(bounded.to_dict()) == bounded


def test_a_swept_width_is_honoured_while_the_ceiling_sizes_the_depth() -> None:
    """Honouring one knob must not silently discard the other."""
    shape = task_shape("digits")
    cell = compose_cell_system(
        coordinate=_coordinate("feedforward", hidden_dim=16),
        geometry={},
        input_shape=shape.input_shape,
        output_dim=shape.output_dim,
        param_budget=MEASURED_PARAM_BUDGET,
    )
    assert cell.config.geometry.hidden_dims == (16,) * cell.config.geometry.num_layers


def test_a_conv_cell_refuses_a_hidden_width_knob() -> None:
    """Conv sizes its channel ladder; hidden_dim is not a conv knob (TODO158 D1)."""
    from computronium.experiment.schema.geometry_keys import allowed_geometry_keys

    assert "hidden_dim" not in allowed_geometry_keys("conv")
    assert "conv_channels" in allowed_geometry_keys("conv")
    shape = task_shape("digits")
    with pytest.raises(InactiveHyperparameterError):
        compose_cell_system(
            coordinate=_coordinate("conv", hidden_dim=64, num_layers=2),
            geometry={},
            input_shape=shape.input_shape,
            output_dim=shape.output_dim,
            param_budget=50_000,
        )


def test_a_conv_cell_with_an_explicit_channel_ladder_respects_the_ceiling() -> None:
    """An explicit conv width is a request, not an exemption from the ceiling."""
    shape = task_shape("digits")
    cell = compose_cell_system(
        coordinate=_coordinate("conv"),
        geometry={"conv_channels": (256, 128, 64)},
        input_shape=shape.input_shape,
        output_dim=shape.output_dim,
        param_budget=50_000,
    )
    assert cell.param_count <= 50_000
    assert cell.param_count == geometry_param_count(cell.config.geometry)


def test_a_cell_that_cannot_honour_its_ceiling_does_not_pass() -> None:
    """A ceiling nobody can meet is reported, not absorbed."""
    record = cell_record(
        _coordinate("feedforward"), _schedule(_UNREACHABLE_CEILING), _provenance(), {}
    )
    assert record.status.gate_verdict is GateVerdict.FAIL
    assert str(_UNREACHABLE_CEILING) in record.status.defect
    assert record.status.cause is FailureCause.CONSTRAINT_VIOLATION


def test_the_tolerance_is_declared_once() -> None:
    """The registered predicate and the gate read the same number."""
    predicate = str(CONSTRAINTS_REGISTRY["param_budget_fairness"].predicate)
    assert str(1 + PARAM_BUDGET_TOLERANCE) in predicate


def test_the_task_shape_reaches_a_spatial_topology() -> None:
    """Conv channels and extent are the task's, not 3x28x28 (D16)."""
    shape = task_shape("digits")
    cell = compose_cell_system(
        coordinate=_coordinate("conv"),
        geometry={},
        input_shape=shape.input_shape,
        output_dim=shape.output_dim,
        param_budget=MEASURED_PARAM_BUDGET,
    )
    assert cell.config.geometry.in_channels == shape.input_shape[0]
    assert cell.config.geometry.input_hw == shape.input_shape[1:]


@pytest.mark.parametrize("name", ("tile", "tile_mesh", "conv", "ntm"))
def test_a_registered_geometry_is_composable(name: str) -> None:
    """A registered row the composer cannot build is a claim the run withdraws."""
    assert AXES_REGISTRIES[StructuralAxis.GEOMETRY][name].available
    shape = task_shape("digits")
    cell = compose_cell_system(
        coordinate=_coordinate(name),
        geometry={},
        input_shape=shape.input_shape,
        output_dim=shape.output_dim,
    )
    assert cell.config.geometry.topology_type == name


def test_geometry_has_no_name_translation_table() -> None:
    """Geometry hyperparameters are named for the keys the normalizer reads.

    ``_GEOMETRY_ALIASES`` was a translation table; it is gone (TODO61 §11.1), so
    ``num_layers`` reaches the builder as ``num_layers`` and ``hidden_dim`` as
    ``hidden_dim``. A re-introduced alias would be a name that can miss its
    consumer again.
    """
    from computronium.experiment.schema import geometry_keys

    assert not hasattr(geometry_keys, "GEOMETRY_ALIASES")
    assert "num_layers" in geometry_keys.allowed_geometry_keys("feedforward")
    assert "depth" not in geometry_keys.allowed_geometry_keys("feedforward")
