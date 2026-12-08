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

import ast
import inspect
import itertools
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = ["FREEZE_PATH", "build", "canonical"]

#: The committed freeze. ``lab`` sits two levels below the repo root.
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
            "compatible_geometries": list(spec.compatible_geometries),
            "compatible_dynamics": list(spec.compatible_dynamics),
            "requires_readout_error": spec.requires_readout_error,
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
    """Each command's direct ``args.*`` reads, parsed from ``cli.py``.

    The shared parser declares one flag set for every command (TODO128 R5
    deletes it); until then this records what each handler actually reads:
    its own body plus the reads of the helpers it calls directly.
    """
    source = Path(__file__).with_name("cli.py")
    tree = ast.parse(source.read_text(encoding="utf-8"))
    functions: dict[str, ast.FunctionDef] = {
        node.name: node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
    }

    def reads(fn: ast.FunctionDef, seen: frozenset[str] = frozenset()) -> set[str]:
        found: set[str] = set()
        for node in ast.walk(fn):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "args"
            ):
                found.add(node.attr)
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in functions
                and node.func.id not in seen
            ):
                found |= reads(functions[node.func.id], seen | {node.func.id})
        return found

    commands: dict[str, Any] = {}
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "_COMMANDS"
                for target in node.targets
            )
            and isinstance(node.value, ast.Dict)
        ):
            continue
        for key, value in zip(node.value.keys, node.value.values, strict=True):
            if isinstance(key, ast.Constant) and isinstance(value, ast.Name):
                fn = functions.get(value.id)
                commands[str(key.value)] = sorted(reads(fn)) if fn is not None else []
    return dict(sorted(commands.items()))


def _build_config(axis: str, name: str) -> Any:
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

    The base box is the lab's own default per axis (``space.Box``), so a
    pairing reads as the lab would compose it plus one moved coordinate.
    """
    from computronium.core.exceptions import StructuralVoidError
    from computronium.lab.space import AXES, Box
    from computronium.ontology.system import SystemConfig

    defaults = {axis: getattr(Box(), axis) for axis in AXES}
    built: dict[str, dict[str, Any]] = {
        axis: {name: _build_config(axis, name) for name in axes[axis]} for axis in AXES
    }
    section: dict[str, Any] = {}
    for axis_a, axis_b in itertools.combinations(AXES, 2):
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
                    for axis in AXES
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
