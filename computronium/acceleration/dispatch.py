"""Backend Dispatch Policy.

One dispatch answers "which rung for this spec", and it can name the rung's
technology (TODO36 §4.3). The ladder has two rungs — ``reference`` and
``kernel`` — and the kernel rung is implemented in one technology, so a request
may name either.

    select_backend(spec, "auto")       -> the highest promoted rung
    select_backend(spec, "reference")  -> "reference"
    select_backend(spec, "kernel")     -> "kernel"
    select_backend(spec, "triton")     -> "kernel", or ValueError naming what exists

:func:`resolve_rung` is the same decision with the rest of the answer attached;
:func:`select_backend` is its ``rung`` field, so there is one implementation of
the policy rather than two that can disagree.

Both answer what the *spec* has. :func:`resolve_available_rung` answers what
this machine can run — the triton rung compiles per coordinate, so the same
request is satisfiable for one coordinate and not the next, which no field on the
spec can express. It returns the fallback alongside the rung rather than
performing it quietly, because a fallback nobody sees trains at a different speed
and reports the same number.

:func:`finish_with_backend` is the decision *acted on*: every public factory ends
there, so the ``backend`` argument a caller passes reaches the system instead of
being computed and dropped.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from computronium.acceleration.registry import get
from computronium.core.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable

    from computronium.acceleration.spec import (
        Backend,
        ImplementationSpec,
        KernelTechnology,
    )


class _DispatchableSystem(Protocol):
    """Common interface for 5-D System and 6-D JointSystem."""

    def train_step(self, x: Any, y: Any) -> dict[str, float]: ...
    def forward(self, x: Any) -> Any: ...
    def __call__(self, x: Any) -> Any: ...
    @property
    def device(self) -> Any: ...
    def to(self, device: Any) -> Any: ...
    def attach_kernel_backend(self, backend: Any) -> None: ...
    @property
    def geometry(self) -> Any: ...
    @property
    def dynamics(self) -> Any: ...
    @property
    def credit(self) -> Any: ...
    @property
    def update(self) -> Any: ...


logger = get_logger()

__all__ = [
    "PROMOTED_STATUSES",
    "RungResolution",
    "SelectedRung",
    "finish_with_backend",
    "make_factory",
    "resolve_available_rung",
    "resolve_rung",
    "select_backend",
]

#: Statuses at which a spec's kernel rung may be selected by ``"auto"``.
PROMOTED_STATUSES = frozenset({"kernel_verified", "microbenched", "campaign_ready"})

_TECHNOLOGIES: frozenset[str] = frozenset({
    "triton",
    "cuda",
    "torch_compile",
    "cupy",
    "numpy",
})


@dataclass(frozen=True, slots=True)
class SelectedRung:
    """A rung and everything the dispatch decided about it.

    Attributes:
        rung: which rung was selected.
        technology: what that rung is implemented in.
        entrypoint: the callable's dotted path, or ``None`` for the reference rung
            when the spec declares none.
        status: the spec's promotion status.
        promoted: whether ``"auto"`` would select this rung.
    """

    rung: Backend
    technology: KernelTechnology | None
    entrypoint: str | None
    status: str
    promoted: bool


def _reference(spec: ImplementationSpec) -> SelectedRung:
    return SelectedRung(
        rung="reference",
        technology="torch",
        entrypoint=spec.reference_entrypoint,
        status=spec.status,
        promoted=True,
    )


def _kernel(spec: ImplementationSpec) -> SelectedRung:
    return SelectedRung(
        rung="kernel",
        technology=spec.kernel_technology,
        entrypoint=spec.kernel_entrypoint,
        status=spec.status,
        promoted=spec.status in PROMOTED_STATUSES,
    )


def resolve_rung(spec: ImplementationSpec, requested: str = "auto") -> SelectedRung:
    """Resolve which rung of ``spec`` to run.

    Args:
        spec: the implementation to dispatch.
        requested: ``"auto"``, a rung name (``"reference"``, ``"kernel"``), or a
            technology (``"triton"``, ``"torch_compile"``, …). A technology
            request resolves to the kernel rung only when the spec's kernel rung
            is implemented in that technology.

    Returns:
        The selected rung, with its technology and entrypoint.

    Raises:
        ValueError: if the request names a rung the spec does not have, or a
            technology its kernel rung does not use. The message names what the
            spec does have, because "unavailable" without that is the defect
            TODO36 §4.2 removed.
    """
    if requested == "auto":
        if "kernel" in spec.supported_backends and spec.status in PROMOTED_STATUSES:
            return _kernel(spec)
        return _reference(spec)

    if requested == "reference":
        return _reference(spec)

    if requested == "kernel":
        if "kernel" not in spec.supported_backends:
            raise ValueError(_unavailable(spec, "kernel rung"))
        return _kernel(spec)

    if requested in _TECHNOLOGIES:
        if "kernel" not in spec.supported_backends:
            raise ValueError(_unavailable(spec, f"{requested} rung"))
        if spec.kernel_technology != requested:
            raise ValueError(_unavailable(spec, f"{requested} rung"))
        return _kernel(spec)

    raise ValueError(f"unknown backend request: {requested}")


def _unavailable(spec: ImplementationSpec, wanted: str) -> str:
    have = ", ".join(spec.supported_backends) or "nothing"
    technology = spec.kernel_technology or "unspecified"
    return (
        f"{spec.id} has no {wanted}: supported backends are {have}, "
        f"kernel technology is {technology}, status is {spec.status}"
    )


def select_backend(spec: ImplementationSpec, requested: str = "auto") -> str:
    """Select the rung name for an implementation.

    Args:
        spec: the implementation to dispatch.
        requested: ``"auto"``, ``"reference"``, ``"kernel"``, or a technology
            such as ``"triton"``.

    Returns:
        The selected rung: ``"reference"`` or ``"kernel"``.

    Raises:
        ValueError: if the request cannot be satisfied; see :func:`resolve_rung`.
    """
    return resolve_rung(spec, requested).rung


@dataclass(frozen=True, slots=True)
class RungResolution:
    """A rung decision together with whether the request was honoured.

    The fallback is a field rather than a branch at the call site because a
    silent fallback is the defect this tree keeps finding: a spec whose triton
    rung does not compile on this box dispatches to the reference rung, trains
    at a different speed, and reports the same number. Carrying the reason
    means the caller can log it, the status CLI can print it, and a test can
    assert on it — none of which a bare ``SelectedRung`` allows.

    Attributes:
        selected: the rung that will run.
        requested: what the caller asked for, verbatim.
        fell_back: whether ``selected`` is a lower rung than ``requested``.
        reason: why the fallback happened, or ``None`` when it did not.
    """

    selected: SelectedRung
    requested: str
    fell_back: bool = False
    reason: str | None = None


def _availability_family_from_spec(spec: ImplementationSpec) -> str | None:
    """Derive the availability family from the spec's kernel entrypoint module.

    The availability fixtures are keyed by family names like "fa", "pc", "snn",
    "ff", "pepita", "hebbian", "pcalm", "complex_substrate". These correspond
    to the kernel module names.
    """
    if spec.kernel_entrypoint is None:
        return None
    module = spec.kernel_entrypoint.rsplit(".", 1)[0]
    # The module is like "computronium.algorithms.fa.kernel" or "computronium.primitives.credit_assignment.random_projections.kernel"
    # We need the algorithm/primitive name (the parent of "kernel")
    parts = module.split(".")
    if "algorithms" in parts:
        # Algorithm spec: ...algorithms.<name>.kernel
        idx = parts.index("algorithms")
        if idx + 1 < len(parts):
            algo_name = parts[idx + 1]
    elif "primitives" in parts:
        # Primitive spec: ...primitives.<axis>.<name>.kernel
        idx = parts.index("primitives")
        if idx + 2 < len(parts):
            algo_name = parts[idx + 2]
        else:
            algo_name = parts[idx + 1] if idx + 1 < len(parts) else None
    else:
        algo_name = parts[-2] if len(parts) >= 2 else None

    # Map algorithm/primitive names to availability family keys
    name_to_family = {
        "fa": "fa",
        "dfa": "fa",
        "eqprop": "pc",  # EqProp shares pc fixtures
        "pcalm": "pcalm",
        "pc": "pc",
        "tile": "tile",
        "hebbian": "hebbian",
        "fast_weight": "hebbian",
        "fast_weights": "hebbian",  # fast_weights uses hebbian kernels
        "routing": "hebbian",  # routing uses hebbian kernels
        "ff": "ff",
        "pepita": "ff",  # pepita uses ff kernels
        "tp": "tp",
        "spiking_snn": "snn",
        "local_goodness": "ff",
        "pc_alm": "pc",
        "random_projections": "fa",
        "temporal_trace": "hebbian",
        "target_inversion": "tp",
        "thermodynamic_contrast": "pc",
        "gradient": "fa",  # backprop uses gradient (reverse-mode) kernels
        "complex": "complex_substrate",
    }
    return name_to_family.get(algo_name or "")


def resolve_available_rung(
    spec: ImplementationSpec, requested: str = "auto"
) -> RungResolution:
    """Resolve which rung will actually run here, falling back when it cannot.

    :func:`resolve_rung` answers what the spec *has*; this answers what this
    machine can *run*, which is a different question and was a second call at
    every dispatch site. The triton rung is the case that matters: it compiles
    per-coordinate (TODO36 §4.2), so ``"triton"`` is satisfiable for one
    coordinate on a box and unsatisfiable for the next, and the spec cannot say
    which.

    A request for a rung the spec does not have still raises — that is a
    programming error, not a property of the machine. Only the *runtime*
    availability of an existing rung falls back, and always says so.

    Args:
        spec: the implementation to dispatch.
        requested: as :func:`resolve_rung`.

    Returns:
        The rung that will run, and whether the request was honoured.

    Raises:
        ValueError: if ``spec`` has no such rung; see :func:`resolve_rung`.
    """
    selected = resolve_rung(spec, requested)
    if selected.technology != "triton" or selected.rung != "kernel":
        return RungResolution(selected=selected, requested=requested)

    family = _availability_family_from_spec(spec)
    if family is None:
        return RungResolution(
            selected=_reference(spec),
            requested=requested,
            fell_back=True,
            reason=(
                f"{spec.id} declares a triton rung with no availability family, "
                "so there is nothing to compile-test it against; ran the reference rung"
            ),
        )
    from computronium.acceleration.availability import triton_rung_available

    if triton_rung_available(family):
        return RungResolution(selected=selected, requested=requested)
    return RungResolution(
        selected=_reference(spec),
        requested=requested,
        fell_back=True,
        reason=(
            f"{spec.id}'s triton rung does not compile here for availability family "
            f"{family}; ran the reference rung"
        ),
    )


def _attachable(system: _DispatchableSystem, backend_cls: type) -> bool:
    """Whether ``backend_cls`` can serve ``system`` as a *training* run.

    Two independent requirements, and both are ordinary rather than exceptional.

    A backend must have a ``train_step``: the contrastive kernels are op-level
    and expose a fused update only, so they are reachable from a parity test via
    ``variant=`` and not from a factory.

    The system must be able to *take* a backend, i.e. its ``train_step`` must
    consult one. A preset that owns a private layer stack and copies the
    geometry's parameters once at construction cannot: a backend that updates
    the geometry would train weights the preset has stopped reading. The
    attachable surfaces are the composed systems, whose ``train_step`` delegates
    to the bound backend, and the joint wrapper, which does the same.
    """
    return (
        hasattr(backend_cls, "bind_system")
        and hasattr(backend_cls, "train_step")
        and callable(getattr(system, "attach_kernel_backend", None))
    )


def finish_with_backend(
    system: _DispatchableSystem,
    spec: ImplementationSpec,
    requested: str = "auto",
    *,
    variant: str | None = None,
) -> _DispatchableSystem:
    """Resolve the rung, attach the backend it names, and return ``system``.

    The one place a ``backend`` request becomes a running rung. Every public
    factory calls this and returns its result, because a factory that computes
    the selection and then returns the *unselected* system is a request honoured
    in name only — the defect that let the family vocabulary drift for weeks
    while nothing read it.

    ``"auto"`` is conservative twice over: the rung must be promoted
    (:data:`PROMOTED_STATUSES`) and the coordinate must have an arm. Either one
    failing is logged and the system trains its reference rung, which is slower
    and says so. An *explicit* request that cannot be honoured raises instead,
    naming the coordinate — the caller asked for a rung and did not get one.

    Args:
        system: the composed system to attach to.
        spec: the algorithm spec whose rung is being resolved.
        requested: ``"auto"``, ``"reference"``, ``"kernel"``, or a technology.
        variant: an orthogonal variant choice, e.g. ``"contrastive"``.

    Returns:
        ``system``, with the resolved backend attached when there is one.

    Raises:
        ValueError: if an explicit request names a rung the coordinate has no arm
            for. ``"auto"`` never raises for that.
    """
    from computronium.acceleration.coordinate import (
        DISPATCH_AXES,
        kernel_config_of,
        key_of,
        select_backend_class,
    )

    resolution = resolve_available_rung(spec, requested)
    coordinate = key_of(system)
    named = dict(zip(DISPATCH_AXES, coordinate, strict=True))
    context = {"spec": spec.id, "requested": requested, "coordinate": named}

    if resolution.fell_back:
        reason = resolution.reason
        logger.warning(t"{reason}", extra={"reason": reason, **context})

    backend_cls: type | None = None
    if resolution.selected.rung == "kernel":
        backend_cls = select_backend_class(coordinate, variant)
        if backend_cls is not None and not _attachable(system, backend_cls):
            kernel = backend_cls.__name__
            served = type(system).__name__
            logger.warning(
                t"{kernel} cannot serve {served}; the reference rung is kept",
                extra={"kernel": kernel, "system": served, **context},
            )
            backend_cls = None

    if backend_cls is None:
        if resolution.selected.rung == "kernel" and requested != "auto":
            raise ValueError(
                f"{spec.id} resolves to the kernel rung on request {requested!r} "
                f"but no arm of the dispatch names this coordinate: {named}"
            )
        return system

    attached = backend_cls()
    attached.initialize(kernel_config_of(system, backend_cls))
    system.attach_kernel_backend(attached)
    kernel = backend_cls.__name__
    logger.info(t"attached {kernel}", extra={"kernel": kernel, **context})
    return system


def make_factory(
    preset_builder: Callable[..., _DispatchableSystem],
    spec_id: str,
    *,
    extra_params: tuple[str, ...] = (),
) -> Callable[..., _DispatchableSystem]:
    """Create a public factory that wraps a preset builder with backend dispatch.

    Args:
        preset_builder: A function like `create_fa_mlp` that builds the base system.
        spec_id: The registry key for the algorithm's ImplementationSpec
            (e.g. "algorithm.fa").
        extra_params: Additional parameter names the preset builder accepts beyond
            the standard (input_dim, hidden_dims, output_dim, lr, device).
            The factory will accept these as keyword-only arguments and pass them
            through to the preset builder.

    Returns:
        A factory function with signature:
            (input_dim, hidden_dims, output_dim, *, lr, device, backend, **extra) -> System
    """

    def factory(
        input_dim: int,
        hidden_dims: tuple[int, ...],
        output_dim: int,
        *,
        lr: float = 1e-3,
        device: str = "cpu",
        backend: str = "auto",
        **extra: Any,
    ) -> _DispatchableSystem:
        system = preset_builder(
            input_dim=input_dim,
            hidden_dims=hidden_dims,
            output_dim=output_dim,
            lr=lr,
            device=device,
            **extra,
        )
        return finish_with_backend(system, get(spec_id), backend)

    # Copy only the docstring from the preset builder
    if preset_builder.__doc__:
        factory.__doc__ = preset_builder.__doc__
    return factory
