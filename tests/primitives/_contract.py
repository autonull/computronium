"""Shared machinery for the per-axis primitive contracts (TODO91 S1d).

Each axis contract asserts the same properties of every registered spec on that
axis. This module resolves a spec to its case factory and entrypoint so a new
primitive is covered by registering it, not by copying a test triple.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import torch

from computronium.primitives.protocol import (
    PrimitiveCase,
    PrimitiveSpec,
    ReferenceAdapter,
)
from computronium.primitives.registry import list_primitives


def axis_specs(axis: str) -> tuple[PrimitiveSpec, ...]:
    """Every primitive spec on ``axis``, sorted by ID."""
    return tuple(sorted(list_primitives(axis), key=lambda spec: spec.id))


def make_case(spec: PrimitiveSpec, **kwargs: Any) -> PrimitiveCase:
    """Build a universal case from the spec."""
    adapter = ReferenceAdapter(spec)
    task_id = kwargs.get("task_id", "mnist")
    box = kwargs.get("box", {})
    seed = kwargs.get("seed", 0)
    return adapter.make_task_case(task_id, box, seed)


def reference(spec: PrimitiveSpec, case: Any) -> Any:
    """Run the spec's reference entrypoint on ``case``."""
    adapter = ReferenceAdapter(spec)
    return adapter.reference_step(case)


def payload(case: Any) -> dict[str, Any]:
    """The case's seed-derived structure, with its config excluded.

    Config carries the seed itself, so including it would make any two seeds
    differ trivially; the payload is what a case factory must actually vary.
    """
    if dataclasses.is_dataclass(case) and not isinstance(case, type):
        fields = {
            field.name: getattr(case, field.name)
            for field in dataclasses.fields(case)
            if field.name != "config"
        }
    else:
        fields = {key: value for key, value in vars(case).items() if key != "config"}
    return fields


def tensors(value: Any) -> list[torch.Tensor]:
    """Every tensor nested in ``value``, in traversal order."""
    match value:
        case torch.Tensor():
            return [value]
        case torch.nn.Module():
            return [*value.parameters(), *value.buffers()]
        case dict():
            return [tensor for item in value.values() for tensor in tensors(item)]
        case list() | tuple():
            return [tensor for item in value for tensor in tensors(item)]
        case _ if dataclasses.is_dataclass(value) and not isinstance(value, type):
            return [
                tensor
                for field in dataclasses.fields(value)
                for tensor in tensors(getattr(value, field.name))
            ]
        case _:
            return []
