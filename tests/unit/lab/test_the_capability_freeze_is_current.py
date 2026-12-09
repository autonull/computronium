"""Lock R2/R3 (TODO128): the freeze is the tree, and derivation equals transcript.

The capability freeze is generated from the tree as it stands; this lock
fails the moment the committed freeze and the tree disagree — a pairing's
legality verdict included, since the pairings are probed through
``SystemConfig.validate`` into the freeze itself. The factory and ontology
maps are derived from the classes and discovery registries that own them
and must resolve to the transcript's entries, row for row.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

import pytest

from computronium.lab.capability import _AXIS_CONFIGS, FREEZE_PATH, build, canonical
from computronium.primitives.registry import (
    _CONFIG_FACTORIES,
    _ONTOLOGY_CLASSES,
    REGISTRY,
)

pytestmark = pytest.mark.timeout(300)

if TYPE_CHECKING:
    from collections.abc import Callable

_AXIS_OF = {
    "credit_assignment": "credit",
    "state_dynamics": "dynamics",
    "geometry": "geometry",
    "plasticity": "plasticity",
    "substrate": "substrate",
    "parameter_update": "update",
}


def _resolve(dotted: str) -> object:
    module_name, _, attr = dotted.rpartition(".")
    return getattr(importlib.import_module(module_name), attr)


def _resolve_factory(dotted: str) -> Callable[..., object]:
    module_name, _, factory_name = dotted.rpartition(".")
    cls = _resolve(module_name)
    return getattr(cls, factory_name)  # type: ignore[return-value]


def test_the_committed_freeze_is_byte_identical_to_the_tree() -> None:
    assert FREEZE_PATH.read_text(encoding="utf-8") == canonical(build())


def test_the_derived_factory_map_equals_the_transcript() -> None:
    # The transcript's one alias row: photonic names the optical factory.
    alias = _resolve_factory(_CONFIG_FACTORIES["primitive.substrate.photonic"])
    optical = _resolve_factory(_CONFIG_FACTORIES["primitive.substrate.optical"])
    assert alias.__func__ is optical.__func__
    for pid in sorted(REGISTRY):
        dotted = _CONFIG_FACTORIES[pid]
        axis = _AXIS_OF[pid.split(".")[1]]
        name = pid.split(".")[-1]
        config_cls = _resolve(_AXIS_CONFIGS[axis])
        derived = getattr(config_cls, name)
        assert _resolve_factory(dotted).__func__ is derived.__func__, pid  # type: ignore[attr-defined]


def test_the_derived_ontology_map_equals_the_transcript_where_discovered() -> None:
    from computronium.ontology.dynamics._registry import _DYNAMICS_REGISTRY
    from computronium.ontology.geometry import _GEOMETRY_REGISTRY
    from computronium.ontology.update import _UPDATE_REGISTRY

    discovered = {
        "state_dynamics": _DYNAMICS_REGISTRY,
        "geometry": _GEOMETRY_REGISTRY,
        "parameter_update": _UPDATE_REGISTRY,
    }
    for pid, dotted in sorted(_ONTOLOGY_CLASSES.items()):
        segment = pid.split(".")[1]
        registry = discovered.get(segment)
        if registry is None:
            continue
        entry = registry.all().get(pid.split(".")[-1])
        assert entry is not None, pid
        assert entry.cls is _resolve(dotted), pid
