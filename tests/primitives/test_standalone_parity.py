"""Every available primitive runs one standalone training step.

The lock is the library contract, not the measure kernel: import the public
symbol, compose a minimal system with the primitive's own config factory, and
train one batch through ``SystemTrainer`` (``GraphSystemTrainer`` for a graph
topology). The two unavailable axis values are named, never skipped: adding or
removing one changes this test's population.

A primitive whose own axis needs a companion is repaired exactly as the
sampler's micro-cell builder repairs it: one axis off the base box, then two,
until the composer accepts the cell.
"""

from __future__ import annotations

import math
from importlib import import_module
from itertools import combinations, product
from typing import TYPE_CHECKING, cast

import pytest
import torch

from computronium.core.system_trainer import (
    GraphSystemTrainer,
    SystemTrainer,
    SystemTrainerConfig,
)
from computronium.core.system_trainer.factory import compose_system_from_configs
from computronium.core.system_trainer.joint import compose_joint_system_from_configs
from computronium.experiment.kernel.compose import compose_configs
from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
from computronium.experiment.schema.coordinate import DEFAULT_AXES, Coordinate
from computronium.primitives.registry import REGISTRY

if TYPE_CHECKING:
    from computronium.ontology import System
    from computronium.ontology.system import SystemConfig
    from computronium.primitives.protocol import PrimitiveSpec

BATCH = 4
OUTPUT_DIM = 4
TOKEN_LEN = 8
GRAPH_NODES = 8
IMAGE_SHAPE = (1, 4, 4)


def _values(axis: str) -> list[str]:
    """Available values on one axis, the base box's value first."""
    values = [
        name
        for name, spec in AXES_REGISTRIES[StructuralAxis(axis)].items()
        if spec.available
    ]
    default = DEFAULT_AXES[axis]
    if default in values:
        values.remove(default)
        values.insert(0, default)
    return values


def _unavailable() -> set[str]:
    return {
        spec.id
        for spec in REGISTRY.values()
        if spec.id.rsplit(".", 1)[-1] not in set(_values(spec.axis))
    }


def _available_specs() -> list[PrimitiveSpec]:
    """The registry rows every axis registry marks available."""
    unavailable = _unavailable()
    return [spec for spec in REGISTRY.values() if spec.id not in unavailable]


AVAILABLE_SPECS = tuple(sorted(_available_specs(), key=lambda spec: spec.id))
UNAVAILABLE_IDS = tuple(sorted(_unavailable()))
IDS = tuple(spec.id for spec in AVAILABLE_SPECS)


def _shape_for(geometry: str) -> tuple[int, ...]:
    if geometry == "causal_transformer":
        return (TOKEN_LEN,)
    if geometry == "graph":
        return (GRAPH_NODES, 4)
    return IMAGE_SHAPE


def _geometry_params(geometry: str) -> dict[str, object]:
    if geometry != "graph":
        return {}
    nodes = range(GRAPH_NODES)
    return {
        "edge_index": [
            list(nodes),
            [(node + 1) % GRAPH_NODES for node in nodes],
        ]
    }


def _attempt(
    axes: dict[str, str],
    shape: tuple[int, ...],
    geometry: dict[str, object],
) -> SystemConfig | None:
    """Compose one pinned cell, or ``None`` when the composer refuses it."""
    try:
        return compose_configs(
            coordinate=Coordinate.from_axes(axes),
            geometry=geometry,
            input_shape=shape,
            output_dim=OUTPUT_DIM,
        )
    except ValueError, TypeError, KeyError, RuntimeError:
        return None


def _cell(spec: PrimitiveSpec) -> SystemConfig:
    """A composed micro-cell that pins the spec's own axis value."""
    name = spec.id.rsplit(".", 1)[-1]
    axes = dict(DEFAULT_AXES) | {spec.axis: name}
    shape = _shape_for(axes["geometry"])
    geometry = _geometry_params(axes["geometry"])
    companions = [axis for axis in DEFAULT_AXES if axis != spec.axis]
    values = {axis: _values(axis) for axis in companions}

    cell = _attempt(axes, shape, geometry)
    if cell is not None:
        return cell
    for size in (1, 2):
        for moved in combinations(companions, size):
            for chosen in product(*(values[axis] for axis in moved)):
                trial = {**axes, **dict(zip(moved, chosen, strict=True))}
                cell = _attempt(trial, shape, geometry)
                if cell is not None:
                    return cell
    pytest.fail(f"{spec.id}: no companion combination composes a standalone cell")


def _system(cell: SystemConfig) -> System:
    joint = getattr(cell.plasticity, "plasticity_type", "null") != "null"
    if joint:
        return cast(
            "System",
            compose_joint_system_from_configs(
                cell.substrate,
                cell.geometry,
                cell.dynamics,
                cell.plasticity,
                cell.credit,
                cell.update,
                validate=False,
            ),
        )
    return compose_system_from_configs(
        cell.substrate,
        cell.geometry,
        cell.dynamics,
        cell.credit,
        cell.update,
    )


class _GraphData:
    """The node-classification surface ``GraphSystemTrainer`` reads."""

    _setup_done = True

    def __init__(self, x: torch.Tensor, y: torch.Tensor, edge_index: torch.Tensor):
        self._data: _GraphData = self
        self.x = x
        self.y = y
        self.edge_index = edge_index
        self.train_mask = torch.ones(x.shape[0], dtype=torch.bool)
        self.val_mask = self.train_mask.clone()
        self.test_mask = self.train_mask.clone()

    def setup(self) -> None:
        """The data is already built."""

    def to(self, device: object) -> _GraphData:
        _ = device
        return self


def _trainer_config() -> SystemTrainerConfig:
    return SystemTrainerConfig(
        max_epochs=1,
        batch_size=BATCH,
        device="cpu",
        limit_train_batches=1,
        limit_val_batches=1,
        log_every_n_steps=0,
        track_energy=False,
        track_flops=False,
        track_memory=False,
    )


def _history(cell: SystemConfig, system: System) -> list[dict[str, float]]:
    geometry = cell.geometry
    topology = geometry.topology_type
    output_dim = int(geometry.output_dim)
    if topology == "graph":
        nodes = range(GRAPH_NODES)
        data = _GraphData(
            x=torch.randn(GRAPH_NODES, int(geometry.input_dim)),
            y=torch.randint(0, output_dim, (GRAPH_NODES,)),
            edge_index=torch.tensor([
                list(nodes),
                [(node + 1) % GRAPH_NODES for node in nodes],
            ]),
        )
        return GraphSystemTrainer(
            system=system,
            config=_trainer_config(),
            train_data=data,
        ).fit()
    if topology == "causal_transformer":
        sequence = int(geometry.seq_len)
        batch = torch.randint(0, output_dim, (BATCH, sequence))
        target = torch.randint(0, output_dim, (BATCH * sequence,))
    elif topology == "nca":
        batch = torch.randn(BATCH, 1, *geometry.grid_hw)
        target = torch.randint(0, output_dim, (BATCH,))
    elif getattr(geometry, "sequence", False):
        batch = torch.randn(TOKEN_LEN, BATCH, int(geometry.input_dim))
        target = torch.randint(0, output_dim, (TOKEN_LEN, BATCH))
    else:
        batch = torch.randn(BATCH, int(geometry.input_dim))
        target = torch.randint(0, output_dim, (BATCH,))
    return SystemTrainer(
        system=system,
        config=_trainer_config(),
        train_data=[(batch, target)],
    ).fit()


@pytest.mark.timeout(300)
@pytest.mark.parametrize("spec", AVAILABLE_SPECS, ids=IDS)
def test_an_available_primitive_trains_standalone(spec: PrimitiveSpec) -> None:
    module_name, _, class_name = spec.ontology_class.rpartition(".")
    public = getattr(import_module(module_name), class_name)
    factory_module, factory_class, factory_name = spec.config_factory.rsplit(".", 2)
    config_class = getattr(import_module(factory_module), factory_class)
    factory = getattr(config_class, factory_name)

    assert callable(public)
    assert callable(factory)

    cell = _cell(spec)
    assert isinstance(getattr(cell, spec.axis), config_class)

    history = _history(cell, _system(cell))

    assert history, spec.id
    loss = history[-1].get("train_loss", history[-1].get("loss"))
    assert loss is not None and math.isfinite(float(loss)), spec.id


def test_the_unavailable_primitives_are_named_not_skipped() -> None:
    assert len(AVAILABLE_SPECS) == 75
    assert UNAVAILABLE_IDS == (
        "primitive.plasticity.rule_state",
        "primitive.plasticity.substrate_coupled",
    )
