"""The binding layer: stateful rungs, bound to a family and a hardware target.

``KernelRegistry`` holds rungs that need state -- ``initialize``, ``bind_system``,
and the export path's need to serialise a *bound* backend. It is **not** the
training dispatch: every training run goes through
:func:`computronium.acceleration.dispatch.select_backend`, which is driven by
``ImplementationSpec`` and knows about technologies, promotion status and parity
tolerances. This module knows about classes and instances, and nothing else.

The standard bindings live in one explicit table in
``computronium.acceleration``'s ``_register_standard_kernels`` (the one
stated registration call site); this module only holds the registry.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, Protocol, runtime_checkable

import torch
from torch import Tensor

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from computronium.ontology import System


class AlgorithmFamily(StrEnum):
    """Supported bio-plausible algorithm families."""

    EQPROP = "eqprop"
    FA = "fa"
    HEBBIAN = "hebbian"
    FF = "ff"
    PEPITA = "pepita"
    TP = "tp"
    PC = "pc"
    SNN = "snn"
    TILE = "tile"
    MEP = "mep"
    PCALM = "pcalm"
    BACKPROP = "backprop"


class HardwareTarget(StrEnum):
    """Hardware targets a kernel config can actually select.

    Exactly the targets production constructs (`kernel_config_of`
    sets CUDA-or-CPU; backends probe ``{CUDA, TRITON}``). The former
    FPGA/NEUROMORPHIC/OPTICAL/CROSSBAR/QUANTUM members had no
    reference anywhere and were deleted in TODO137 P24.
    """

    CPU = "cpu"
    CUDA = "cuda"
    TRITON = "triton"


@dataclass(frozen=True, slots=True)
class KernelConfig:
    """Configuration for a kernel backend.

    Args:
        algorithm: Algorithm family this kernel implements.
        hardware: Target hardware backend.
        dtype: Computation dtype (default float32).
        settle_steps: Number of settling steps for algorithms with settling dynamics.
        **kwargs: Algorithm-specific extra parameters.
    """

    algorithm: AlgorithmFamily
    hardware: HardwareTarget
    dtype: torch.dtype = torch.float32
    settle_steps: int = 0
    # Algorithm-specific extras (validated at backend construction)
    # FA: dropout_prob, feedback_mode
    # Hebbian: use_oja, learning_rate
    # FF: threshold, num_layers
    # PEPITA: feedback_matrix_scale  # ruff: ignore[commented-out-code]
    # TP: target_lr, inverse_net_lr
    # PC: infer_steps, eta_infer
    # SNN: num_steps, spike_grad, tau_mem, tau_syn
    # Tile: neurons_per_tile, tiles_per_layer, num_hidden_layers
    # MEP: ns_steps, rank_frac, fisher_damping, loss_type
    # Backprop: grad_clip, accumulation_steps
    extra: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.algorithm == AlgorithmFamily.EQPROP and self.settle_steps == 0:
            object.__setattr__(self, "settle_steps", 30)
        if self.algorithm == AlgorithmFamily.MEP and self.settle_steps == 0:
            object.__setattr__(self, "settle_steps", 30)


@runtime_checkable
class KernelBackend(Protocol):
    """Hardware-agnostic kernel backend for a bio-plausible algorithm family.

    Implementations must be stateless or reset between training steps.
    All tensor operations should respect the configured dtype and device.
    """

    name: AlgorithmFamily
    # Declared euclidean heavy-ball support: the attach gate refuses a
    # momentum update unless the backend declares it carries the buffer
    # (TODO137). Declared, never inferred from the class shape.
    supports_momentum: bool = False

    def initialize(self, config: KernelConfig) -> None: ...
    def bind_system(self, system: System) -> None: ...
    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]: ...
    def forward(self, *args: object, **kwargs: object) -> object: ...


# Registry
class KernelRegistry:
    """Global registry for kernel backends: a registration table.

    Registration is explicit (`acceleration/__init__` binds the ten
    standard families at import); selection at runtime is spec-declared
    via `acceleration/dispatch.py`, never probed here. The former
    auto-tune/benchmark selection machinery had no production caller
    and was deleted in TODO137 P18; the reader helpers kept then
    (`has`/`list_for`/`list_all`) had no production caller either and
    were deleted in TODO137 P22 — readers enumerate `_backends`
    directly.
    """

    _backends: ClassVar[dict[AlgorithmFamily, dict[HardwareTarget, type]]] = {}

    @classmethod
    def register(
        cls,
        algorithm: AlgorithmFamily,
        hardware: HardwareTarget,
        backend_cls: type,
    ) -> None:
        """Register a kernel backend class."""
        if algorithm not in cls._backends:
            cls._backends[algorithm] = {}
        cls._backends[algorithm][hardware] = backend_cls


class LinearView:
    """One dense layer of a geometry, presented the way a kernel backend reads it.

    A backend wants a callable layer plus writable ``weight``/``bias``.
    The ontology's geometries keep those tensors in
    ``geometry.params`` under layer-indexed keys (``0.weight``, ``0.bias``,
    ``2.weight``, …) and expose no submodules, so nine backends each looked for
    a module the geometry does not have, found nothing, and went on to train a
    *private* copy of the network — a rung that reported plausible metrics for
    weights the system never read.

    A view is not a copy. It is built around the geometry's own tensor, so an
    in-place update on either side is visible to the other and
    ``system.forward()`` reflects what the kernel learned. ``requires_grad`` is
    inherited from that tensor, never cleared: the view shares the parameter's
    storage, so clearing the flag here would also freeze the reference rung.

    Attributes:
        weight: the geometry's weight tensor, shared.
        bias: the geometry's bias tensor, shared; ``None`` for a bias-free layer.
        source: the geometry parameter keys this view stands for (FA's
            bind looks its feedback tensors up by ``source[0]``).
    """

    __slots__ = ("bias", "source", "weight")

    def __init__(
        self, weight: Tensor, bias: Tensor | None, source: tuple[str, str]
    ) -> None:
        self.weight = weight
        self.bias = bias
        self.source = source

    def __call__(self, x: Tensor) -> Tensor:
        return torch.nn.functional.linear(x, self.weight, self.bias)

    def parameters(self) -> Iterator[Tensor]:
        """Learnable tensors of this view (nn.Module compat)."""
        return iter([p for p in (self.weight, self.bias) if p is not None])


def heavy_ball(
    buffers: dict[str, Tensor],
    name: str,
    param: Tensor,
    grad: Tensor,
    momentum: float,
) -> Tensor:
    """The buffered gradient for one parameter under euclidean heavy ball.

    Mirrors ``EuclideanUpdate``: ``buf ← μ·buf + g`` in a per-name buffer,
    re-initialised zero on shape/device divergence (lossless: momentum
    state is zero-warm-started). At ``momentum <= 0`` the raw gradient is
    returned and no buffer is touched, so plain-SGD backends keep their
    exact momentum=0 step.
    """
    if momentum <= 0.0:
        return grad
    buf = buffers.get(name)
    if buf is None or buf.shape != param.shape or buf.device != param.device:
        buf = torch.zeros_like(param)
        buffers[name] = buf
    buf.mul_(momentum).add_(grad)
    return buf


def cfg_int(config: KernelConfig, key: str, default: int) -> int:
    """Extract an int from ``config.extra`` with a default (coercive)."""
    return int(config.extra.get(key, default))  # type: ignore[arg-type]


def cfg_float(config: KernelConfig, key: str, default: float) -> float:
    """Extract a float from ``config.extra`` with a default (coercive)."""
    return float(config.extra.get(key, default))  # type: ignore[arg-type]


def cfg_str(config: KernelConfig, key: str, default: str) -> str:
    """Extract a str from ``config.extra`` with a default (coercive)."""
    return str(config.extra.get(key, default))  # type: ignore[arg-type]


def extra_float(extra: dict[str, object], key: str, default: float) -> float:
    """``extra[key]`` if it is a real number, else ``default`` (filtered)."""
    value = extra.get(key, default)
    return value if isinstance(value, (int, float)) else default


def extra_bool(extra: dict[str, object], key: str, default: bool) -> bool:
    """``extra[key]`` if it is a bool, else ``default`` (filtered)."""
    value = extra.get(key, default)
    return value if isinstance(value, bool) else default


def extra_str(extra: dict[str, object], key: str, default: str) -> str:
    """``extra[key]`` if it is a str, else ``default`` (filtered)."""
    value = extra.get(key, default)
    return value if isinstance(value, str) else default


def clip_global_norm(gradients: dict[str, Tensor], clip: float) -> dict[str, Tensor]:
    """Global-norm clip over a grad dict (``ClippingMixin`` semantics).

    Scales every gradient by ``clip / (total_norm + 1e-8)`` when the joint
    norm exceeds ``clip``; at ``clip <= 0`` the dict passes through.
    """
    if clip <= 0 or not gradients:
        return gradients
    total = torch.linalg.vector_norm(
        torch.stack([g.norm() for g in gradients.values()])
    )
    if total > clip:
        scale = clip / (total + 1e-8)
        return {name: grad * scale for name, grad in gradients.items()}
    return gradients


def _param_order(prefix: str) -> tuple[int, float | str]:
    """Sort layer keys by their index when they have one, lexically otherwise."""
    return (0, float(prefix)) if prefix.isdigit() else (1, prefix)


def linear_views(geometry: object) -> list[LinearView]:
    """A geometry's dense layers, as modules that *share its storage*.

    Every kernel backend wants the same two things from a geometry: a callable
    layer stack and writable weight and bias tensors. The ontology's geometries
    provide the tensors — in ``geometry.params``, keyed by layer index as
    ``0.weight``/``0.bias``/``2.weight``/… — and provide no submodules. Nine
    backends each looked for a submodule the geometry does not have, found
    nothing, and went on to train a *private* copy of the network: a rung that
    reported plausible metrics for weights the system never read.

    These are views, not copies. Each ``nn.Linear`` is constructed around the
    geometry's own tensor, so an in-place update on either side is visible to the
    other and ``system.forward()`` reflects what the kernel learned. The views
    leave ``requires_grad`` untouched: they share storage with the geometry's
    parameters, so clearing it here would freeze the reference rung too — a rung
    that does backprop and must stay differentiable.

    Args:
        geometry: an axis geometry, or anything else exposing ``params``.

    Returns:
        The dense layers in index order; empty when the geometry has none.
    """
    params = getattr(geometry, "params", None)
    if params is None:
        return list(getattr(geometry, "layers", []) or [])

    grouped: dict[str, dict[str, Tensor]] = {}
    for name, tensor in params.items():
        prefix, _, role = name.rpartition(".")
        if role in {"weight", "bias"}:
            grouped.setdefault(prefix, {})[role] = tensor

    views: list[LinearView] = []
    for prefix in sorted(grouped, key=_param_order):
        roles = grouped[prefix]
        weight = roles.get("weight")
        if weight is None or weight.dim() != 2:
            continue
        bias = roles.get("bias")
        views.append(
            LinearView(
                weight=weight,
                bias=bias,
                source=(f"{prefix}.weight", f"{prefix}.bias"),
            )
        )
    return views


def plain_stack_ok(system: System, num_layers: int) -> bool:
    """Whether the bound geometry is a plain feedforward digital stack."""
    topology = str(
        getattr(getattr(system.geometry, "config", None), "topology_type", "") or ""
    )
    if topology not in {"feedforward", ""}:
        return False
    if getattr(getattr(system.geometry, "config", None), "recurrent_weight", None):
        return False
    substrate = getattr(system, "substrate", None)
    if substrate is not None and type(substrate).__name__ != "DigitalSubstrate":
        return False
    params = getattr(system.geometry, "params", None)
    return params is not None and len(params) == 2 * num_layers


def credit_config(system: System) -> object | None:
    """The bound credit's config (``system.credit.config``), or None."""
    return getattr(getattr(system, "credit", None), "config", None)


def dynamics_config(system: System) -> object | None:
    """The bound dynamics' config (``system.dynamics.config``), or None."""
    return getattr(getattr(system, "dynamics", None), "config", None)


def device_dtype_of(config: KernelConfig) -> tuple[torch.device, torch.dtype]:
    """The compute device/dtype a kernel config selects (CUDA-or-TRITON → cuda)."""
    is_cuda = config.hardware in {HardwareTarget.CUDA, HardwareTarget.TRITON}
    return torch.device("cuda" if is_cuda else "cpu"), config.dtype


def flatten_batch(x: Tensor) -> Tensor:
    """Flatten all but the batch axis (kernel inputs are per-sample rows)."""
    return x.view(x.size(0), -1) if x.dim() > 2 else x


def credit_type_is(credit_cfg: object | None, expected: str) -> bool:
    """Whether the bound credit config declares ``expected`` as its type."""
    return str(getattr(credit_cfg, "credit_type", "")) == expected


def geometry_activation_name(system: System) -> str | None:
    """Class name of the geometry's own activation layer, if it has one.

    The first relu/tanh/silu/gelu entry in ``geometry._layers``; ``None``
    when the geometry exposes no named activation module.
    """
    for module in getattr(system.geometry, "_layers", []) or []:
        name = type(module).__name__.lower()
        if name in {"relu", "tanh", "silu", "gelu"}:
            return name
    return None


def class_target(y: Tensor) -> Tensor:
    """Class indices for a target batch: argmax of one-hot rows, else as-is."""
    return y.argmax(-1) if y.dim() > 1 else y


def accuracy_of(logits: Tensor, target: Tensor) -> float:
    """Fraction of samples whose argmax class equals ``target``."""
    return (logits.argmax(-1) == target).float().mean().item()


def forward_acts(
    x: Tensor,
    layers: Sequence[LinearView],
    activation: Callable[[Tensor], Tensor] | None,
) -> list[Tensor]:
    """Feedforward activations over ``layers``, activation between layers.

    Returns ``[x, h1, ..., output]``; ``activation=None`` runs the bare
    chain (the last layer never activates, matching every bound stack).
    """
    acts: list[Tensor] = [x]
    h = x
    for i, layer in enumerate(layers):
        h = layer(h)
        if activation is not None and i < len(layers) - 1:
            h = activation(h)
        acts.append(h)
    return acts


class _LinearBoundBackend:
    """Shared ``bind_system`` for backends over a bound dense stack.

    The geometry's parameters are the layer stack: ``linear_views`` builds
    views over ``geometry.params``. ``geometry.transition_modules`` exists
    but is a *method*, and a ``hasattr`` check cannot tell a method from a
    value — the rung used to store the bound method and fail on the first
    ``for module in ...``. The views are the answer.

    On a non-empty stack the views land in ``_layers_attr`` (backends name
    the attribute after their own vocabulary), ``_on_bind`` runs, then
    ``_bind_reference`` adopts — or refuses — the bound semantics.
    """

    _layers: list[LinearView]
    _reference_aligned: bool
    _layers_attr: ClassVar[str] = "_layers"

    def bind_system(self, system: System) -> None:
        """Bind the kernel to a System's geometry (its only layer source)."""
        layers = linear_views(system.geometry)
        if layers:
            setattr(self, self._layers_attr, layers)
            self._on_bind(layers)
            self._bind_reference(system)

    def _require_bound(self) -> None:
        """Refuse to run unbound: layers land only via ``bind_system``."""
        if not self._layers:
            raise RuntimeError(
                f"{type(self).__name__} is not bound to a system; "
                "call bind_system(system) first"
            )

    def _require_aligned(self) -> None:
        """Refuse to run unaligned: ``_bind_reference`` must have adopted."""
        if not self._reference_aligned:
            raise RuntimeError(
                f"{type(self).__name__} is not bound to an aligned system; "
                "call bind_system(system) first"
            )

    def _on_bind(self, layers: list[LinearView]) -> None:
        """After the layers land, before reference adoption."""

    def _bind_reference(self, system: System) -> None:
        raise NotImplementedError


__all__ = [
    "AlgorithmFamily",
    "HardwareTarget",
    "KernelBackend",
    "KernelConfig",
    "KernelRegistry",
    "LinearView",
    "accuracy_of",
    "cfg_float",
    "cfg_int",
    "cfg_str",
    "class_target",
    "clip_global_norm",
    "credit_config",
    "credit_type_is",
    "device_dtype_of",
    "dynamics_config",
    "extra_bool",
    "extra_float",
    "extra_str",
    "flatten_batch",
    "forward_acts",
    "geometry_activation_name",
    "heavy_ball",
    "linear_views",
    "plain_stack_ok",
]
