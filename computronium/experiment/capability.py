"""The capability freeze: today's declared capability, generated, never edited.

``configs/lab/capability.json`` captures what the tree declares right now —
the six axes and their primitives (availability, accepted params, the
declared knob, target/token contracts), every factory's keyword signature,
the primitives registry's rows, each task's ruler/bar/floor, the flags each
``comp`` command reads, and every two-axis pairing's legality verdict under
``SystemConfig.validate``. A round regenerates it; a diff is either the
round's named intended change or a capability regression, and the round
stops (TODO128 capability freeze).
"""

from __future__ import annotations

import inspect
import itertools
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = ["FREEZE_PATH", "build", "canonical"]

#: The committed freeze. ``experiment`` sits two levels below the repo root.
FREEZE_PATH = Path(__file__).resolve().parents[2] / "configs/lab/capability.json"

#: Canonical probe arguments for factory keyword-only parameters a pairing
#: probe must supply (geometry topologies are sized by the task). Values are
#: the smallest plausible box; only legality is read from the probe.
_PROBE_ARGS: dict[str, object] = {
    "input_dim": 64,
    "output_dim": 10,
    "hidden_dims": (32,),
    "hidden_dim": 32,
    "conv_channels": (8,),
    "in_channels": 1,
    "input_hw": (8, 8),
    "pool_hw": (4, 4),
    "channels": 16,
    "grid_hw": (8, 8),
    "lattice_dims": (4, 4, 4),
    "num_layers": 2,
    "vocab_size": 100,
    "d_model": 32,
    "n_layers": 2,
    "n_heads": 4,
    "seq_len": 16,
}

#: One config class per axis: the factories that declare the primitives.
_AXIS_CONFIGS = {
    "substrate": "computronium.ontology.substrate.SubstrateConfig",
    "geometry": "computronium.ontology.geometry.GeometryConfig",
    "dynamics": "computronium.ontology.dynamics.StateDynamicsConfig",
    "plasticity": "computronium.state.transitions.PlasticityConfig",
    "credit": "computronium.ontology.credit.CreditAssignmentConfig",
    "update": "computronium.ontology.update.ParameterUpdateConfig",
}


def _resolve(dotted: str) -> Any:
    module_name, _, attr = dotted.rpartition(".")
    module = __import__(module_name, fromlist=[attr])
    return getattr(module, attr)


def _value(value: Any) -> Any:
    """JSON-stable form of a declared default/member: repr, never identity."""
    return repr(value)


def _axes_section() -> dict[str, Any]:
    from computronium.experiment.schema.axis import NO_DEFAULT, StructuralAxis
    from computronium.experiment.schema.seed_registries import seed_all_registries

    seed_all_registries()
    section: dict[str, Any] = {}
    for axis in StructuralAxis:
        from computronium.experiment.schema.axis import AXES_REGISTRIES

        registry = AXES_REGISTRIES[axis]
        primitives: dict[str, Any] = {}
        for name in sorted(registry.keys()):
            spec = registry[name]
            params = []
            for hp in spec.topology_params:
                params.append({
                    "name": hp.name,
                    "domain": {
                        "members": (
                            None
                            if hp.domain.members is None
                            else [_value(m) for m in hp.domain.members]
                        ),
                        "lo": hp.domain.lo,
                        "hi": hp.domain.hi,
                        "scale": str(hp.domain.scale),
                    },
                    "axis_kind": str(hp.axis_kind),
                    "override_scope": hp.override_scope,
                    "prior": hp.prior,
                    "primary": hp.primary,
                    "has_default": hp.default is not NO_DEFAULT,
                    "default": None if hp.default is NO_DEFAULT else _value(hp.default),
                    "availability": (
                        None if hp.availability is None else repr(hp.availability)
                    ),
                })
            primitives[name] = {
                "available": spec.available,
                "unavailable_reason": spec.unavailable_reason,
                "description": spec.description,
                "accepted_params": sorted(spec.accepted_params),
                "target_kind": spec.target_kind,
                "reads_tokens": spec.reads_tokens,
                "token_capable": spec.token_capable,
                "estimator_kind": str(spec.estimator_kind),
                "bias_reference": str(spec.bias_reference),
                "prior": spec.prior,
                "override_scope": spec.override_scope,
                "availability_predicate": (
                    None
                    if spec.availability_predicate is None
                    else repr(spec.availability_predicate)
                ),
                "topology_params": params,
            }
        section[axis.value] = primitives
    return section


def _factories_section() -> dict[str, Any]:
    section: dict[str, Any] = {}
    for axis, dotted in _AXIS_CONFIGS.items():
        cls = _resolve(dotted)
        factories: dict[str, Any] = {}
        for name, member in sorted(vars(cls).items()):
            if name == "hyperparameters" or not isinstance(member, classmethod):
                continue
            params = []
            for param in inspect.signature(member.__func__).parameters.values():
                if param.name == "cls":
                    continue
                params.append({
                    "name": param.name,
                    "has_default": param.default is not inspect.Parameter.empty,
                    "default": (
                        None
                        if param.default is inspect.Parameter.empty
                        else _value(param.default)
                    ),
                })
            factories[name] = params
        section[axis] = {"config_class": dotted, "factories": factories}
    return section


def _primitives_section() -> dict[str, Any]:
    from computronium.primitives.registry import REGISTRY

    section: dict[str, Any] = {}
    for pid in sorted(REGISTRY):
        spec = REGISTRY[pid]
        section[pid] = {
            "axis": spec.axis,
            "name": spec.name,
            "equations": spec.equations,
            "invariants": list(spec.invariants),
            "task_families": list(spec.task_families),
            "ontology_class": (
                f"{spec.ontology_class.__module__}.{spec.ontology_class.__qualname__}"
                if isinstance(spec.ontology_class, type)
                else str(spec.ontology_class)
            ),
            "config_factory": spec.config_factory,
            "reference_entrypoint": spec.reference_entrypoint,
            "kernel_status": spec.kernel_status,
            "kernel_entrypoint": spec.kernel_entrypoint,
            "kernel_technology": spec.kernel_technology,
            "kernel_status_reason": spec.kernel_status_reason,
            "supported_backends": list(spec.supported_backends),
            "available": spec.available,
            "capability_card": spec.capability_card,
            "summary": spec.summary,
            "invariants_notes": spec.invariants_notes,
            "tags": list(spec.tags),
        }
    return section


def _tasks_section() -> dict[str, Any]:
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    registry = get_task_registry()
    section: dict[str, Any] = {}
    for task_id in sorted(registry.task_ids()):
        task = registry.get(task_id)
        bar = primary_pass_bar(task)
        section[task_id] = {
            "resolution": task.resolution,
            "learning_floor": task.learning_floor,
            "primary_objective": _value(task.primary_objective),
            "bar": (
                None
                if bar is None
                else {
                    "metric_key": bar.metric_key,
                    "direction": str(bar.direction),
                    "value": bar.value,
                    "floor": bar.floor,
                }
            ),
        }
    return section


def _comp_flags_section() -> dict[str, Any]:
    """Each command's accepted flags, read from the parser itself.

    The parser is the one home (TODO128 R5): each subparser declares exactly
    the flags its handler reads, so the freeze derives the flag sets from
    the built parser's actions instead of re-reading handler bodies.
    """
    import argparse

    from computronium.measure.cli import _parser

    parser = _parser()
    subparsers = next(
        action
        for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    )
    commands: dict[str, Any] = {}
    for name, sub in subparsers.choices.items():
        commands[name] = sorted(
            action.dest for action in sub._actions if action.dest != "help"
        )
    return dict(sorted(commands.items()))


def build_config(axis: str, name: str) -> Any:
    """The config object one axis factory builds for ``name``.

    The pairing probe and the legality-drift census both compose cells from
    factory names, so they read the same builder (TODO128 R3).
    """
    cls = _resolve(_AXIS_CONFIGS[axis])
    factory = getattr(cls, name)
    kwargs = {
        param.name: _PROBE_ARGS.get(param.name, 1)
        for param in inspect.signature(factory).parameters.values()
        if param.default is inspect.Parameter.empty
    }
    return factory(**kwargs)


def _pairings_section(axes: Mapping[str, Any]) -> dict[str, Any]:
    """Every two-axis pairing's verdict, probed through ``SystemConfig.validate``.

    The base coordinate is ``DEFAULT_AXES``, so a pairing reads as a
    composed system plus one moved coordinate.
    """
    from computronium.core.exceptions import StructuralVoidError
    from computronium.experiment.schema.coordinate import DEFAULT_AXES
    from computronium.ontology.system import SystemConfig

    order = tuple(DEFAULT_AXES)
    defaults = dict(DEFAULT_AXES)
    built: dict[str, dict[str, Any]] = {
        axis: {name: build_config(axis, name) for name in axes[axis]} for axis in order
    }
    section: dict[str, Any] = {}
    for axis_a, axis_b in itertools.combinations(order, 2):
        pair: dict[str, Any] = {}
        for name_a in sorted(axes[axis_a]):
            row: dict[str, Any] = {}
            for name_b in sorted(axes[axis_b]):
                config = SystemConfig(**{
                    axis: built[axis][
                        name_a
                        if axis == axis_a
                        else name_b
                        if axis == axis_b
                        else defaults[axis]
                    ]
                    for axis in order
                })
                try:
                    config.validate()
                    row[name_b] = "ok"
                except StructuralVoidError:
                    row[name_b] = "illegal"
                except Exception as exc:  # ruff: ignore[blind-except] - the verdict names the failure type
                    row[name_b] = f"error:{type(exc).__name__}"
            pair[name_a] = row
        section[f"{axis_a}|{axis_b}"] = pair
    return section


def build() -> dict[str, Any]:
    """The freeze from the tree as it stands: derived, never hand-written."""
    axes = _axes_section()
    return {
        "axes": axes,
        "comp_flags": _comp_flags_section(),
        "factories": _factories_section(),
        "pairings": _pairings_section(axes),
        "primitives": _primitives_section(),
        "tasks": _tasks_section(),
    }


def canonical(payload: Mapping[str, Any]) -> str:
    """The freeze's byte form: sorted keys, two-space indent, final newline."""
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
