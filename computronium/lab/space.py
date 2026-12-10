"""The lab's space: a box, its six axes, a star design and its seeds.

A **box** is one point in the six-axis space and nothing else: no schedule,
no seed, no store. Two boxes are matched when their structural axes match;
their params are part of the box, so a knob move is a different identity.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final

AXES: Final = (
    "substrate",
    "geometry",
    "dynamics",
    "plasticity",
    "credit",
    "update",
)


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


@dataclass(frozen=True, slots=True)
class Box:
    """One point in the six-axis space: a cell's identity, not its schedule."""

    substrate: str = "digital"
    geometry: str = "feedforward"
    dynamics: str = "instantaneous"
    plasticity: str = "null"
    credit: str = "gradient"
    update: str = "euclidean"
    params: tuple[tuple[str, float], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "params", tuple(sorted(dict(self.params).items())))
        for name, value in self.params:
            if not math.isfinite(float(value)):
                msg = f"param {name!r} is not finite: {value!r}"
                raise ValueError(msg)

    def params_dict(self) -> dict[str, float]:
        """The box's knobs, as the trainer reads them."""
        return dict(self.params)

    def structural(self) -> dict[str, str]:
        """The six axes, without the knobs."""
        return {name: getattr(self, name) for name in AXES}

    def key(self) -> str:
        """The box's identity: structural axes and params, hashed canonically."""
        return hashlib.sha256(_canonical(self.to_dict()).encode()).hexdigest()[:16]

    def to_dict(self) -> dict[str, object]:
        return {**self.structural(), "params": self.params_dict()}

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Box:
        params = data.get("params") or {}
        if not isinstance(params, Mapping):
            msg = f"box params must be a mapping, got {type(params).__name__}"
            raise TypeError(msg)
        return cls(
            **{name: str(data[name]) for name in AXES if name in data},
            params=tuple((str(k), float(v)) for k, v in params.items()),
        )

    def with_(self, **changes: object) -> Box:
        """A copy with axes and/or params changed; params merge, never replace."""
        params = self.params_dict()
        extra = changes.pop("params", None)
        if extra:
            if not isinstance(extra, Mapping):
                msg = f"params must be a mapping, got {type(extra).__name__}"
                raise TypeError(msg)
            params.update({str(k): float(v) for k, v in extra.items()})
        unknown = set(changes) - set(AXES)
        if unknown:
            msg = f"unknown axes {sorted(unknown)}; the axes are {AXES}"
            raise KeyError(msg)
        return replace(self, **changes, params=tuple(sorted(params.items())))

    def move(self, axis: str, value: str) -> Box:
        """The box with one structural axis moved; every other axis is held."""
        if axis not in AXES:
            msg = f"unknown axis {axis!r}; the axes are {AXES}"
            raise KeyError(msg)
        return replace(self, **{axis: str(value)})


def declared_step_size(primitive: str) -> float | None:
    """The update rule's own declared step size, from its config factory.

    ``step_size`` is not portable across step semantics: it is a
    gradient-relative lr for euclidean and a per-element displacement for
    adam, adafactor, lion and mean_norm. Measured 2026-12-07, digits/L1/10
    epochs: adam reads 0.908 at 1e-3 and 0.083 at the control's 0.1; mean_norm
    0.919 at 1e-3 and 0.083 at 0.1. The factory's default is that rule's own
    declaration, so an arm starts there rather than at the control's value.
    """
    import inspect

    from computronium.ontology.update import ParameterUpdateConfig

    factory = getattr(ParameterUpdateConfig, primitive, None)
    if not callable(factory):
        return None
    parameter = inspect.signature(factory).parameters.get("step_size")
    if parameter is None or not isinstance(parameter.default, int | float):
        return None
    return float(parameter.default)


def arm(reference: Box, axis: str, value: str) -> Box:
    """One axis moved, at the moved primitive's own declared knobs.

    A knob belongs to the primitive that declares it, not to the box it was
    copied from. Moving the update axis therefore seeds the new rule's own
    step size; every other axis keeps the reference's knobs, because those
    names are shared by declaration.
    """
    box = reference.move(axis, value)
    if axis != "update":
        return box
    step = declared_step_size(value)
    return box if step is None else box.with_(params={"update.step_size": step})


def star(reference: Box, levels: Mapping[str, Sequence[str]]) -> list[Box]:
    """The reference first, then one axis move per cell, all else held.

    The reference is the design's control, not a competing proposal: every
    treatment is paired against it at the same seed, so a contrast reads one
    axis. An axis value equal to the reference is skipped by value, not by
    position.
    """
    boxes = [reference]
    seen = {reference.key()}
    for axis in AXES:
        for value in levels.get(axis, ()):
            if str(value) == getattr(reference, axis):
                continue
            box = arm(reference, axis, str(value))
            if box.key() not in seen:
                seen.add(box.key())
                boxes.append(box)
    return boxes


#: The dev stage's screen: two paired seeds close or refuse an arm's move,
#: and a claim re-runs the same box at ``registration.MIN_SEEDS`` (5) before
#: a pre-registration is written. A screen at the claim's price is the
#: expensive mistake: 205 cells against 82 for the same split (V13).
SCREEN_SEEDS: Final = 2


def seed_plan(_master: int, n: int, *, confirmation: bool = False) -> tuple[int, ...]:
    """The replicate seeds every box runs at: ``0..n-1``, shared across boxes.

    The seed belongs to the replicate index, never to the box: box A and box
    B at replicate 0 are a pair. A derived master sequence gave 226 boxes 29
    distinct seeds (TODO123 D2), so pairing was impossible; the small fixed
    sequence is the pair. Confirmation seeds follow it, so a confirmation is
    a new sample, not a rerun.
    """
    if n <= 0:
        msg = f"a seed plan needs at least one replicate, got {n}"
        raise ValueError(msg)
    start = n if confirmation else 0
    return tuple(range(start, start + n))
