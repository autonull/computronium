"""Axis specification and primitive registration for the experiment ontology.

Axis system (L1 from Remediation Ledger):
- StructuralAxis: the six ontology axes (Substrate, Geometry, Dynamics, Plasticity, Credit, Update)
- AxisKind: four-kind type system for hyperparameters (STRUCTURAL, CONTINUOUS, INTEGER, CATEGORICAL)
- AxisSpec: unified specification with Domain, availability, prior, override_scope, topology_params
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, Literal, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Mapping

    from computronium.core.identity_card import BiasReference, EstimatorKind
    from computronium.experiment.legality.dsl import Expr

from computronium.experiment.schema.registry import Registry


class StructuralAxis(StrEnum):
    """The six structural axes of the experiment ontology (formerly AxisKind)."""

    SUBSTRATE = "substrate"
    GEOMETRY = "geometry"
    DYNAMICS = "dynamics"
    PLASTICITY = "plasticity"
    CREDIT = "credit"
    UPDATE = "update"


#: What a law on an axis transforms (TODO98 §3, measured 2026-11-21). A
#: carrier law transforms a value that flows through the cell, so its removal
#: is the axis's declared neutral companion; a signal law transforms the
#: learning channel, so its removal is the channel zeroed. The split is a
#: property of the axis, so it lives with the axes: one table, no per-law list.
type LawKind = Literal["carrier", "signal"]

AXIS_KIND: Final[Mapping[StructuralAxis, LawKind]] = MappingProxyType({
    StructuralAxis.SUBSTRATE: "carrier",
    StructuralAxis.GEOMETRY: "carrier",
    StructuralAxis.DYNAMICS: "carrier",
    StructuralAxis.PLASTICITY: "carrier",
    StructuralAxis.CREDIT: "signal",
    StructuralAxis.UPDATE: "signal",
})


def axis_kind(axis: str) -> LawKind:
    """The kind of a law on ``axis``, read from the one declaration."""
    return AXIS_KIND[StructuralAxis(axis)]


class AxisKind(StrEnum):
    """Axis kind for hyperparameter parameters (four-kind type system)."""

    STRUCTURAL = (
        "structural"  # Fixed by primitive choice (e.g., input_dim, neurons_per_tile)
    )
    CONTINUOUS = "continuous"  # Continuous range (e.g., learning_rate, step_size)
    INTEGER = "integer"  # Integer range (e.g., num_layers, max_steps)
    CATEGORICAL = "categorical"  # Discrete choices (e.g., optimizer, init_scheme)


class Scale(StrEnum):
    """Scale for continuous/integer ranges."""

    LINEAR = "linear"
    LOG = "log"


@dataclass(frozen=True, slots=True)
class Domain:
    """Domain specification for a hyperparameter parameter."""

    members: tuple[Any, ...] | None = None  # For Enumerated/CATEGORICAL
    lo: float | None = None  # For Range/CONTINUOUS/INTEGER
    hi: float | None = None  # For Range/CONTINUOUS/INTEGER
    scale: Scale = Scale.LINEAR  # For Range/CONTINUOUS/INTEGER

    def __post_init__(self) -> None:
        if self.members is not None:
            if not self.members:
                raise ValueError("Enumerated domain must have non-empty members")
            if self.lo is not None or self.hi is not None:
                raise ValueError("Enumerated domain cannot have lo/hi")
        else:
            if self.lo is None or self.hi is None:
                raise ValueError("Range domain must have lo and hi")
            if self.lo >= self.hi:
                raise ValueError(f"Domain lo ({self.lo}) must be < hi ({self.hi})")


# Sentinel: the spec declares no config default of its own. A distinct object
# (not dataclasses.MISSING, which dataclasses read as "no default").
NO_DEFAULT = object()


@dataclass(frozen=True, slots=True)
class HyperparameterSpec:
    """Specification for a hyperparameter (hyperparameter)."""

    name: str
    domain: Domain
    axis_kind: AxisKind
    axis_name: str  # Which structural axis this belongs to
    availability: Expr | None = None  # Conditional availability predicate
    prior: str | None = None  # PriorSpec name
    override_scope: str = "coordinate"  # "coordinate" | "run" | "global"
    # The declared config default for an unswept, unprior'd value. NO_DEFAULT
    # means "no source" — the harvest audit rejects the row (TODO48 Q4: the
    # Domain.lo fallback is deleted).
    default: Any = NO_DEFAULT
    # Whether this is the knob its axis ladders. An axis declares at most one
    # and may declare none: the knob is a choice, not the first float a factory
    # happens to take (TODO126 D18: that float was inactive for six credit
    # primitives and absent for ``gamma``, so 40 cells measured their start).
    primary: bool = False


@dataclass(frozen=True, slots=True)
class AxisSpec:
    """Specification for an axis primitive."""

    name: str
    axis_kind: StructuralAxis
    description: str = ""
    available: bool = True
    # Why a primitive is unavailable, when it is. A retired row needs a
    # recorded reason (R78), not a silent omission.
    unavailable_reason: str | None = None
    availability_predicate: Expr | None = (
        None  # Conditional availability for the whole primitive
    )
    prior: str | None = None  # PriorSpec for this primitive
    override_scope: str = "coordinate"  # "coordinate" | "run" | "global"
    accepted_params: frozenset[str] = frozenset()  # Harvested from the factory once
    # The task target this primitive can read. "any" accepts class indices and
    # continuous values; "class_index" is a class readout by construction (a
    # one-hot channel, a centred one-hot residual, an argmax agreement rule),
    # so the declared space refuses it on a continuous-target task instead of
    # letting the composed cell raise. One declaration, on the row.
    target_kind: Literal["any", "class_index"] = "any"
    # Whether a geometry consumes token ids and folds the sequence into its
    # readout. A task that declares ``token_lane`` (token ids in, one label
    # per token) matches only a row that declares this; the declared space
    # refuses the other direction by name. Vision patch mode is a rank >= 3
    # task, not a token lane, so the flag states the token contract only.
    reads_tokens: bool = False
    # Whether the primitive's kernel consumes a token-lane task's integer ids.
    # A row that cannot is refused on such a task by name, so the space never
    # proposes a cell whose kernel casts the ids at its first float-only op
    # (TODO119 T1: seven primitives measured on tiny_shakespeare).
    token_capable: bool = True
    # Where a credit rule sits in the gradient-estimator taxonomy (TODO93 §2),
    # and what its bias is measured against. Declared on the primitive's
    # identity card and stamped here by the registry; every other axis carries
    # ``unspecified`` because the taxonomy is a property of credit rules.
    estimator_kind: EstimatorKind = "unspecified"
    bias_reference: BiasReference = "unspecified"
    topology_params: tuple[
        HyperparameterSpec, ...
    ] = ()  # Structural params (not searched)

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("AxisSpec.name must be non-empty")
        if not isinstance(self.axis_kind, StructuralAxis):
            raise TypeError(
                f"axis_kind must be StructuralAxis, got {type(self.axis_kind)}"
            )


@runtime_checkable
class AxisPrimitive(Protocol):
    """Protocol for axis primitives that can be auto-registered."""

    name: str
    axis_kind: StructuralAxis

    def __init_subclass__(cls, **kwargs: object) -> None:
        """Auto-register subclasses with the appropriate axis registry."""
        super().__init_subclass__(**kwargs)
        if hasattr(cls, "axis_kind") and hasattr(cls, "name"):
            registry = AXES_REGISTRIES.get(cls.axis_kind)
            if registry is not None:
                registry.register(cls)  # type: ignore[arg-type]


class _LazyRegistryDict(dict[str, Registry[AxisSpec]]):
    """Lazy dict that seeds registries on first access."""

    _seeded = False
    _seeding = False

    def _ensure_seeded(self) -> None:
        if not self._seeded and not self._seeding:
            self._seeding = True
            try:
                from computronium.experiment.schema.seed_registries import (
                    seed_all_registries,
                )

                seed_all_registries()
                self._seeded = True
            finally:
                self._seeding = False

    def __getitem__(self, key: str) -> Registry[AxisSpec]:
        self._ensure_seeded()
        return super().__getitem__(key)

    def __contains__(self, key: str) -> bool:
        self._ensure_seeded()
        return super().__contains__(key)

    def get(
        self, key: str, default: Registry[AxisSpec] | None = None
    ) -> Registry[AxisSpec] | None:
        self._ensure_seeded()
        return super().get(key, default)

    def keys(self):
        self._ensure_seeded()
        return super().keys()

    def values(self):
        self._ensure_seeded()
        return super().values()

    def items(self):
        self._ensure_seeded()
        return super().items()

    def __iter__(self):
        self._ensure_seeded()
        return super().__iter__()

    def __len__(self) -> int:
        self._ensure_seeded()
        return super().__len__()

    def __bool__(self) -> bool:
        self._ensure_seeded()
        return bool(self)


# Global axis registries - one per structural axis (lazy seeding)
_axes_registries = _LazyRegistryDict({
    StructuralAxis.SUBSTRATE: Registry[AxisSpec](),
    StructuralAxis.GEOMETRY: Registry[AxisSpec](),
    StructuralAxis.DYNAMICS: Registry[AxisSpec](),
    StructuralAxis.PLASTICITY: Registry[AxisSpec](),
    StructuralAxis.CREDIT: Registry[AxisSpec](),
    StructuralAxis.UPDATE: Registry[AxisSpec](),
})

AXES_REGISTRIES = _axes_registries


# Convenience access - lazy proxies to avoid triggering seeding at module level
class _LazyRegistryProxy:
    """Lazy proxy for a registry that resolves on first attribute access."""

    def __init__(self, axis: StructuralAxis):
        self._axis = axis
        self._registry: Registry[AxisSpec] | None = None

    def _resolve(self) -> Registry[AxisSpec]:
        if self._registry is None:
            self._registry = AXES_REGISTRIES[self._axis]
        return self._registry  # type: ignore[return-value]

    def __getattr__(self, name: str):
        return getattr(self._resolve(), name)

    def __call__(self):
        return self._resolve()

    def __contains__(self, key):
        return key in self._resolve()

    def __getitem__(self, key):
        return self._resolve()[key]

    def get(self, key: str) -> AxisSpec | None:
        return self._resolve().get(key)

    def keys(self):
        return self._resolve().keys()

    def values(self):
        return self._resolve().values()

    def items(self):
        return self._resolve().items()

    def __iter__(self):
        return iter(self._resolve())

    def __len__(self):
        return len(self._resolve())

    def __bool__(self):
        return bool(self._resolve())


SUBSTRATE_REGISTRY = _LazyRegistryProxy(StructuralAxis.SUBSTRATE)
GEOMETRY_REGISTRY = _LazyRegistryProxy(StructuralAxis.GEOMETRY)
DYNAMICS_REGISTRY = _LazyRegistryProxy(StructuralAxis.DYNAMICS)
PLASTICITY_REGISTRY = _LazyRegistryProxy(StructuralAxis.PLASTICITY)
CREDIT_REGISTRY = _LazyRegistryProxy(StructuralAxis.CREDIT)
UPDATE_REGISTRY = _LazyRegistryProxy(StructuralAxis.UPDATE)


def get_registry(kind: StructuralAxis) -> Registry[AxisSpec]:
    """Get the registry for a given structural axis."""
    return AXES_REGISTRIES[kind]


def register_axis_spec(spec: AxisSpec) -> None:
    """Register an axis specification in the appropriate registry."""
    registry = AXES_REGISTRIES[spec.axis_kind]
    registry.register(spec)


def get_axis_spec(kind: StructuralAxis, name: str) -> AxisSpec | None:
    """Get an axis specification by kind and name."""
    return AXES_REGISTRIES[kind].get(name)


def list_axis_specs(kind: StructuralAxis) -> tuple[AxisSpec, ...]:
    """List all axis specifications for a given kind."""
    return AXES_REGISTRIES[kind].values()


def is_available(kind: StructuralAxis, name: str) -> bool:
    """Check if an axis primitive is available."""
    spec = get_axis_spec(kind, name)
    return spec is not None and spec.available


__all__ = [
    "AXES_REGISTRIES",
    "CREDIT_REGISTRY",
    "DYNAMICS_REGISTRY",
    "GEOMETRY_REGISTRY",
    "PLASTICITY_REGISTRY",
    "SUBSTRATE_REGISTRY",
    "UPDATE_REGISTRY",
    "AxisKind",
    "AxisPrimitive",
    "AxisSpec",
    "Domain",
    "HyperparameterSpec",
    "Scale",
    "StructuralAxis",
    "get_axis_spec",
    "get_registry",
    "is_available",
    "list_axis_specs",
    "register_axis_spec",
]
