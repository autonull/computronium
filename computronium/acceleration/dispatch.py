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

Both answer what the *spec* has. Runtime availability is arbitrated
downstream, loudly: :func:`finish_with_backend` detaches a backend whose
bound mirror cannot serve the cell, and the experiment attach gate keeps
a rung only when its step reproduces the composed step. There is no
compile probe of standalone launchers at dispatch (TODO137 P11); the
availability module remains a measurement census for status reporting.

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
    def detach_kernel_backend(self) -> None: ...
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
    "SelectedRung",
    "finish_with_backend",
    "make_factory",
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


def _attachable(system: _DispatchableSystem, backend_cls: type) -> bool:
    """Whether ``backend_cls`` can serve ``system`` as a *training* run.

    Two independent requirements, and both are ordinary rather than exceptional.

    A backend must have a ``train_step`` and a ``bind_system``: op-level
    kernels expose a fused update only and cannot serve a composed system.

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

    # Spec-declared selection only: runtime availability is arbitrated
    # downstream, loudly — the alignment detach below and the attach
    # parity gate in the experiment path. There is no compile probe of
    # standalone launchers here (TODO137 P11).
    selected = resolve_rung(spec, requested)
    coordinate = key_of(system)
    named = dict(zip(DISPATCH_AXES, coordinate, strict=True))
    context = {"spec": spec.id, "requested": requested, "coordinate": named}

    backend_cls: type | None = None
    if selected.rung == "kernel":
        backend_cls = select_backend_class(coordinate)
        if backend_cls is not None and not _attachable(system, backend_cls):
            kernel = backend_cls.__name__
            served = type(system).__name__
            logger.warning(
                t"{kernel} cannot serve {served}; the reference rung is kept",
                extra={"kernel": kernel, "system": served, **context},
            )
            backend_cls = None

    if backend_cls is None:
        if selected.rung == "kernel" and requested != "auto":
            raise ValueError(
                f"{spec.id} resolves to the kernel rung on request {requested!r} "
                f"but no arm of the dispatch names this coordinate: {named}"
            )
        return system

    attached = backend_cls()
    attached.initialize(kernel_config_of(system, backend_cls))
    system.attach_kernel_backend(attached)
    if not _backend_aligned(attached):
        # The bound mirror refused this cell at bind (e.g. a recurrent
        # geometry its plain-stack settle cannot mirror): detach here so
        # the reference rung runs, instead of raising mid-training.
        system.detach_kernel_backend()
        kernel = backend_cls.__name__
        logger.warning(
            t"{kernel} cannot mirror this cell; the reference rung is kept",
            extra={"kernel": kernel, **context},
        )
        if requested != "auto":
            raise ValueError(
                f"{spec.id} resolves to the kernel rung on request {requested!r} "
                f"but {kernel} cannot mirror this cell: {named}"
            )
        return system
    kernel = backend_cls.__name__
    logger.info(t"attached {kernel}", extra={"kernel": kernel, **context})
    return system


def _backend_aligned(backend: object) -> bool:
    """Whether a freshly bound backend's mirror covers this cell.

    Dual-use backends declare per-cell alignment with the
    ``_reference_aligned`` flag, set only when ``_bind_reference``
    adopts the bound system's semantics. Bound-by-construction backends
    carry no flag and always align — their step is the composed step.
    """
    return bool(getattr(backend, "_reference_aligned", True))


def make_factory(
    preset_builder: Callable[..., Any],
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
