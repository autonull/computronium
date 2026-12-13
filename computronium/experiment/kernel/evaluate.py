"""Real cell evaluation: coordinate + schedule + task → trained system metrics.

The kernel's only evaluator. ``LocalBackend`` and ``MultiprocessBackend`` both
delegate here, because two implementations of "evaluate" is how the placeholder
evaluator came to exist (TODO46 §D1).

Shape comes from the task, never from a default: ``resolve_task`` builds the
concrete ``DomainTask`` and reads its own ``input_dim``/``output_dim``.
"""

from __future__ import annotations

import hashlib
import math
import threading
import time
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, Literal, cast

import torch

from computronium.core.label_channel import probe_input
from computronium.core.logging import get_logger
from computronium.core.losses import LOSS_INVENTORY
from computronium.core.system_trainer import (
    DistributedSystemTrainer,
    SystemTrainer,
)
from computronium.domains.base import BatchLayout, TaskSplit
from computronium.experiment.kernel._metrics import (
    compute_energy_metrics,
    compute_plasticity_metrics,
    compute_stability_metrics,
    derived_metrics,
    history_metrics,
)
from computronium.experiment.kernel._task_scheduler import TaskScheduler
from computronium.experiment.kernel._trainer_utils import (
    _collect_trainer_metrics,
    _create_trainer_config,
    _resolve_device,
    _run_continual_training,
    _run_training,
    _sample_inputs,
    _setup_checkpointing,
)
from computronium.experiment.kernel.compose import (
    ComposedCell,
    compose_cell_system,
)
from computronium.experiment.registry.task_registry import get_task_registry
from computronium.experiment.schema.metrics import (
    MEASURED_OBJECTIVES,
    STABILITY_METRICS,
)
from computronium.experiment.schema.registries import (
    ASSESSMENT_PROCEDURE_VERSION,
    PARAM_BUDGET_TOLERANCE,
)
from computronium.ontology.substrate._substrate import SubstrateConfig
from computronium.ontology.substrate.spec import (
    SubstrateSpec,
    compute_substrate_objectives,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from computronium.experiment.registry.task_registry import PassBar
    from computronium.experiment.schema.coordinate import (
        Coordinate,
        Provenance,
        Schedule,
    )
    from computronium.experiment.schema.record import Record, Status


def _update_momentum_gate(system: Any) -> tuple[float, bool]:
    """(declared momentum, refuse-before-dispatch) read from the update rule.

    The kernel rung is plain SGD at the system's ``step_size``: only the
    euclidean rule (gradient-relative, optional heavy ball) matches those
    semantics, so any other declared rule refuses outright, and momentum
    on an undeclared rule refuses too (TODO137).
    """
    config = getattr(getattr(system, "update", None), "config", None)
    momentum = float(getattr(config, "momentum", 0.0) or 0.0)
    update_type = str(getattr(config, "update_type", "") or "")
    refused = update_type not in {"euclidean", ""} or (
        momentum != 0.0 and not update_type
    )
    return momentum, refused


def _backend_gate(backend: Any, momentum: float) -> tuple[bool, bool]:
    """(keep, detach) for an attached backend under the momentum declaration."""
    if backend is None:
        return False, False
    if momentum != 0.0 and not getattr(backend, "supports_momentum", False):
        return False, True
    return True, False


def _parity_keeps(
    system: Any,
    coordinate: Any,
    geometry: Mapping[str, Any] | None,
    task: Any,
    device: str,
    backend: Any,
    alg_spec: Any,
) -> bool:
    """Parity tail: keep the rung only when the probe reproduces the cell."""
    if task is None:
        return True
    probe_input = _parity_probe(system, task, device)
    if probe_input is None:
        return True
    if _kernel_matches_cell(
        coordinate, geometry, task, system, backend, alg_spec, probe_input
    ):
        return True
    system.detach_kernel_backend()
    return False


def _attach_algorithm_kernel_backend(
    system: Any,
    coordinate: Any,
    task: Any = None,
    device: str = "cuda",
    geometry: Mapping[str, Any] | None = None,
    requested: str = "auto",
) -> str:
    """Attach an algorithm kernel backend to the system if a match exists.

    This enables GPU acceleration for SEC evaluations by using the algorithm-level
    Triton/CUDA kernels when the coordinate's primitive combination matches a
    known algorithm implementation with a kernel.

    The rung is kept only when it reproduces the composed system's own forward
    on one training batch: a kernel with another activation or architecture
    moves the system's weights through a different network, so its training
    accuracy rises while the system's forward stays at chance.

    Momentum is the one accumulating state the one-step parity probe
    cannot see (measured 2026-12-07: kernel with momentum 0.0778 vs
    detached 0.9639), so the gate reads declarations instead: a euclidean
    momentum update attaches only to a backend declaring
    ``supports_momentum`` and carrying the heavy-ball buffer; every other
    backend detaches, and non-euclidean updates refuse outright because
    their step_size semantics are not the kernel's plain SGD (TODO137).

    Args:
        system: The composed system to potentially attach a kernel backend to.
        coordinate: The coordinate with its six axis selections.
        task: The task whose training batch is the parity probe; ``None`` keeps
            the rung without a check.
        device: The device the probe batch is moved to.
        requested: The schedule's backend rung (``auto`` / ``reference`` /
            ``kernel`` / ``triton``). ``reference`` never attaches; an
            explicit kernel request skips the promoted-status gate but
            never the parity gate.

    Returns:
        The rung the cell will actually run: ``"kernel"`` when a backend
        is attached and kept, else ``"reference"``. A requested rung that
        is unavailable falls back to reference — loudly recorded by the
        caller, never silently (TODO136 F7).
    """
    if requested == "reference":
        return "reference"
    from computronium.acceleration.dispatch import finish_with_backend
    from computronium.acceleration.registry import find_algorithm_for_coordinate

    momentum, refused = _update_momentum_gate(system)
    if refused:
        return "reference"

    # Find matching algorithm spec for this coordinate
    alg_spec = find_algorithm_for_coordinate(coordinate)
    if alg_spec is None:
        return "reference"

    # "auto" attaches only a verified/promoted kernel; an explicit kernel
    # request names the rung itself and is gated by parity below instead.
    if requested == "auto" and alg_spec.status not in {
        "kernel_verified",
        "microbenched",
        "campaign_ready",
    }:
        return "reference"

    try:
        finish_with_backend(system, alg_spec, requested)
    except ValueError:
        return "reference"
    backend = getattr(system, "_kernel_backend", None)
    keep, detach = _backend_gate(backend, momentum)
    if detach:
        system.detach_kernel_backend()
    if not keep:
        return "reference"
    if not _parity_keeps(system, coordinate, geometry, task, device, backend, alg_spec):
        return "reference"
    return "kernel"


def _parity_key(
    coordinate: Any,
    geometry: Mapping[str, Any] | None,
    task: Any,
    alg_spec: Any,
) -> tuple[Any, ...]:
    """The cell identity the attach decision depends on."""
    geometry_key = tuple(sorted((str(k), repr(v)) for k, v in (geometry or {}).items()))
    return (
        alg_spec.id,
        coordinate.cell_key(),
        geometry_key,
        getattr(task, "name", ""),
        repr(getattr(task, "input_dim", None)),
        repr(getattr(task, "output_dim", None)),
    )


def _kernel_matches_cell(
    coordinate: Any,
    geometry: Mapping[str, Any] | None,
    task: Any,
    system: Any,
    backend: Any,
    alg_spec: Any,
    probe_input: tuple[torch.Tensor, torch.Tensor | None] | torch.Tensor,
) -> bool:
    """The cached parity verdict for one composed cell."""
    key = _parity_key(coordinate, geometry, task, alg_spec)
    with _PARITY_LOCK:
        cached = _PARITY_CACHE.get(key)
        if cached is None:
            cached = _kernel_matches_reference(system, backend, alg_spec, probe_input)
            _PARITY_CACHE[key] = cached
    return cached


def _parity_probe(
    system: Any, task: Any, device: str
) -> tuple[torch.Tensor, torch.Tensor | None] | None:
    """One training batch (x, y) on ``device``, kept whole for a sequence geometry.

    Returns ``(x, y)`` where ``y`` may be ``None`` if the task batch has no target
    (e.g., unsupervised). Callers that need a target for step parity should
    check ``y is not None`` before proceeding.
    """
    from computronium.ontology.geometry import is_sequence_geometry

    try:
        batch = next(iter(task.get_dataloader("train")))
    except TypeError, StopIteration:
        batch = task.get_batch("train", batch_size=32)

    if isinstance(batch, list | tuple):
        items = list(batch)
        if len(items) == 2 or isinstance(batch, tuple):
            sample_x, sample_y = items[0], items[1]
        elif items and all(b.shape == items[0].shape for b in items):
            sample_x = torch.stack(items)
            sample_y = None
        else:
            sample_x = items[0]
            sample_y = None
    else:
        sample_x = batch
        sample_y = None

    if hasattr(sample_x, "x") and hasattr(sample_x, "edge_index"):
        return None

    batch_x = sample_x.to(device)
    batch_y = sample_y.to(device) if sample_y is not None else None

    if is_sequence_geometry(system.geometry) and batch_x.dim() == 3:
        return batch_x, batch_y
    flat_x = batch_x.reshape(batch_x.shape[0], -1)
    if batch_y is None or batch_y.dim() == 1:
        flat_y = batch_y
    else:
        flat_y = batch_y.reshape(batch_y.shape[0], -1)
    return flat_x, flat_y


def _kernel_matches_reference(
    system: Any,
    backend: Any,
    alg_spec: Any,
    probe_input: tuple[torch.Tensor, torch.Tensor | None] | torch.Tensor,
) -> bool:
    """Whether the attached rung reproduces the composed system's forward and step."""

    # Handle both old (tensor) and new (tuple) probe_input formats
    if isinstance(probe_input, tuple):
        probe_x, probe_y = probe_input
    else:
        # Backward compatibility: old forward-only probe
        probe_x = probe_input
        probe_y = None

    # --- Forward parity (existing check) ---
    if not _check_forward_parity(system, backend, alg_spec, probe_x):
        return False

    # --- Step parity (new check) ---
    if probe_y is None:
        return True

    return _check_step_parity(system, backend, alg_spec, probe_x, probe_y)


def _rng_snapshot() -> tuple[torch.Tensor, list[torch.Tensor] | None]:
    """(CPU, CUDA) RNG states so both probe sides start from one stream.

    A stochastic step (SNN Bernoulli rate encoding, TODO137 Phase 8)
    draws from the ambient generator: without replay the kernel side
    samples a different stream position than the reference side saw,
    and the probe compares two different steps. Restoring the snapshot
    before the kernel side makes the comparison like-for-like, exactly
    as separate seeded rung runs consume it.
    """
    cuda_states = torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None
    return torch.get_rng_state(), cuda_states


def _rng_restore(snapshot: tuple[torch.Tensor, list[torch.Tensor] | None]) -> None:
    """Restore a snapshot taken by :func:`_rng_snapshot`."""
    cpu_state, cuda_states = snapshot
    torch.set_rng_state(cpu_state)
    if cuda_states is not None:
        torch.cuda.set_rng_state_all(cuda_states)


def _check_forward_parity(
    system: Any, backend: Any, alg_spec: Any, probe_x: torch.Tensor
) -> bool:
    """Check that kernel forward matches reference forward."""
    from computronium.acceleration.parity import assert_parity

    snapshot = _rng_snapshot()
    try:
        reference = system.forward(probe_x)
        _rng_restore(snapshot)
        kernel_logits, _ = backend.forward(probe_x)
        assert_parity(reference, kernel_logits, alg_spec.parity)
    except Exception as exc:  # ruff: ignore[blind-except] - any mismatch keeps the reference
        reason = f"{type(exc).__name__}: {exc}"
        logger.warning(
            "keeping the reference rung",
            extra={"algorithm": alg_spec.id, "reason": reason},
        )
        return False
    return True


def _check_step_parity(
    system: Any,
    backend: Any,
    alg_spec: Any,
    probe_x: torch.Tensor,
    probe_y: torch.Tensor,
) -> bool:
    """Check that kernel training step matches reference training step."""
    from computronium.core.pipeline import run_train_step

    # Save initial parameter state (geometry.params are the canonical parameters)
    initial_params = {
        name: p.detach().clone() for name, p in system.geometry.params.items()
    }

    # Run reference step (without kernel backend)
    kernel_backend = getattr(system, "_kernel_backend", None)
    if kernel_backend is not None:
        system.detach_kernel_backend()

    snapshot = _rng_snapshot()
    try:
        # Joint (plastic) systems train through the P-axis in their own
        # train_step; the reference step must engage it too, or the gate
        # compares the kernel against a step the composed system never
        # takes (TODO137 Phase 6: routing cell).
        plasticity_value: object | None = None
        context_value: object | None = None
        psi_value: dict[str, torch.Tensor] | None = None
        plasticity = getattr(system, "plasticity", None)
        initial_psi = getattr(plasticity, "initial_psi", None)
        context = getattr(system, "context", None)
        if callable(initial_psi) and context is not None:
            plasticity_value = plasticity
            context_value = context
            psi_value = cast(
                "dict[str, torch.Tensor]",
                initial_psi(context, batch_size=probe_x.shape[0]),
            )
        run_train_step(
            system.substrate,
            system.geometry,
            system.dynamics,
            system.credit,
            system.update,
            probe_x,
            probe_y,
            plasticity=plasticity_value,
            psi=psi_value,
            context=context_value,
            loss_fn=getattr(system, "loss_fn", None),
        )
    except Exception as exc:
        if kernel_backend is not None:
            system.attach_kernel_backend(kernel_backend)
        reason = f"{type(exc).__name__}: {exc}"
        logger.warning(
            "keeping the reference rung (reference step failed)",
            extra={"algorithm": alg_spec.id, "reason": reason},
        )
        return False

    # Compute reference parameter delta
    ref_delta_flat = _compute_param_delta(system, initial_params)

    # Restore initial parameters
    with torch.no_grad():
        for name, initial in initial_params.items():
            system.geometry.params[name].copy_(initial)

    # Re-attach kernel backend
    if kernel_backend is not None:
        system.attach_kernel_backend(kernel_backend)

    # Run kernel step from the same RNG stream position the reference
    # step started at (TODO137 Phase 8: stochastic steps replay).
    _rng_restore(snapshot)
    try:
        backend.train_step(probe_x, probe_y)
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
        logger.warning(
            "keeping the reference rung (kernel step failed)",
            extra={"algorithm": alg_spec.id, "reason": reason},
        )
        return False

    # Compute kernel parameter delta
    kernel_delta_flat = _compute_param_delta(system, initial_params)

    # Compare deltas
    return _compare_deltas(alg_spec, ref_delta_flat, kernel_delta_flat)


def _compute_param_delta(
    system: Any, initial_params: dict[str, torch.Tensor]
) -> torch.Tensor:
    """Compute flattened parameter delta from initial state."""
    delta_parts = []
    for name, initial in initial_params.items():
        current = system.geometry.params[name].detach()
        delta_parts.append((current - initial).reshape(-1))
    return torch.cat(delta_parts) if delta_parts else torch.tensor([])


def _compare_deltas(
    alg_spec: Any,
    ref_delta: torch.Tensor,
    kernel_delta: torch.Tensor,
) -> bool:
    """Compare reference and kernel parameter deltas."""
    if ref_delta.numel() == 0 and kernel_delta.numel() == 0:
        return True

    if ref_delta.numel() != kernel_delta.numel():
        logger.warning(
            "keeping the reference rung (parameter count mismatch)",
            extra={
                "algorithm": alg_spec.id,
                "ref_params": ref_delta.numel(),
                "kernel_params": kernel_delta.numel(),
            },
        )
        return False

    # Identical zero steps agree exactly (cosine is undefined at zero norm):
    # a rule whose gradient vanishes at the cell's gains (rate STDP at
    # a_plus == a_minus, TODO137 Phase 5) must not read as a mismatch.
    if ref_delta.norm() == 0 and kernel_delta.norm() == 0:
        return True

    # Cosine similarity check (direction of update)
    cos_sim = torch.nn.functional.cosine_similarity(
        ref_delta.unsqueeze(0), kernel_delta.unsqueeze(0), dim=1
    ).item()

    # Max absolute difference check (magnitude of update)
    max_abs_diff = torch.abs(ref_delta - kernel_delta).max().item()

    # Tolerances (could be made configurable per algorithm)
    min_cosine = 0.95
    max_abs_tol = 1e-3

    if cos_sim < min_cosine or max_abs_diff > max_abs_tol:
        logger.warning(
            "keeping the reference rung (step parity failed)",
            extra={
                "algorithm": alg_spec.id,
                "cosine_similarity": cos_sim,
                "max_abs_diff": max_abs_diff,
                "min_cosine": min_cosine,
                "max_abs_tol": max_abs_tol,
            },
        )
        return False

    return True


__all__ = [
    "CellEvaluation",
    "TaskScheduler",
    "TaskShape",
    "cell_record",
    "compute_energy_metrics",
    "compute_stability_metrics",
    "evaluate_cell",
    "history_metrics",
    "record_from_evaluation",
    "task_instance",
    "task_shape",
]

# An exact Jacobian costs d backward passes and an O(d^3) eigen-decomposition.
# Measured on CUDA at the campaign's widest cell (hidden 256 x 5 layers, d=1536):
# 2.6s to build, 0.4s to factor — 3% of the cell it describes, so the cap sits
# above the declared space rather than truncating it. A cap, not a silent
# wrong number: past it the settle telemetry is reported without a Jacobian.
_MAX_JACOBIAN_WIDTH: Final[int] = 1536

logger = get_logger(__name__)

# Seed and compose one cell at a time: torch's RNG is process-global, so
# concurrent cells would otherwise draw each other's initialization.
_RNG_LOCK = threading.Lock()
#: The paths warmed in this process. The first compose draws from the RNG (a
#: lazily imported initializer), so a seeded first cell is not its seed's cell
#: (measured 2026-12-05: the same seed composed to 2.972665 then 11.941849).
#: Warm once, then seed: the warm-up is the guard until the initializer takes
#: an explicit generator.
_WARMED: set[str] = set()

# Tasks are reused within a process: setup costs ~1s, and a campaign evaluates
# hundreds of cells against a handful of tasks. The lock is required under
# free-threaded CPython — several workers ask for the same task at once.
_TASK_CACHE: dict[tuple[str, str, int], Any] = {}
_TASK_SETUP: set[tuple[str, str, int]] = set()
_TASK_LOCK: Final[threading.Lock] = threading.Lock()

# The attach guard answers a per-cell question, but it used to pay one forward
# and one kernel equilibrium per seed. Cache the decision by cell identity
# (TODO107 D6); replication must not repeat the probe.
_PARITY_CACHE: dict[tuple[Any, ...], bool] = {}
_PARITY_LOCK: Final[threading.Lock] = threading.Lock()

# One CUDA device trains one cell at a time. Inductor's static Triton launcher
# and cuSOLVER's QR wrapper keep per-module state that concurrent launches
# corrupt (measured: CUDA_ERROR_INVALID_HANDLE, "lazy wrapper should be called
# at most once"), and concurrent cells on one device measure contention rather
# than the cell's own walltime.
_DEVICE_LOCKS: dict[str, threading.Lock] = {}
_DEVICE_LOCKS_GUARD: Final[threading.Lock] = threading.Lock()


def _device_lock(device: str) -> threading.Lock | None:
    """The lock for one CUDA device, or ``None`` for a CPU device."""
    resolved = _resolve_device(device)
    if not resolved.startswith("cuda"):
        return None
    with _DEVICE_LOCKS_GUARD:
        return _DEVICE_LOCKS.setdefault(resolved, threading.Lock())


def _cell_replay_hash(
    provenance: Provenance, coordinate: Coordinate, schedule: Schedule
) -> str:
    """Per-cell replay identity: measurement key plus code/dataset provenance.

    ``measurement_key`` carries the seed, task, device and determinism flag,
    so two seeds of one coordinate hash differently (R5a); the older
    hand-assembled field list omitted the seed.
    """
    replay_data = "|".join((
        provenance.code_sha,
        provenance.dataset_version,
        coordinate.measurement_key(schedule),
    ))
    return hashlib.sha256(replay_data.encode()).hexdigest()[:16]


def _primary_metric_key(task_id: str) -> str:
    """Get the payload key for the task's primary objective."""
    try:
        registry = get_task_registry()
        spec = registry.get(task_id)
        for obj in spec.objectives:
            if obj.name == spec.primary_objective and obj.payload_key:
                return obj.payload_key
    except Exception:
        pass
    return "val_acc"


def _core_metric_keys(task_id: str) -> set[str]:
    """Get the set of core metric keys for a task (those that gate cell validity)."""
    try:
        registry = get_task_registry()
        spec = registry.get(task_id)
        keys = set()
        for obj in spec.objectives:
            if obj.is_measured and obj.payload_key:
                keys.add(obj.payload_key)
        keys.update({"loss", "val_loss", "train_loss"})
        return keys
    except Exception:
        return {"loss", "val_loss", "train_loss", "val_acc", "train_acc", "accuracy"}


class EvaluationError(RuntimeError):
    """A cell could not be evaluated. Carries the taxonomy code and context.

    ``context`` names what the evaluator knew that the writer cannot see from
    outside: the phase that died and how many epochs ran. The box and the
    fidelity travel from the writer, which holds the coordinate and schedule
    (TODO124 R5).
    """

    def __init__(
        self,
        cause: str,
        message: str,
        context: Mapping[str, Any] | None = None,
    ) -> None:
        self.cause = cause
        self.context: dict[str, Any] = dict(context or {})
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class CellEvaluation:
    """One trained cell: what it measured and what it was actually given."""

    metrics: Mapping[str, float]
    params: Mapping[str, Any]
    param_count: int
    walltime_s: float
    epochs_completed: int
    task_id: str
    checkpoint_path: str | None = None
    convergence_curve: list[dict[str, float]] | None = None
    #: Auxiliary metrics dropped as non-finite. A settle that diverged still
    #: trains, so the dropped keys are the only record of the divergence: a
    #: ceiling probe reads them instead of the cell's status.
    nonfinite_metrics: tuple[str, ...] = ()


def _declared_task(task_id: str, device: str, num_workers: int = 0) -> Any:
    """The task's own declaration, cached per (task, device, num_workers).

    ``create_task`` reads the class's declared shape, layout and loss; only
    ``setup`` reads the data. Composition needs the declaration alone, so it
    must not pay the dataset's first load (TODO119 T5: rung 0's 89.3 s against
    0.1 s after was ``setup``).
    """
    from computronium.domains.factory import create_task

    resolved_device = _resolve_device(device)
    key = (task_id, resolved_device, num_workers)
    with _TASK_LOCK:
        cached = _TASK_CACHE.get(key)
    if cached is not None:
        return cached
    task = create_task(
        task_id, device=resolved_device, quick_mode=True, num_workers=num_workers
    )
    with _TASK_LOCK:
        _TASK_CACHE.setdefault(key, task)
        return _TASK_CACHE[key]


def _task(task_id: str, device: str, num_workers: int = 0) -> Any:
    """The set-up task, cached per (task, device, num_workers)."""
    task = _declared_task(task_id, device, num_workers)
    key = (task_id, _resolve_device(device), num_workers)
    with _TASK_LOCK:
        if key in _TASK_SETUP:
            return task
    task.setup()
    with _TASK_LOCK:
        _TASK_SETUP.add(key)
        return task


@dataclass(frozen=True, slots=True)
class TaskShape:
    """What a task will be trained at: its own input shape and its class count.

    The shape is carried whole rather than flattened, because a topology that
    consumes space (a conv stack wants channels and a grid, an NCA wants a
    grid) must be given the task's real extent instead of a guessed one.
    """

    input_shape: tuple[int, ...]
    output_dim: int
    # The loss inventory row the task names (``core/losses.py``): a class
    # index or a continuous value. The declared space refuses a class-only
    # primitive on a continuous target; the planner must not have to try the
    # cell to learn that (measured 2026-11-14, TODO91 §8 regression lane).
    target_kind: Literal["class_index", "continuous"] = "class_index"
    # The layout the task's loader emits: a time-major batch carries a leading
    # time axis, so the declared space refuses a cell that has none.
    batch_layout: BatchLayout = "flat"
    # The task reads token ids and labels every token. Only a geometry that
    # declares the token lane consumes this shape; every other geometry is
    # refused by name instead of raising inside its first Linear (measured:
    # tiny_shakespeare/feedforward read 128 token positions as one row).
    token_lane: bool = False

    @property
    def input_dim(self) -> int:
        """Flattened input width — ``(1, 8, 8)`` becomes 64."""
        return math.prod(self.input_shape)


def _task_shape(task: Any) -> TaskShape:
    """The shape a set-up task reports; the declaration is the source.

    This is the loaded side of the full-lane lock: it reads ``input_dim`` and
    ``output_dim`` after ``setup`` and compares them to :func:`task_shape`.
    """
    declared = task.input_dim
    if declared is None:
        msg = f"task {task.name!r} declares no input_dim"
        raise EvaluationError("invalid_config", msg)
    shape = (
        tuple(int(d) for d in declared)
        if isinstance(declared, tuple | list)
        else (int(declared),)
    )
    return TaskShape(
        input_shape=shape,
        output_dim=int(task.output_dim),
        target_kind=LOSS_INVENTORY[task.loss_kind].target,
        batch_layout=task.batch_layout,
        token_lane=task.token_lane,
    )


def _declared_shape(task: Any) -> TaskShape:
    """The shape the task's registry row declares, without its data load."""
    spec = get_task_registry().get(task.name)
    if spec.input_shape is None or spec.output_dim is None:
        msg = f"task {task.name!r} declares no input shape"
        raise EvaluationError("invalid_config", msg)
    return TaskShape(
        input_shape=tuple(int(d) for d in spec.input_shape),
        output_dim=int(spec.output_dim),
        target_kind=LOSS_INVENTORY[task.loss_kind].target,
        batch_layout=task.batch_layout,
        token_lane=task.token_lane,
    )


def task_shape(task_id: str, device: str = "auto") -> TaskShape:
    """The shape a task will be trained at, from its own declaration.

    The search space asks the evaluator for this rather than composing against
    a guessed shape: shape is a property of the task, and the space must
    filter cells with the same shape the evaluator will use. The declaration
    is the registry's, so composition spends no data load: ``setup`` reads the
    dataset and a cell pays it once (TODO119 T5, TODO121 R4).
    """
    return _declared_shape(_declared_task(task_id, device))


def task_instance(task_id: str, device: str = "auto") -> Any:
    """The set-up task instance the evaluator will use (cached per device).

    A geometry that reads task data (a graph's ``edge_index``) must compose
    against this instance: shape alone cannot carry connectivity, and a
    legality check without it refuses a cell the evaluator would run.
    """
    return _task(task_id, device)


def evaluate_cell(
    coordinate: Coordinate,
    schedule: Schedule,
    geometry: Mapping[str, Any] | None = None,
    checkpoint_dir: str | None = None,
    resume_checkpoint_path: str | None = None,
    params: Mapping[str, Any] | None = None,
) -> CellEvaluation:
    """Train one coordinate on the schedule's task and measure it.

    Args:
        coordinate: The six-axis selection and its hyperparameters.
        schedule: Epochs, seed, batch limit, task identity, and device.
        geometry: Topology overrides for the geometry axis.
        checkpoint_dir: Optional directory to save checkpoints. If provided and
            schedule.checkpoint_every_n > 0, checkpoints are saved here.
        params: Optional experiment parameters, may include deadline_check
            and step_probe callbacks.

    Returns:
        CellEvaluation carrying the measured metrics and the effective
        hyperparameters the composed config actually held (R6).

    Raises:
        EvaluationError: The task, the composition, or the training run failed.
    """
    lock = _device_lock(schedule.device)
    if lock is None:
        return _evaluate_cell(
            coordinate,
            schedule,
            geometry,
            checkpoint_dir,
            resume_checkpoint_path,
            params,
        )
    with lock:
        return _evaluate_cell(
            coordinate,
            schedule,
            geometry,
            checkpoint_dir,
            resume_checkpoint_path,
            params,
        )


def _warm_composition(
    coordinate: Coordinate,
    geometry: Mapping[str, Any] | None,
    shape: TaskShape,
    param_budget: int,
    task: Any,
) -> None:
    """Compose once, outside the cell's own seeding: the first draw is lazy.

    The compose path's first call in a process consumes RNG that no cell
    declared, so the first cell's weights are not its seed's. Warming it
    once makes ``seed -> compose`` the only path to a cell's weights.

    A refused box warms nothing: the cell's own compose raises the same
    refusal as an ``illegal`` row, so the warm-up only swallows it.
    """
    if "compose" in _WARMED:
        return
    _WARMED.add("compose")
    try:
        _compose_cell(coordinate, geometry, shape, param_budget, task)
    except EvaluationError:
        pass


def _evaluate_cell(  # ruff: ignore[too-many-locals] - continual branch added one
    coordinate: Coordinate,
    schedule: Schedule,
    geometry: Mapping[str, Any] | None = None,
    checkpoint_dir: str | None = None,
    resume_checkpoint_path: str | None = None,
    params: Mapping[str, Any] | None = None,
) -> CellEvaluation:
    resolved_device = _resolve_device(schedule.device)
    # The task's first setup draws from the process RNG (a split, a loader's
    # order), so seeding before it gives the first cell's weights a different
    # stream than its own seed names (measured 2026-12-05: cell 1 = 0.523,
    # cell 2 = 0.3152, and a 1-batch warm-up moved the first to 0.3152).
    # Set up first, then seed: every cell's weights are its seed's.
    task = _task(schedule.task_id, schedule.device, schedule.num_workers)
    with _RNG_LOCK:
        shape = task_shape(schedule.task_id, schedule.device)
        _warm_composition(coordinate, geometry, shape, schedule.param_budget, task)
        _set_seeds(schedule.seed, schedule.deterministic)
        cell = _compose_cell(coordinate, geometry, shape, schedule.param_budget, task)

        # GPU Kernel Cache for SEC (TODO99 #8): Attach algorithm kernel backend when on CUDA
        # Move system to target device first so kernel config uses correct device
        if resolved_device == "cuda":
            cell.system.to("cuda")  # pyright: ignore[reportAttributeAccessIssue] - runtime System exposes to
        elif resolved_device == "cpu":
            cell.system.to("cpu")  # pyright: ignore[reportAttributeAccessIssue] - runtime System exposes to

        backend_rung = "reference"
        if resolved_device == "cuda":
            try:
                backend_rung = _attach_algorithm_kernel_backend(
                    cell.system,
                    coordinate,
                    task,
                    resolved_device,
                    geometry,
                    requested=schedule.backend,
                )
            except Exception:
                # Kernel attachment failed; fall back to reference implementation
                backend_rung = "reference"

        config = _create_trainer_config(schedule, resolved_device, params)
        trainer_class = _choose_trainer_class(schedule, task)

        temp_dir, checkpoint_path_ref, checkpoint_callback = _setup_checkpointing(
            schedule, checkpoint_dir, config
        )

    start = time.monotonic()
    cl_matrix: list[list[float]] | None = None
    if schedule.continual_tasks > 0:
        trainer, history, cl_matrix = _run_continual_training(
            cast("type[SystemTrainer]", trainer_class),
            cell,
            task,
            config,
            schedule,
            resume_checkpoint_path,
            checkpoint_callback,
            setup_lock=_RNG_LOCK,
        )
    else:
        trainer, history = _run_training(
            cast("type[SystemTrainer]", trainer_class),
            cell,
            task,
            config,
            resume_checkpoint_path,
            checkpoint_callback,
            setup_lock=_RNG_LOCK,
        )
    walltime_s = time.monotonic() - start

    if temp_dir is not None:
        temp_dir.cleanup()

    metrics = _collect_all_metrics(trainer, history, cell, task, schedule, coordinate)
    _post_training_metrics(
        metrics, cell, task, schedule, coordinate, walltime_s, params
    )
    metrics.update(derived_metrics(history, walltime_s, metrics))
    if cl_matrix:
        metrics.update(_continual_metrics(cl_matrix))
    nonfinite = _validate_metrics_finite(metrics, coordinate, schedule.task_id)

    return CellEvaluation(
        metrics=metrics,
        params={
            **cell.params,
            "backend_requested": schedule.backend,
            "backend_rung": backend_rung,
        },
        param_count=cell.param_count,
        walltime_s=walltime_s,
        epochs_completed=len(history),
        task_id=schedule.task_id,
        checkpoint_path=checkpoint_path_ref[0],
        convergence_curve=_extract_convergence_curve(schedule, history),
        nonfinite_metrics=nonfinite,
    )


def _compose_cell(
    coordinate: Coordinate,
    geometry: Mapping[str, Any] | None,
    shape: TaskShape,
    param_budget: int,
    task: Any,
) -> ComposedCell:
    """Compose a cell system from coordinate and task shape.

    The declared task-shape rules are asked before the compose: a box that
    composes but cannot read this task's input (a token geometry on a flat
    sample) is refused by the same rule the planner never proposes it with,
    so the composer and the space agree. The builder's own missing topology
    is asked after, and it stays the composer's refusal.

    Raises:
        EvaluationError: ``cause="illegal"`` when the ontology refuses the box
            as declared — a pairing ``SystemConfig.validate`` forbids, a
            topology whose parameters the cell does not supply, or a
            ``search_space.task_refusal``. That is a property of the box, not
            of the primitive: the health matrix reads the cause and records the
            row as inapplicable instead of opening a defect for a primitive the
            registry already knows cannot compose this way (TODO127 D17).

            The refusal is a type, so a plain ``ValueError`` stays an ordinary
            ``error`` row: a typo'd parameter is work, and reading it as "the
            ontology refuses this box" ranked it as design (TODO127 I1).
    """
    from computronium.core.exceptions import StructuralVoidError
    from computronium.experiment.kernel.search_space import task_refusal
    from computronium.experiment.schema.record import FailureCause

    refusal = task_refusal(coordinate, shape, getattr(task, "name", None))
    if refusal is not None:
        raise EvaluationError(FailureCause.ILLEGAL, refusal)
    try:
        return compose_cell_system(
            coordinate=coordinate,
            geometry=dict(geometry or {}),
            input_shape=shape.input_shape,
            output_dim=shape.output_dim,
            param_budget=param_budget,
            task=task,
        )
    except StructuralVoidError as exc:
        raise EvaluationError(FailureCause.ILLEGAL, str(exc)) from exc


def _needs_stability(params: Mapping[str, Any] | None) -> bool:
    """Whether the run's declared objectives read the free-settle probe.

    A direct evaluation that declares nothing keeps the full telemetry: the
    absence of a declaration is not a declaration of absence. A run always
    carries ``objectives``, so its cells are gated.
    """
    if params is None or "objectives" not in params:
        return True
    objectives = params["objectives"]
    if not isinstance(objectives, tuple | list):
        return True
    return any(
        MEASURED_OBJECTIVES.get(str(name)) in STABILITY_METRICS for name in objectives
    )


def _continual_metrics(matrix: list[list[float]]) -> dict[str, float]:
    """Accuracy-matrix entries plus transfer/forgetting summaries."""
    from computronium.core.continual.metrics import (
        avg_forgetting,
        backward_transfer,
    )

    last = len(matrix) - 1
    finals = [row[last] for row in matrix]
    return {
        **{
            f"cl_acc_{i}_{j}": acc
            for i, row in enumerate(matrix)
            for j, acc in enumerate(row)
            if j >= i  # entries before a task trains are unmeasured, not zero
        },
        "backward_transfer": backward_transfer(matrix, last),
        "avg_forgetting": avg_forgetting(matrix, last),
        "mean_final_acc": sum(finals) / len(finals),
        "last_task_acc": finals[-1],
    }


def _post_training_metrics(
    metrics: dict[str, float],
    cell: ComposedCell,
    task: Any,
    schedule: Schedule,
    coordinate: Coordinate,
    walltime_s: float,
    params: Mapping[str, Any] | None = None,
) -> None:
    """Collect post-training metrics: stability, energy, substrate, plasticity, task-specific."""
    # Ensure system geometry is on the correct device for metrics computation
    # (trainer.close() moves geometry to CPU)
    resolved_device = _resolve_device(schedule.device)
    if hasattr(cell.system.geometry, "to"):
        cell.system.geometry.to(resolved_device)

    from computronium.ontology.geometry import is_sequence_geometry

    sequence = is_sequence_geometry(cell.system.geometry)
    sample_x, sample_count = _sample_inputs(task, resolved_device, time_major=sequence)
    # A PyG batch has no batch-free input, so the free-phase probes (settle
    # telemetry, Jacobian) are not defined for it; the energy estimate is.
    if sample_x is not None and _needs_stability(params):
        # A label-channel system reads a widened input; the probe carries a
        # zero channel (no label information) so settle telemetry still runs.
        metrics.update(
            compute_stability_metrics(cell.system, probe_input(cell.system, sample_x))
        )
    metrics.update(compute_energy_metrics(cell.system, batch_size=sample_count))

    # Substrate-specific objectives
    metrics.update(_compute_substrate_objectives(coordinate, metrics, walltime_s))

    # Plasticity objectives
    metrics.update(compute_plasticity_metrics(cell.system))

    # Domain-specific evaluation (perplexity, f1_score, bleu_score, mean_reward, etc.)
    _update_task_metrics(task, metrics, cell, schedule, coordinate)

    # Derived metric: energy_efficiency = primary_metric / energy_per_sample
    _add_energy_efficiency(metrics, schedule.task_id)


def _set_seeds(seed: int, deterministic: bool) -> None:
    """Set all random seeds for reproducibility."""
    import os
    import random

    import numpy as np

    torch.manual_seed(seed)
    if deterministic:
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
        torch.use_deterministic_algorithms(True)
    np.random.seed(seed)
    random.seed(seed)


def _choose_trainer_class(schedule: Schedule, task: Any):
    """Choose trainer class based on task domain and distributed backend."""
    # Check task domain for specialized trainers
    domain_type = getattr(task, "domain_type", None)
    if domain_type is not None:
        from computronium.domains.base import DomainType

        if domain_type == DomainType.RL:
            from computronium.core.system_trainer import RLSystemTrainer

            return RLSystemTrainer
        if domain_type == DomainType.GRAPH:
            from computronium.core.system_trainer import GraphSystemTrainer

            return GraphSystemTrainer

    # Default: distributed or standard SystemTrainer
    return (
        DistributedSystemTrainer
        if schedule.distributed_backend != "none"
        else SystemTrainer
    )


def _collect_all_metrics(
    trainer: SystemTrainer,
    history: list[dict[str, float]],
    cell: ComposedCell,
    task: Any,
    schedule: Schedule,
    coordinate: Coordinate,
) -> dict[str, float]:
    """Collect all metrics from history, trainer, and substrate."""
    if not history:
        # No epoch finished. Name the cause the trainer actually recorded: a
        # run-deadline cut is a timeout, not a training defect.
        resources = getattr(trainer, "_resources", None)
        if bool(getattr(resources, "deadline_exceeded", False)):
            from computronium.experiment.kernel.evaluate import EvaluationError

            msg = "run deadline expired before the first epoch completed"
            raise EvaluationError(
                "timeout",
                msg,
                context={"phase": "train", "epochs_completed": 0},
            )
    metrics = history_metrics(history)
    metrics.update(_collect_trainer_metrics(trainer))
    return metrics


def _update_task_metrics(
    task: Any,
    metrics: dict[str, float],
    cell: ComposedCell,
    schedule: Schedule,
    coordinate: Coordinate,
) -> None:
    """Update metrics with task-specific evaluation."""
    try:
        task_metrics = task.evaluate(
            cell.system, split=TaskSplit.VAL, max_batches=schedule.batch_limit
        )
        task_metrics_dict = task_metrics.to_dict()

        # Map task evaluation metric keys to the registry's expected payload keys.
        # The task registry defines payload_key for each objective; we use that
        # for the primary metric to ensure consistency with the trainer's history.
        try:
            from computronium.experiment.registry.task_registry import get_task_registry

            registry = get_task_registry()
            task_spec = registry.get(schedule.task_id)
            # Map primary metric: task eval returns "accuracy"/"mean_reward"/etc.,
            # but registry expects specific payload_key (e.g., "val_acc" for vision).
            primary_obj_name = task_spec.primary_objective
            for obj in task_spec.objectives:
                if obj.name == primary_obj_name and obj.payload_key:
                    # The task evaluation uses a domain-specific key (e.g., "accuracy",
                    # "perplexity", "mean_reward"). Map it to the registry's payload_key.
                    # We find which key in task_metrics_dict corresponds to the primary objective.
                    domain_key = _primary_domain_metric_key(task.domain_type)
                    if (
                        domain_key in task_metrics_dict
                        and obj.payload_key not in metrics
                    ):
                        metrics[obj.payload_key] = task_metrics_dict[domain_key]
                    break
        except Exception:
            # Fallback: use task metrics as-is
            pass

        # Add all task metrics (non-primary ones keep their original keys)
        for key, value in task_metrics_dict.items():
            if key not in metrics:  # Don't overwrite history metrics (e.g., val_acc)
                metrics[key] = value
    except Exception as exc:  # ruff: ignore[blind-except] - evaluation must not fail the cell
        logger.warning(
            "task.evaluate() failed for %s: %s | coordinate=%s | geometry=%s | substrate=%s | dynamics=%s | credit=%s | update=%s | plasticity=%s",
            schedule.task_id,
            exc,
            coordinate.cell_key()[:12],
            coordinate.geometry,
            coordinate.substrate,
            coordinate.dynamics,
            coordinate.credit,
            coordinate.update,
            coordinate.plasticity,
            exc_info=True,
        )


def _primary_domain_metric_key(domain_type: Any) -> str:
    """Get the metric key that a task's evaluate() returns for its primary metric."""
    from computronium.domains.base import DomainType

    if isinstance(domain_type, str):
        try:
            domain_type = DomainType(domain_type)
        except ValueError:
            return "accuracy"
    match domain_type:
        case DomainType.VISION | DomainType.TABULAR:
            return "accuracy"
        case DomainType.GRAPH:
            return "accuracy"
        case DomainType.LM | DomainType.LANGUAGE:
            return "perplexity"
        case DomainType.RL:
            return "mean_reward"
        case DomainType.TIMESERIES:
            return "mse"
        case DomainType.SCIENTIFIC:
            return "mse"
        case _:
            return "accuracy"


def _add_energy_efficiency(metrics: dict[str, float], task_id: str) -> None:
    """Add derived energy_efficiency metric if components exist."""
    primary_key = _primary_metric_key(task_id)
    primary_val = metrics.get(primary_key)
    energy_per_sample = metrics.get("energy_per_sample")
    if (
        primary_val is not None
        and energy_per_sample is not None
        and energy_per_sample > 0
    ):
        metrics["energy_efficiency"] = float(primary_val) / float(energy_per_sample)


def _validate_metrics_finite(
    metrics: dict[str, float], coordinate: Coordinate, task_id: str
) -> tuple[str, ...]:
    """Fail the cell only when a training metric is non-finite.

    Auxiliary diagnostics (energy proxies, spectral probes) divide by quantities
    a degenerate-but-trained cell can legitimately zero. A NaN there is dropped
    and returned, not used to discard an otherwise valid measurement: the
    returned keys are the cell's only record of a diverged settle.
    """
    import math

    nonfinite = sorted(k for k, v in metrics.items() if not math.isfinite(v))
    if not nonfinite:
        return ()
    core = _core_metric_keys(task_id)
    fatal = [k for k in nonfinite if k in core]
    if fatal:
        msg = f"non-finite training metrics {fatal} for {coordinate.cell_key()[:12]}"
        raise EvaluationError("numerical", msg)
    for key in nonfinite:
        del metrics[key]
    logger.warning(
        "Dropped non-finite auxiliary metrics %s for %s",
        nonfinite,
        coordinate.cell_key()[:12],
    )
    return tuple(nonfinite)


def _compute_substrate_objectives(
    coordinate: Coordinate,
    metrics: dict[str, float],
    walltime_s: float,
) -> dict[str, float]:
    """Compute substrate-specific objectives."""

    name_lower = coordinate.substrate.lower()
    factory_map = {
        "digital": SubstrateConfig.digital,
        "analog": SubstrateConfig.analog,
        "memristive": SubstrateConfig.memristive,
        "neuromorphic": SubstrateConfig.neuromorphic,
        "optical": SubstrateConfig.optical,
        "quantum": SubstrateConfig.quantum,
        "sparse": SubstrateConfig.sparse,
        "ternary": SubstrateConfig.ternary,
        "complex": SubstrateConfig.complex,
        "noisy": SubstrateConfig.noisy,
    }
    factory = factory_map.get(name_lower, SubstrateConfig.digital)
    dynamics_name = coordinate.dynamics
    if dynamics_name in {"diffusion", "spike_integration", "pc_alm"}:
        substrate_config = factory(noise_level=0.05)
    else:
        substrate_config = factory()
    substrate_spec = SubstrateSpec.from_config(substrate_config)
    settle_telemetry = {
        "energy_per_step": metrics.get("energy_per_step", 0.0),
        "settle_steps_used": metrics.get("settle_steps", 0),
        "free_energy_final": metrics.get(
            "hopfield_energy", metrics.get("free_energy", 0.0)
        ),
        "spike_rate": metrics.get("spike_rate", 0.0),
        "event_density": metrics.get("event_density", 0.0),
    }
    runtime_stats = {
        "walltime_s": walltime_s,
        "memory_mb": metrics.get("memory_usage", 0.0),
        "flops": metrics.get("flops", 0.0),
        "latency_ms": metrics.get("latency_ms", 0.0),
    }
    substrate_objectives = compute_substrate_objectives(
        substrate_spec, settle_telemetry, runtime_stats
    )
    return substrate_objectives


def _extract_convergence_curve(
    schedule: Schedule, history: list[dict[str, float]]
) -> list[dict[str, float]] | None:
    """Extract convergence curve for L1/L2 fidelity."""
    if schedule.fidelity not in {"L1", "L2", "L3"} or not history:
        return None
    curve_keys = {"train_loss", "val_loss", "train_acc", "val_acc", "learning_rate"}
    return [
        {
            **{k: float(v) for k, v in epoch.items() if k in curve_keys},
            "epoch": i + 1,
        }
        for i, epoch in enumerate(history)
    ]


def _determine_procedure_metadata() -> tuple[str, str, str]:
    """Extract procedure name, version, and code_hash from assessment procedures."""
    from computronium.experiment.evidence.procedures import (
        ASSESSMENT_PROCEDURES,
        get_assessment_procedure,
    )

    gate_verdict_proc = get_assessment_procedure(
        "gate_verdict", "1.0"
    ) or ASSESSMENT_PROCEDURES.get(
        "gate_verdict@1.0#" + "gate_verdict"[:8]  # Fallback key
    )

    if gate_verdict_proc is None:
        return "gate_verdict", "1.0", "default"
    return (
        gate_verdict_proc.name.split("@")[0],
        gate_verdict_proc.version,
        gate_verdict_proc.code_hash,
    )


def task_pass_bar(task_id: str) -> PassBar | None:
    """The task's gate ruler, or ``None`` when the registry declares none."""
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    try:
        return primary_pass_bar(get_task_registry().get(task_id))
    except Exception:
        return None


def clears_task_bar(bar: PassBar, metrics: Mapping[str, float]) -> bool:
    """Whether the primary metric beats the task's chance/majority ruler.

    A missing or non-finite metric cannot clear a bar. Equality does not either:
    a cell that measures the majority-class rate has learned nothing the
    trivial predictor did not.
    """
    measured = metrics.get(bar.metric_key)
    if measured is None or not math.isfinite(float(measured)):
        return False
    match bar.direction:
        case "maximize":
            return float(measured) > bar.value
        case "minimize":
            return float(measured) < bar.value
        case _:
            return False


def _build_status_with_procedures(
    passed: bool,
    complete: bool,
    within_ceiling: bool,
    param_count: int,
    param_budget: int,
    *,
    replay_hash: str | None = None,
    deterministic: bool = False,
    below_bar: str = "",
) -> Status:
    """Build schema Status with assessment procedure metadata (WP5).

    Reproducibility class is derived from replay hash presence and determinism:
    - REPLAYABLE: replay_hash present AND deterministic=True
    - REPRODUCIBLE: replay_hash present but not deterministic
    - UNVERIFIED: no replay hash
    """
    from computronium.experiment.evidence.status import (
        StatusLegacy,
        build_assessments_from_legacy,
    )
    from computronium.experiment.schema.record import (
        FailureCause,
        GateVerdict,
        Maturity,
        ReproducibilityClass,
        Severity,
        Status,
    )

    procedure_name, procedure_version, procedure_code_hash = (
        _determine_procedure_metadata()
    )

    # Determine reproducibility class (D10)
    if replay_hash and deterministic:
        reproducibility = ReproducibilityClass.REPLAYABLE
    elif replay_hash:
        reproducibility = ReproducibilityClass.COMPUTATIONALLY_REPRODUCIBLE
    else:
        reproducibility = ReproducibilityClass.REPLAYABLE

    # Maturity is earned by the promotion ladder, not declared by the schedule's
    # requested fidelity: a measurement starts at L0 whatever regime it ran.
    maturity = Maturity.L0

    # A FAIL names WHY it failed. A run-deadline cut is not a constraint
    # violation: reading it as one sends the next investigator after a
    # compatibility bug while the cell simply ran out of budget.
    cause = FailureCause.UNKNOWN
    if not passed:
        if not within_ceiling:
            cause = FailureCause.CONSTRAINT_VIOLATION
        elif below_bar and complete:
            cause = FailureCause.DIVERGENCE
        else:
            cause = FailureCause.TIMEOUT
    defect = _defect(complete, within_ceiling, param_count, param_budget)
    if below_bar:
        defect = f"{defect}; {below_bar}" if defect else below_bar

    legacy_status = StatusLegacy(
        gate_verdict=GateVerdict.PASS_ if passed else GateVerdict.FAIL,
        defect=defect,
        cause=cause,
        severity=Severity.LOW if passed else Severity.MEDIUM,
        quarantine=not passed,
        maturity=maturity,
        uncertainty={},
        reproducibility=reproducibility,
        assessment_procedure_version=procedure_version,
        ceec_link=None,
    )

    assessments = build_assessments_from_legacy(
        legacy_status,
        procedure_name=procedure_name,
        procedure_version=procedure_version,
        procedure_code_hash=procedure_code_hash,
    )

    return Status(
        gate_verdict=assessments.gate_verdict,
        defect=assessments.defect,
        cause=assessments.failure_classification,
        severity=assessments.severity,
        quarantine=assessments.quarantine,
        maturity=assessments.maturity,
        uncertainty=assessments.uncertainty,
        reproducibility=assessments.reproducibility,
        assessment_procedure_version=assessments.procedure_version,
        ceec_link=assessments.ceec_link,
    )


def _failed_payload(
    exc: EvaluationError, coordinate: Coordinate, schedule: Schedule
) -> dict[str, Any]:
    """The payload a failed cell writes: its box, fidelity and the phase.

    A failure without its box is a verdict nobody can read: the same timeout on
    two boxes is two defects, and a row carrying only the cause sends the next
    investigator after the wrong cell (TODO124 R5).
    """
    from computronium.experiment.schema.axis import StructuralAxis

    return {
        "status": "failed",
        "cause": exc.cause,
        "error": str(exc),
        "task_id": schedule.task_id,
        "fidelity": schedule.fidelity,
        "seed": schedule.seed,
        "box": {axis.value: getattr(coordinate, axis.value) for axis in StructuralAxis},
        **exc.context,
    }


def cell_record(
    coordinate: Coordinate,
    schedule: Schedule,
    provenance: Provenance,
    geometry: Mapping[str, Any] | None = None,
    checkpoint_dir: str | None = None,
    resume_checkpoint_path: str | None = None,
    params: Mapping[str, Any] | None = None,
) -> Record:
    """Evaluate one cell and wrap the measurement in a Record.

    The gate verdict is derived from what happened — the requested epochs ran
    and the metrics are finite — rather than stamped PENDING as the placeholder
    did.

    Assessment procedures are run to stamp procedure metadata (name, version, code_hash)
    into the record's status, implementing the three-tier evidence model (WP5).
    """
    from computronium.experiment.schema.record import (
        FailureCause,
        GateVerdict,
        Maturity,
        Record,
        ReproducibilityClass,
        Severity,
        Status,
    )

    try:
        evaluation = evaluate_cell(
            coordinate,
            schedule,
            geometry,
            checkpoint_dir,
            resume_checkpoint_path,
            params,
        )
    except EvaluationError as exc:
        cause = FailureCause(exc.cause)
        return Record.create(
            run_id=provenance.links.get("run_id", str(uuid.uuid4())),
            coordinate=coordinate,
            schedule=schedule,
            provenance=provenance,
            status=Status(
                gate_verdict=GateVerdict.FAIL,
                defect=str(exc),
                cause=cause,
                severity=Severity.HIGH,
                quarantine=True,
                maturity=Maturity.L0,
                uncertainty={},
                reproducibility=ReproducibilityClass.REPLAYABLE,
                assessment_procedure_version=ASSESSMENT_PROCEDURE_VERSION,
                ceec_link=None,
            ),
            payload=_failed_payload(exc, coordinate, schedule),
        )

    return record_from_evaluation(
        coordinate=coordinate,
        schedule=schedule,
        provenance=provenance,
        evaluation=evaluation,
    )


def record_from_evaluation(
    coordinate: Coordinate,
    schedule: Schedule,
    provenance: Provenance,
    evaluation: CellEvaluation,
    *,
    status: Status | None = None,
    extra_payload: Mapping[str, Any] | None = None,
) -> Record:
    """The record a completed evaluation writes: its box, identity and replay hash.

    ``status=None`` derives the gate verdict from what happened. A screen passes
    its own status instead, because a screen records a measurement and never
    adjudicates it (TODO95 D5); the box and the replay hash travel either way.
    """
    from computronium.experiment.schema.record import Record

    complete = evaluation.epochs_completed >= schedule.epochs
    within_ceiling = _within_ceiling(evaluation.param_count, schedule.param_budget)

    # Hash over: code_sha, dataset_version, coordinate + full schedule
    replay_hash = _cell_replay_hash(provenance, coordinate, schedule)

    payload: dict[str, Any] = {
        "status": "evaluated",
        **evaluation.metrics,
        "walltime_s": evaluation.walltime_s,
        "epochs_completed": evaluation.epochs_completed,
        "epochs_requested": schedule.epochs,
        "seed": schedule.seed,
        "fidelity": schedule.fidelity,
        "task_id": evaluation.task_id,
        "params": dict(evaluation.params),
        "param_count": evaluation.param_count,
        "param_budget": schedule.param_budget,
        "replay_hash": replay_hash,
    }
    # Add normalized metric (primary_metric normalized against task baseline)
    from computronium.domains._task_registry import get_baseline, normalize_score

    task_id = evaluation.task_id
    primary_key = _primary_metric_key(task_id)
    primary_val = evaluation.metrics.get(primary_key, 0.0)
    baseline = get_baseline(task_id)
    normalized_metric = normalize_score(primary_val, task_id, baseline)
    payload["normalized_metric"] = normalized_metric
    payload["primary_metric"] = primary_key
    # The gate ruler travels with the record: a PASS is a comparison against a
    # declared chance/majority rate, not an unqualified "defect-free". A screen
    # passes its own status and gets the ruler without the comparison, because
    # the bar is a gate's floor, not a screen's judgment (TODO95 D5).
    bar = task_pass_bar(task_id)
    below_bar = ""
    if status is None:
        below_bar = (
            ""
            if bar is None or clears_task_bar(bar, evaluation.metrics)
            else (
                "below bar: "
                f"{bar.metric_key}="
                f"{evaluation.metrics.get(bar.metric_key, float('nan')):.4f} "
                f"misses {bar.direction} {bar.value:.4f} ({task_id} {bar.metric_key})"
            )
        )
    payload["pass_bar"] = (
        None
        if bar is None
        else {
            "metric": bar.metric_key,
            "direction": bar.direction,
            "value": bar.value,
        }
    )
    payload["pass_bar_cleared"] = (
        None if bar is None or status is not None else not below_bar
    )
    if extra_payload:
        payload.update(extra_payload)
    if evaluation.checkpoint_path:
        payload["checkpoint_path"] = evaluation.checkpoint_path
    if evaluation.convergence_curve:
        payload["convergence_curve"] = evaluation.convergence_curve
    passed = complete and within_ceiling and not below_bar

    # Build legacy status and convert to schema Status with procedure metadata
    if status is None:
        status = _build_status_with_procedures(
            passed,
            complete,
            within_ceiling,
            evaluation.param_count,
            schedule.param_budget,
            replay_hash=replay_hash,
            deterministic=schedule.deterministic,
            below_bar=below_bar,
        )

    return Record.create(
        run_id=provenance.links.get("run_id", str(uuid.uuid4())),
        coordinate=coordinate,
        schedule=schedule,
        provenance=provenance,
        status=status,
        payload=payload,
        effective_params=dict(evaluation.params),
    )


def _within_ceiling(param_count: int, param_budget: int) -> bool:
    """Whether a cell honoured the parameter ceiling its schedule declared.

    The tolerance is R25's registered one, read from the same declaration as
    the ``param_budget_fairness`` predicate, so a cell the constraint accepts is
    a cell the gate passes.
    """
    if param_budget <= 0:
        return True
    return param_count <= param_budget * (1 + PARAM_BUDGET_TOLERANCE)


def _defect(
    complete: bool, within_ceiling: bool, param_count: int, param_budget: int
) -> str:
    match (complete, within_ceiling):
        case (True, True):
            return ""
        case (False, True):
            return "training stopped before the requested epochs"
        case (True, False):
            return (
                f"{param_count} parameters exceeds the declared ceiling {param_budget}"
            )
        case _:
            return (
                "training stopped before the requested epochs; "
                f"{param_count} parameters exceeds the declared ceiling {param_budget}"
            )
