"""Kernel-native system composition for grid cells.

Composes a full grid cell (dynamics × credit × update × topology) from the
single-source config classmethods and registries — no preset tables.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from functools import lru_cache
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from computronium.core.label_channel import (
    LabelChannelSystem,
    augmented_input_shape,
    label_augmented,
)
from computronium.core.logging import get_logger
from computronium.core.pipeline import _task_loss_tensor, forward_pass
from computronium.core.system_trainer import (
    compose_joint_system_from_configs,
    compose_system_from_configs,
)
from computronium.core.system_trainer.factory import param_count
from computronium.experiment.learning.prior import apply_dynamics_step_size
from computronium.experiment.schema.axis import StructuralAxis
from computronium.experiment.schema.geometry_keys import (
    allowed_geometry_keys,
)
from computronium.experiment.schema.harvest import (
    ActiveSpace,
    harvest_schema,
)
from computronium.ontology.credit import Phase
from computronium.ontology.dynamics import SETTLE_STEP_DEFAULT, StateDynamicsConfig
from computronium.ontology.dynamics._state import set_state_field
from computronium.ontology.system import SystemState
from computronium.ontology.utils import _learnable_weight_names

if TYPE_CHECKING:
    from collections.abc import Mapping

    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.ontology import GeometryConfig, System

__all__ = [
    "DERIVED_PARAMS",
    "GRID_CREDITS",
    "GRID_DYNAMICS",
    "GRID_UPDATES",
    "ComposedCell",
    "ProposalComposeError",
    "_fit_geometry",
    "build_geometry_config",
    "compose_cell_system",
    "compose_configs",
    "derived_params",
    "geometry_param_count",
]

#: Knobs composition derives from another axis's declaration. The rule is one
#: table: composition applies it, and rung 0 prints it (TODO117 P2). A target
#: the box names itself is not derived.
DERIVED_PARAMS: Mapping[str, tuple[tuple[str, str], ...]] = MappingProxyType({
    "credit.pc_alm": (("credit.beta", "dynamics.beta"),),
})

logger = get_logger(__name__)

GRID_DYNAMICS: tuple[str, ...] = (
    "energy_minimization",
    "predictive_settelling",
    "error_predictive_coding",
    "spike_integration",
    "instantaneous",
    "lazy",
    "diffusion",
)

GRID_CREDITS: tuple[str, ...] = (
    "thermodynamic_contrast",
    "local_contrastive",
    "random_projections",
    "local_goodness",
    "temporal_trace",
    "target_inversion",
    "homeostatic",
    "pepita",
    "gradient",
)

GRID_UPDATES: tuple[str, ...] = (
    "euclidean",
    "adam",
    "local_adam",
    "ortho_adam",
    "lion",
    "elastic_consolidation",
    "riemannian_orthogonal",
    "muon",
    "spectral_constrained",
)


class ProposalComposeError(ValueError):
    """A proposal's geometry or task could not be resolved to a runnable system."""


def _synthetic_batch(batch_size: int, input_shape: tuple[int, ...], output_dim: int):
    """Create a synthetic batch with appropriate dtype for the input shape."""
    import torch

    if len(input_shape) == 1:
        # 1D input: default to float for continuous features (RL, tabular, etc.)
        # Only use long for token sequences if output_dim suggests vocab size
        x = torch.randn(batch_size, input_shape[0])
    elif len(input_shape) == 2:
        # (H, W) grayscale
        x = torch.randn(batch_size, 1, *input_shape)
    elif len(input_shape) == 3:
        x = torch.randn(batch_size, *input_shape)
    else:
        x = torch.randn(batch_size, *input_shape)

    # Target: random labels (always long for classification)
    y = torch.randint(0, output_dim, (batch_size,))
    return x, y


#: Credits the composition dry run gates: each had a known detached-graph or
#: feedback-width failure mode. The search space keeps this set; rung 0's
#: unwired check asks for every credit (TODO117 P2).
_DRY_RUN_CREDITS: frozenset[str] = frozenset({"random_projections", "gradient"})


def _dry_run_trainable(  # ruff: ignore[too-many-statements, too-many-branches, too-many-return-statements, too-many-locals, complex-structure]
    coordinate: Coordinate,
    geometry: Mapping[str, object],
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int,
    task: Any | None = None,
    checks: frozenset[str] | None = None,
) -> tuple[bool, str]:
    """Run a minimal dry-run to verify the cell can train.

    This catches:
    - RandomProjectionsCredit: detached settle graph or feedback/act width mismatch
    - GradientCredit: no gradient reaching learnable weights (detached graph)
    - Other credits: any failure in compute_pseudo_gradient

    Args:
        coordinate: The six-axis coordinate.
        geometry: Topology parameters.
        input_shape: The task's input shape.
        output_dim: Number of output classes.
        param_budget: Parameter budget.
        task: Optional task instance for graph edge_index extraction.
        checks: Credits the dry-run trains; ``None`` means the search space's
            own gated set. Rung 0 passes every credit.

    Returns:
        (ok, reason): True if dry-run passes, False with reason if it fails.
    """
    import torch

    from computronium.core.system_trainer.spec import stochastic_credit

    # Only run dry-run for credits that have known failure modes
    credit_name = coordinate.credit
    checked = _DRY_RUN_CREDITS if checks is None else checks
    # Skip dry-run for graph geometry (requires full graph data, not dummy batch)
    if coordinate.geometry == "graph":
        return True, "graph geometry skipped"
    if credit_name not in checked:
        return True, "credit not checked"
    # The gate scores the cell with cross-entropy on a task batch. An RL task
    # has no supervised label (pendulum's batch y is a dummy index into a
    # one-wide head), and a regression/one-class head makes CE constant, so the
    # gate reads its own degenerate loss as "all-zero pseudo-gradients" and
    # filters every continuous-control cell out of the space.
    if task is not None:
        from computronium.domains.base import DomainType

        if getattr(task, "domain_type", None) == DomainType.RL:
            return True, "RL task: no supervised batch to score"
    if output_dim < 2:
        return True, "degenerate head: cross-entropy on one class is constant"

    try:  # ruff: ignore[too-many-statements-in-try-clause]
        # Compose the full cell system
        cell = compose_cell_system(
            coordinate=coordinate,
            geometry=geometry,
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=param_budget,
            task=task,
        )
        system = cell.system
        loss_fn = getattr(task, "compute_loss", None)
        from computronium.ontology.geometry import is_sequence_geometry

        sequence = is_sequence_geometry(system.geometry)

        # Create a dummy input batch (batch_size=2 for batch norm etc.)
        # Prefer real batch from task if available to get correct dtype
        batch_size = 2
        if task is not None and hasattr(task, "get_batch"):
            try:
                x, y = task.get_batch("train", batch_size=batch_size)
                # Ensure batch size matches (task might return different size)
                if not sequence and x.shape[0] != batch_size:
                    x = x[:batch_size]
                    y = y[:batch_size]
            except Exception:
                # Fallback to synthetic batch
                x, y = _synthetic_batch(batch_size, input_shape, output_dim)
        else:
            x, y = _synthetic_batch(batch_size, input_shape, output_dim)

        # A label-channel credit reads its target from the input's last
        # ``label_dim`` features. The training seam appends them
        # (``LabelChannelSystem.train_step``); the dry run bypasses that seam,
        # so it must append the same channel or the geometry is built for a
        # widened input and reads a narrow one (TODO118 P3).
        label_dim = int(getattr(system, "label_dim", 0) or 0)
        if label_dim:
            x = label_augmented(x, y, label_dim)

        # A sequence geometry reads (time, batch, input) and a sequence target
        # (time, batch); a synthetic 2-D batch would be flattened by the
        # geometry's non-sequence path and fail on a width the recurrence
        # never declared.
        if sequence and x.dim() != 3:
            time_steps = 3
            flat = 1
            for extent in input_shape:
                flat *= extent
            x = torch.randn(
                time_steps, batch_size, flat, device=x.device, dtype=x.dtype
            )
            y = torch.randint(0, output_dim, (time_steps, batch_size))

        # Move to CPU (dry-run runs on CPU)
        system = system.to("cpu")  # type: ignore[attr-defined]
        x = x.to("cpu")
        y = y.to("cpu")

        credit = system.credit
        requires_autograd = getattr(credit, "requires_autograd", False)

        # Run forward pass and settle with/without autograd
        grad_ctx = torch.enable_grad() if requires_autograd else torch.no_grad()
        with grad_ctx:
            initial_activations = forward_pass(system.substrate, system.geometry, x)

            states = {}
            for phase in credit.phases:
                state = SystemState(x=x, y=y)
                state.activations = initial_activations
                target = y if phase is Phase.NUDGED else None
                settled = system.dynamics.settle(
                    state, system.geometry, system.substrate, target=target
                )

                # Compute loss for nudged phase
                if phase is Phase.NUDGED:
                    loss_tensor, _ = _task_loss_tensor(
                        settled, y, loss_fn, sequence=sequence
                    )
                    set_state_field(settled, "loss", loss_tensor)

                states[phase] = settled

            # Try to compute pseudo-gradients - this is where failures occur
            output_state = states.get(Phase.NUDGED) or states.get(Phase.FREE)
            if output_state is None:
                return False, "no settled states available"
            loss = output_state.loss
            if loss is None:
                loss, _ = _task_loss_tensor(output_state, y, loss_fn, sequence=sequence)

            pseudo_grads = credit.compute_pseudo_gradient(states, loss, system.geometry)

            weight_names = _learnable_weight_names(system.geometry.params)
            if len(pseudo_grads) != len(weight_names):
                return (
                    False,
                    f"pseudo_gradient count mismatch: got {len(pseudo_grads)}, expected {len(weight_names)}",
                )

            # Check for all-zero gradients (no-op). A Monte Carlo estimator
            # can draw exactly zero without the law being a no-op, so its
            # declaration exempts it from this check (TODO118 P3).
            if not stochastic_credit(credit_name) and all(
                g.abs().max() == 0 for g in pseudo_grads
            ):
                return False, "all-zero pseudo-gradients (no-op)"

        return True, "ok"  # ruff: ignore[try-consider-else]

    except RuntimeError as e:
        msg = str(e)
        if "all-zero pseudo-gradient" in msg or "layered FA contract" in msg:
            return False, f"RandomProjectionsCredit: {msg}"
        if "no gradient reached" in msg:
            return False, f"GradientCredit: {msg}"
        return False, f"RuntimeError: {msg}"
    except Exception as e:
        return False, f"Exception: {type(e).__name__}: {e}"


def _estimate_spatial_lattice_params(
    lattice_dims: tuple[int, int, int],
    hidden_dims: tuple[int, ...],
    input_dim: int,
    output_dim: int,
) -> int:
    d, h, w = lattice_dims
    num_sites = d * h * w
    first_hidden = hidden_dims[0] if hidden_dims else output_dim
    input_proj_params = input_dim * num_sites * first_hidden
    site_weight_params = 0
    site_bias_params = 0
    prev_hidden = first_hidden
    for hidden in hidden_dims:
        site_weight_params += num_sites * hidden * prev_hidden
        site_bias_params += num_sites * hidden
        prev_hidden = hidden
    output_proj_params = num_sites * prev_hidden * output_dim
    return (
        input_proj_params + site_weight_params + site_bias_params + output_proj_params
    )


def _constrain_spatial_lattice_dims(
    lattice_dims: tuple[int, int, int],
    hidden_dims: tuple[int, ...],
    input_dim: int,
    output_dim: int,
    param_budget: int,
) -> tuple[int, int, int]:
    estimated = _estimate_spatial_lattice_params(
        lattice_dims, hidden_dims, input_dim, output_dim
    )
    if estimated <= param_budget:
        return lattice_dims
    d, h, w = lattice_dims
    for new_d in range(max(1, d), 0, -1):
        for new_h in range(max(1, h), 0, -1):
            for new_w in range(max(1, w), 0, -1):
                new_dims = (new_d, new_h, new_w)
                new_estimated = _estimate_spatial_lattice_params(
                    new_dims, hidden_dims, input_dim, output_dim
                )
                if new_estimated <= param_budget:
                    return new_dims
    return (1, 1, 1)


def _fit_depth(dims: tuple[int, ...], depth: int, fallback: int) -> tuple[int, ...]:
    """Widen or narrow a derived width tuple to exactly ``depth`` entries."""
    if not dims:
        return (fallback,) * depth
    if len(dims) == depth:
        return dims
    if len(dims) > depth:
        return dims[:depth]
    return dims + (dims[-1],) * (depth - len(dims))


def geometry_param_count(config: GeometryConfig) -> int:
    """Learnable parameters a geometry config actually builds.

    The ground truth, not an estimate: a ceiling enforced against an estimator
    is only as trustworthy as the estimator, and the estimator is the thing that
    has already been wrong (a conv cell sized from its channel counts alone
    ignores the spatial extent of its input).
    """
    from computronium.ontology.geometry import geometry_from_config

    return sum(p.numel() for p in geometry_from_config(config).params.values())


def _fit_geometry(
    mapping: Mapping[str, object],
    *,
    topology: str,
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int,
) -> GeometryConfig:
    """The largest derived sizing whose built geometry fits ``param_budget``.

    Derived sizing is a search over the ceiling itself, and the acceptance test
    is the built module's parameter count. With no ceiling in force this is a
    plain build, so an unconstrained run keeps the measured regime. An explicit
    width is a request, not an exemption: when the built cell still overruns,
    the width is searched down to the largest value that fits. A layered tile
    has a second width to search (its input compression); it is searched by the
    same built count, because its square projection is the floor.

    """
    if topology == "tile" and param_budget > 0 and "input_compression" not in mapping:
        return _fit_tile_compression(
            mapping,
            topology=topology,
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=param_budget,
        )
    if (
        topology == "conv"
        and param_budget > 0
        and mapping.get("conv_channels") is not None
    ):
        return _fit_conv_channels(
            mapping,
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=param_budget,
        )

    def build(budget: int) -> GeometryConfig:
        return build_geometry_config(
            dict(mapping),
            topology=topology,
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=budget,
        )

    if param_budget <= 0:
        return build(0)
    if isinstance(mapping.get("hidden_dim"), int | float):
        smallest = build_geometry_config(
            {**mapping, "hidden_dim": _min_explicit_width(mapping, topology)},
            topology=topology,
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=param_budget,
        )
        return _fit_explicit_width(
            mapping,
            topology=topology,
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=param_budget,
            fallback=smallest,
        )
    lo, hi, best = 1, param_budget, None
    smallest = build(lo)
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = build(mid)
        if geometry_param_count(candidate) <= param_budget:
            best = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    fitted = best or smallest
    if geometry_param_count(fitted) <= param_budget:
        return fitted
    return _fit_explicit_width(
        mapping,
        topology=topology,
        input_shape=input_shape,
        output_dim=output_dim,
        param_budget=param_budget,
        fallback=fitted,
    )


def _fit_tile_compression(
    mapping: Mapping[str, object],
    *,
    topology: str,
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int,
) -> GeometryConfig:
    """The widest layered-tile input compression whose built cell fits.

    The built count is the authority: a layered tile's contract is the whole
    cell, and its hidden fan-in is ``tiles_per_layer^2``, so an estimate that
    charges one factor of the tiles understates it. The search is over the
    compression width only; the tile layout stays at the derived 8/2.
    """
    input_dim = math.prod(input_shape)

    def build(compression: int) -> GeometryConfig:
        return build_geometry_config(
            {**dict(mapping), "input_compression": compression},
            topology=topology,
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=param_budget,
        )

    lo, hi, best = 1, input_dim, None
    smallest = build(lo)
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = build(mid)
        if geometry_param_count(candidate) <= param_budget:
            best = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    return best or smallest


def _fit_conv_channels(
    mapping: Mapping[str, object],
    *,
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int,
) -> GeometryConfig:
    """The widest scaled conv channel ladder whose built cell fits.

    Conv's width is its channel ladder, not ``hidden_dim``. An explicit ladder
    is the request; when it overruns the ceiling the same ladder is scaled down
    by one common percentage, so its shape and layer count survive the fit.
    """
    raw = mapping["conv_channels"]
    requested = (
        tuple(int(channel) for channel in raw)
        if isinstance(raw, list | tuple)
        else (int(str(raw)),)
    )

    def build(pct: int) -> GeometryConfig:
        channels = tuple(max(1, channel * pct // 1000) for channel in requested)
        return build_geometry_config(
            {**dict(mapping), "conv_channels": channels},
            topology="conv",
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=param_budget,
        )

    requested_cell = build(1000)
    if geometry_param_count(requested_cell) <= param_budget:
        return requested_cell
    lo, hi, best = 1, 999, None
    smallest = build(lo)
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = build(mid)
        if geometry_param_count(candidate) <= param_budget:
            best = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    return best or smallest


def _min_explicit_width(mapping: Mapping[str, object], topology: str) -> int:
    """The smallest valid explicit width for this topology."""
    if topology in {"attention", "causal_transformer"}:
        num_heads = mapping.get("num_heads", 1)
        heads = max(1, int(num_heads)) if isinstance(num_heads, int | float) else 1
        head_dim = mapping.get("head_dim")
        if isinstance(head_dim, int | float) and head_dim > 0:
            return max(1, heads * int(head_dim))
        return heads
    return 1


def _explicit_candidate(
    mapping: Mapping[str, object],
    *,
    topology: str,
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int,
    value: int,
) -> tuple[GeometryConfig, int] | None:
    try:
        candidate = build_geometry_config(
            {**mapping, "hidden_dim": value},
            topology=topology,
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=param_budget,
        )
        return candidate, geometry_param_count(candidate)
    except ValueError, RuntimeError:
        return None


def _fit_explicit_width(
    mapping: Mapping[str, object],
    *,
    topology: str,
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int,
    fallback: GeometryConfig,
) -> GeometryConfig:
    """The largest explicit ``hidden_dim`` whose built geometry fits the budget.

    An exponential search starts at the smallest valid width, so the raw huge
    width is never built. A candidate is built for ground-truth counting, but
    only at widths near the fit.
    """
    width = mapping.get("hidden_dim")
    if not isinstance(width, int | float):
        return fallback
    max_width = max(1, int(width))
    min_width = _min_explicit_width(mapping, topology)
    if min_width > max_width:
        return fallback
    best: GeometryConfig | None = None
    low = 0
    high = min_width
    while high <= max_width:
        outcome = _explicit_candidate(
            mapping,
            topology=topology,
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=param_budget,
            value=high,
        )
        if outcome is None or outcome[1] > param_budget:
            break
        best = outcome[0]
        low = high
        if high == max_width:
            return best
        high = min(max_width, max(high + 1, high * 2))
    if high > max_width:
        return best or fallback
    left, right = low + 1, high - 1
    while left <= right:
        mid = (left + right) // 2
        outcome = _explicit_candidate(
            mapping,
            topology=topology,
            input_shape=input_shape,
            output_dim=output_dim,
            param_budget=param_budget,
            value=mid,
        )
        if outcome is None or outcome[1] > param_budget:
            right = mid - 1
            continue
        best = outcome[0]
        left = mid + 1
    return best or fallback


def build_geometry_config(
    geometry: dict[str, object],
    *,
    topology: str,
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int = 0,
) -> GeometryConfig:
    """Build a ``GeometryConfig`` for one topology from a geometry mapping.

    Args:
        geometry: Topology parameters for ``topology``.
        topology: The structural geometry axis' primitive. It is an argument,
            not a key: reading it out of the mapping defaulted every topology
            to ``feedforward``, so every non-feedforward cell was compiled as
            an MLP and then rejected for carrying keys an MLP has no use for.
        input_shape: The task's own input shape, channels first.
        output_dim: Class count, from the task.
        param_budget: Parameter ceiling for derived sizing; 0 disables it.
    """
    from computronium.experiment.kernel._geometry_builders import (
        build_geometry_config_dispatch,
    )

    return build_geometry_config_dispatch(
        topology=topology,
        input_shape=input_shape,
        output_dim=output_dim,
        param_budget=param_budget,
        geometry=geometry,
    )


def _build_substrate_config(
    substrate_name: str, dynamics: str, params: Mapping[str, object] | None = None
):
    """Build substrate config from the cell's swept substrate values."""
    from computronium.experiment.schema.axis import get_axis_spec
    from computronium.ontology.substrate._substrate import SubstrateConfig

    name_lower = substrate_name.lower()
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

    axis_spec = get_axis_spec(StructuralAxis.SUBSTRATE, substrate_name)
    accepted = set(axis_spec.accepted_params) if axis_spec is not None else set()
    kwargs = {key: value for key, value in (params or {}).items() if key in accepted}
    if dynamics in {"diffusion", "spike_integration", "pc_alm"}:
        # Force noise_level for stochastic dynamics — override any 0.0 default
        kwargs["noise_level"] = kwargs.get("noise_level", 0.05) or 0.05
    return factory(**kwargs)


@dataclass(frozen=True, slots=True)
class ComposedCell:
    """A composed cell: the system, the declaration it was built from, and the
    hyperparameters it was actually given (R6).

    The declaration is kept because the runtime module does not name its own
    topology, so "which cell was this?" is otherwise unanswerable from a
    composed system.  ``param_count`` is the measured size of the composed
    system, so a declared parameter ceiling can be checked against the thing it
    was declared for.
    """

    system: System
    config: Any
    params: Mapping[str, Any]
    param_count: int


def _geometry_mapping(
    active: ActiveSpace,
    geometry: Mapping[str, object],
    topology: str,
    swept: Mapping[str, Any],
) -> dict[str, object]:
    """Merge the cell's *swept* geometry values under the composer's key names.

    Only swept values are injected.  A resolved-but-unswept value is a prior or
    a config default, and injecting it would be a hidden default answering a
    sizing question the parameter ceiling owns: ``build_geometry_config``
    treats an explicit ``hidden_dim``/``depth`` as a request to skip derived
    sizing, so a prior of 64 would silently defeat a 10 000-parameter ceiling.

    The values come from ``ActiveSpace.for_axis`` — the same predicate that
    decides, in the search space, which swept values a cell may carry — so a
    value the space carries is exactly one composition reads. Geometry
    hyperparameters are named for the keys the normalizer reads, so no
    translation is applied.

    Also includes structural geometry params from ``swept`` that are in
    ``accepted_params`` but not harvested as searchable hyperparameters
    (e.g., patch_size for causal_transformer vision mode).
    """
    from computronium.experiment.schema.geometry_keys import allowed_geometry_keys

    accepted = allowed_geometry_keys(topology)
    harvested = {
        name: value
        for name, value in active.for_axis(StructuralAxis.GEOMETRY, topology).items()
        if f"geometry.{name}" in swept
    }
    # Also include structural params from swept that are accepted but not harvested
    structural = {
        name.removeprefix("geometry."): value
        for name, value in swept.items()
        if name.startswith("geometry.") and name.removeprefix("geometry.") in accepted
    }
    # Harvested takes precedence (searched values override structural)
    merged = {**structural, **harvested, **geometry}
    return merged


def _axis_factory(config_cls: Any, primitive: str) -> Any:
    """Resolve an axis name to its config factory through the ontology surface."""
    factory = getattr(config_cls, primitive, None)
    if not callable(factory):
        msg = f"Unknown cell axis: {primitive!r} is not a config factory"
        raise ProposalComposeError(msg)
    return factory


def _typed_kwargs(factory: Any, values: Mapping[str, Any]) -> dict[str, Any]:
    """Coerce declared scalars to their annotation: a box stores floats.

    ``Box.params`` holds floats, so a boolean or integer knob arrives as
    ``1.0`` and the config constructor raises ``'float' object cannot be
    interpreted as an integer`` (measured 2026-12-07: ``credit.train_biases``
    died in the worker, not at the declaration). The factory's own signature
    is the single declaration, so a knob is cast once, here.
    """
    from typing import get_type_hints

    hints = get_type_hints(factory)
    typed = dict(values)
    for name, value in typed.items():
        annotation = hints.get(name)
        if annotation is bool:
            typed[name] = bool(float(value))
        elif annotation is int:
            typed[name] = round(float(value))
    return typed


def _extract_graph_edge_index(task: Any) -> list[list[int]] | None:
    """Extract edge_index from a graph task if available."""
    # GraphTask (node classification) has _data.edge_index
    if hasattr(task, "_data") and hasattr(task._data, "edge_index"):
        return task._data.edge_index.tolist()
    # GraphClassificationTask uses TUDataset - use first graph's edge_index as representative
    if hasattr(task, "_train_loader") and task._train_loader is not None:
        try:
            batch = next(iter(task._train_loader))
            if hasattr(batch, "edge_index"):
                return batch.edge_index.tolist()
        except StopIteration, AttributeError:
            pass
    return None


def _make_hashable(value: Any) -> Any:
    """Recursively convert lists and dicts to hashable tuples."""
    if isinstance(value, list):
        return tuple(_make_hashable(v) for v in value)
    if isinstance(value, dict):
        return tuple(sorted((k, _make_hashable(v)) for k, v in value.items()))
    return value


def _restore_mutable(value: Any) -> Any:
    """Recursively convert tuples back to lists for validation."""
    if isinstance(value, tuple):
        return [_restore_mutable(v) for v in value]
    return value


def _build_cache_key(
    coordinate: Coordinate,
    geometry: Mapping[str, object],
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int,
) -> tuple:
    """Build a hashable cache key from compose_configs arguments."""
    coord_params = tuple(
        sorted((k, _make_hashable(v)) for k, v in coordinate.params.items())
    )
    geometry_explicit = tuple(
        sorted((k, _make_hashable(v)) for k, v in geometry.items())
    )
    return (
        coordinate.substrate,
        coordinate.geometry,
        coordinate.dynamics,
        coordinate.plasticity,
        coordinate.credit,
        coordinate.update,
        coord_params,
        geometry_explicit,
        input_shape,
        output_dim,
        param_budget,
    )


def derived_params(coordinate: Coordinate) -> dict[str, str]:
    """The knobs composition derives, as ``target -> source`` qualified keys.

    The conditions live in :data:`DERIVED_PARAMS`, so rung 0 and composition
    cannot disagree about what a box derived. A target the box names itself is
    not derived: the box is the declaration.
    """
    derived: dict[str, str] = {}
    for primitive, rows in DERIVED_PARAMS.items():
        axis, _, name = primitive.partition(".")
        if getattr(coordinate, axis) != name:
            continue
        for target, source in rows:
            if target not in coordinate.params:
                derived[target] = source
    return derived


@lru_cache(maxsize=10000)
def _compose_configs_cached(  # ruff: ignore[too-many-locals]
    substrate: str,
    geometry: str,
    dynamics: str,
    plasticity: str,
    credit: str,
    update: str,
    coord_params: tuple[tuple[str, Any], ...],
    geometry_explicit: tuple[tuple[str, Any], ...],
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int,
) -> Any:
    """Cached inner implementation of compose_configs.

    Uses flat tuple arguments for the LRU cache (more efficient than dataclass).
    """
    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.ontology.system import SystemConfig

    coordinate = Coordinate(
        substrate=substrate,
        geometry=geometry,
        dynamics=dynamics,
        plasticity=plasticity,
        credit=credit,
        update=update,
        # The cache key is a serialized form, not an identity: a structural
        # value (``geometry.edge_index``) must come back as the list the
        # builder validates, or the graph topology is refused at every box.
        params={key: _restore_mutable(value) for key, value in coord_params},
    )
    geometry_dict = {k: _restore_mutable(v) for k, v in geometry_explicit}
    # A family base box carries geometry keys (``input_hw``, ``in_channels``)
    # that the selected topology's builder does not read: filter by the one
    # table of allowed keys instead of passing them to the builder. Found by
    # the primitive health sweep (TODO118 P1).
    allowed = allowed_geometry_keys(geometry)
    geometry_dict = {
        key: value for key, value in geometry_dict.items() if key in allowed
    }

    active = harvest_schema().active(coordinate)
    substrate_name = coordinate.substrate
    dynamics_name = coordinate.dynamics

    ccfg = _build_credit_config(active, coordinate, output_dim)
    label_dim = ccfg.label_dim if ccfg.label_channel else 0
    gcfg = _build_geometry_config_from_active(
        active,
        geometry_dict,
        coordinate,
        augmented_input_shape(input_shape, label_dim),
        output_dim,
        param_budget,
    )
    if label_dim and ccfg.stream_norm:
        # The credit recomputes a stream-normalized prefix, so the geometry
        # must normalize the stream it *is*: otherwise the head is trained on
        # unit-scale features and applied to unbounded ones (G20 — free CE
        # 223 -> 1121 over 10 epochs while accuracy stalled at 0.52).
        gcfg = replace(gcfg, stream_norm=True)
    if ccfg.requires_sequence:
        # The credit reads x (time, batch, input), so the geometry owns the
        # time axis; validate refuses a topology that cannot unroll it
        # (TODO93 §19, the temporal axis). The unroll contract is one hidden
        # Linear plus a readout plus the recurrent weight, so the depth is a
        # consequence of the credit's declaration, not a second case table:
        # a deeper geometry would compose and then refuse at the first step.
        gcfg = replace(gcfg, sequence=True, hidden_dims=gcfg.hidden_dims[:1])

    dcfg = _build_dynamics_config(active, dynamics_name, coordinate)
    derived = derived_params(coordinate)
    if derived:
        # A derived knob has one declaration: the source axis owns it, and the
        # target config takes the same value. PC-ALM's dual scale is the first
        # (`credit.beta` from `dynamics.beta`); a box that names both must
        # name them equal (`SystemConfig.validate`).
        built = {
            "geometry": gcfg,
            "dynamics": dcfg,
            "credit": ccfg,
        }
        for target, source in derived.items():
            target_axis, target_name = target.split(".", 1)
            source_axis, source_name = source.split(".", 1)
            value = getattr(built[source_axis], source_name)
            built[target_axis] = replace(built[target_axis], **{target_name: value})
        gcfg, dcfg, ccfg = built["geometry"], built["dynamics"], built["credit"]
    ucfg = _build_update_config(active, coordinate)
    substrate_config = _build_substrate_config(
        substrate_name,
        dynamics_name,
        active.for_axis(StructuralAxis.SUBSTRATE, substrate_name),
    )
    mcfg = _build_plasticity_config(active, coordinate)

    config = SystemConfig(
        substrate=substrate_config,
        geometry=gcfg,
        dynamics=dcfg,
        credit=ccfg,
        update=ucfg,
        plasticity=mcfg,
    )
    config.validate()
    return config


def _build_geometry_config_from_active(
    active: Any,
    geometry_dict: dict[str, Any],
    coordinate: Coordinate,
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int,
) -> Any:
    """Build geometry config from active space."""
    return _fit_geometry(
        _geometry_mapping(
            active, geometry_dict, coordinate.geometry, coordinate.params
        ),
        topology=coordinate.geometry,
        input_shape=input_shape,
        output_dim=output_dim,
        param_budget=param_budget,
    )


def _build_dynamics_config(
    active: Any, dynamics_name: str, coordinate: Coordinate
) -> Any:
    """Build dynamics config from active space."""
    d_factory = _axis_factory(StateDynamicsConfig, dynamics_name)
    dynamics_step_size = active.values.get("dynamics.step_size", SETTLE_STEP_DEFAULT)
    if "dynamics.step_size" not in coordinate.params:
        dynamics_step_size = apply_dynamics_step_size(dynamics_step_size, dynamics_name)
    return d_factory(**{
        **_typed_kwargs(
            d_factory, active.for_axis(StructuralAxis.DYNAMICS, dynamics_name)
        ),
        "step_size": dynamics_step_size,
    })


def _build_credit_config(active: Any, coordinate: Coordinate, output_dim: int) -> Any:
    """Build credit config from active space.

    A credit that declares a ``label_channel`` reads its target from the last
    ``label_dim`` input features, so the channel width is the task's class
    count — a fixed 10 would mis-slice a three-class task.
    """
    from computronium.ontology.credit import CreditAssignmentConfig

    c_factory = _axis_factory(CreditAssignmentConfig, coordinate.credit)
    config = c_factory(
        **_typed_kwargs(
            c_factory, active.for_axis(StructuralAxis.CREDIT, coordinate.credit)
        )
    )
    if not config.label_channel:
        return config
    return replace(config, label_dim=int(output_dim))


def _build_update_config(active: Any, coordinate: Coordinate) -> Any:
    """Build update config from active space."""
    from computronium.ontology.update import ParameterUpdateConfig

    u_factory = _axis_factory(ParameterUpdateConfig, coordinate.update)
    return u_factory(
        **_typed_kwargs(
            u_factory, active.for_axis(StructuralAxis.UPDATE, coordinate.update)
        )
    )


def _build_plasticity_config(active: Any, coordinate: Coordinate) -> Any:
    """Build plasticity config from active space."""
    from computronium.state.transitions import PlasticityConfig

    m_factory = _axis_factory(PlasticityConfig, coordinate.plasticity)
    return m_factory(
        **_typed_kwargs(
            m_factory, active.for_axis(StructuralAxis.PLASTICITY, coordinate.plasticity)
        )
    )


def compose_configs(  # ruff: ignore[too-many-locals]
    *,
    coordinate: Coordinate,
    geometry: Mapping[str, object],
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int = 0,
    task: Any | None = None,
) -> Any:
    """Compose and validate the configs of one cell, building no ``System``.

    What each primitive can accept is decided by availability predicates in
    ``AXES``, evaluated against ``coordinate`` — not by inspecting factories and
    not by branching on pairs of axis names. Adding a coupling between two axes
    is a spec row. Cross-axis legality is ``SystemConfig.validate``, so this is
    also the cheap way to ask *whether a cell can exist* before spending a
    training run on it.

    Uses an LRU cache (maxsize=10000) keyed by (coordinate, geometry, input_shape,
    output_dim, param_budget) to avoid re-composing the same cell across seeds/rounds.

    Args:
        coordinate: The six-axis selection and its hyperparameter overrides.
        geometry: Topology parameters; harvested geometry values fill the gaps.
        input_shape: The task's own input shape, channels first.
        output_dim: Class count, derived from the task.
        param_budget: Parameter ceiling for derived sizing; 0 disables it.
        task: Optional task instance for extracting task-specific geometry data
            (e.g., edge_index for graph tasks).

    Returns:
        The validated ``SystemConfig`` for the cell.

    Raises:
        ProposalComposeError: A primitive, or one of its parameters, has no
            place in this cell.
        ValueError: ``SystemConfig.validate`` rejected the combination.
    """
    # Auto-extract graph edge_index from task if not provided in geometry
    geometry_dict = dict(geometry)
    if (
        coordinate.geometry == "graph"
        and "edge_index" not in geometry_dict
        and task is not None
    ):
        edge_index = _extract_graph_edge_index(task)
        if edge_index is not None:
            geometry_dict["edge_index"] = edge_index

    cache_key = _build_cache_key(
        coordinate, geometry_dict, input_shape, output_dim, param_budget
    )
    return _compose_configs_cached(*cache_key)


def compose_cell_system(
    *,
    coordinate: Coordinate,
    geometry: Mapping[str, object],
    input_shape: tuple[int, ...],
    output_dim: int,
    param_budget: int = 0,
    task: Any | None = None,
) -> ComposedCell:
    """Compose a full grid cell and build its ``System``.

    Args:
        coordinate: The six-axis selection and its hyperparameter overrides.
        geometry: Topology parameters; harvested geometry values fill the gaps.
        input_shape: The task's own input shape, channels first.
        output_dim: Class count, derived from the task.
        param_budget: Parameter ceiling for derived sizing; 0 disables it.
        task: Optional task instance for extracting task-specific geometry data
            (e.g., edge_index for graph tasks).

    Returns:
        ComposedCell carrying the system, its validated declaration, and the
        effective hyperparameter values.
    """
    config = compose_configs(
        coordinate=coordinate,
        geometry=geometry,
        input_shape=input_shape,
        output_dim=output_dim,
        param_budget=param_budget,
        task=task,
    )
    active = harvest_schema().active(coordinate)
    # The task owns what this cell optimizes: hand its declared loss to the
    # system, whose train_step threads it into every loss site in the pipeline.
    loss_fn = getattr(task, "compute_loss", None)
    # Use joint system (6-D) when plasticity is not null, otherwise 5-D system
    if coordinate.plasticity != "null":
        system = compose_joint_system_from_configs(
            config.substrate,
            config.geometry,
            config.dynamics,
            config.plasticity,
            config.credit,
            config.update,
            validate=True,
            loss_fn=loss_fn,
        )
    else:
        system = compose_system_from_configs(
            config.substrate,
            config.geometry,
            config.dynamics,
            config.credit,
            config.update,
            loss_fn=loss_fn,
        )
    label_dim = config.credit.label_dim if config.credit.label_channel else 0
    if label_dim:
        system = LabelChannelSystem(system, output_dim=output_dim, label_dim=label_dim)
    return ComposedCell(
        system=system,  # type: ignore[arg-type]
        config=config,
        param_count=param_count(system),  # type: ignore[arg-type]
        params=_effective_params(
            active,
            config.geometry,
            config.dynamics,
            config.credit,
            config.update,
        ),
    )


def _effective_params(
    active: ActiveSpace, gcfg: GeometryConfig, *configs: Any
) -> dict[str, Any]:
    """Record what each composed config actually holds, keyed ``axis.name``.

    Names are per-axis (``dynamics.step_size`` vs ``update.step_size``), so each
    axis records the value its own config actually holds under its own name.
    """
    by_axis = {
        StructuralAxis.GEOMETRY: gcfg,
        StructuralAxis.DYNAMICS: configs[0],
        StructuralAxis.CREDIT: configs[1],
        StructuralAxis.UPDATE: configs[2],
    }
    effective: dict[str, Any] = {}
    for axis, config in by_axis.items():
        for spec in active.by_axis_specs_for(axis):
            effective[f"{axis.value}.{spec.name}"] = getattr(
                config, spec.name, active.values[f"{axis.value}.{spec.name}"]
            )
    return effective
