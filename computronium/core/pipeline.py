"""Family-neutral training pipeline: the single canonical train-step loop.

Every composed system generation (5-D ``_ComposedSystem``, 6-D
``_JointSystem``, adapted legacy models) delegates here. The loop settles
exactly the phases the credit rule declares (``credit.phases``), enables
autograd through settling only when the rule declares ``requires_autograd``,
and returns a parity-guaranteed metrics schema.

If a system has a ``_kernel_backend`` attached, the kernel backend's
``train_step`` method is used for accelerated execution.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, TypeIs

import torch
from torch import Tensor

from computronium.core.losses import accuracy_tensor, compute_loss, fold_time
from computronium.ontology import (
    Geometry,
    ParameterUpdate,
    Phase,
    StateDynamics,
    Substrate,
    SystemState,
)
from computronium.ontology._utils import _align_target_rows, pool_context_of
from computronium.ontology.dynamics import (
    SettableState,
    set_state_field,
    state_energy,
)
from computronium.ontology.geometry import is_sequence_geometry
from computronium.state import CompositeState

if TYPE_CHECKING:
    from collections.abc import Mapping

    from computronium.ontology import CreditAssignment
    from computronium.state.composite import ActivityValue

type LossFn = Callable[[Tensor, Tensor], Tensor]

type PhaseStates = Mapping[Phase, SettableState]


class _Plasticity(Protocol):
    """The optional P-axis hook: ψ steps once per episode, then modulates."""

    psi_phase: str | None

    def step(
        self, psi: dict[str, Tensor], z: CompositeState, context: object
    ) -> dict[str, Tensor]: ...

    def modulate(
        self, activations: list[Tensor] | Tensor | None, psi: dict[str, Tensor]
    ) -> list[Tensor] | Tensor | None: ...


class _BiasGradientSource(Protocol):
    """The optional bias-gradient hook on a credit rule."""

    def compute_bias_pseudo_gradients(
        self, states: PhaseStates, loss: Tensor | None, geometry: Geometry
    ) -> dict[str, Tensor]: ...


class _FreePassOwner(Protocol):
    """The optional free-pass hook: a rule that computes its own FREE phase.

    A store-all ``forward_pass`` plus settle materializes an activation set
    the rule never reads; such a rule returns the activations its own phase
    consumes and the pipeline skips both (TODO93 T6b: the hybrid's composed
    path was 1.98× the checkpointed arm's for a set it discards).
    """

    def free_activations(
        self, substrate: Substrate, geometry: Geometry, x: Tensor
    ) -> list[Tensor] | Tensor: ...


def _is_plasticity(candidate: object) -> TypeIs[_Plasticity]:
    return callable(getattr(candidate, "step", None))


def _is_bias_gradient_source(candidate: object) -> TypeIs[_BiasGradientSource]:
    return callable(getattr(candidate, "compute_bias_pseudo_gradients", None))


def _is_free_pass_owner(candidate: object) -> TypeIs[_FreePassOwner]:
    return callable(getattr(candidate, "free_activations", None))


__all__ = [
    "METRIC_SCHEMA",
    "apply_autograd_update",
    "forward_pass",
    "phase_states",
    "run_forward",
    "run_train_step",
    "run_train_step_tensor",
    "task_loss",
]

# imp-46: closed metric schema of ``run_train_step``. Claim-grade keys are the
# post-update target-free ``free_*`` reads; output-phase diagnostics carry the
# ``nudged_fit_accuracy`` name. A bare ``accuracy`` key must never reappear.
METRIC_SCHEMA: frozenset[str] = frozenset({
    "loss",
    "energy",
    "nudged_fit_accuracy",
    "free_loss",
    "free_energy",
    "free_accuracy",
})
# Graph-classification kwargs a graph geometry consumes; every other geometry
# must never see them (FeedforwardGeometry.forward has no such parameters).
_GRAPH_KWARGS: frozenset[str] = frozenset({"edge_index", "batch"})


def _graph_kwargs_for(
    geometry: Geometry, kwargs: dict[str, object]
) -> dict[str, object]:
    """Keep the graph kwargs a geometry declares it consumes (G2)."""
    if not (frozenset(kwargs) & _GRAPH_KWARGS):
        return kwargs
    if getattr(geometry, "accepts_graph_kwargs", False):
        return kwargs
    return {k: v for k, v in kwargs.items() if k not in _GRAPH_KWARGS}


def phase_states(
    *, free: SystemState | None = None, nudged: SystemState | None = None
) -> dict[Phase, SystemState]:
    """Build the phase-keyed state mapping consumed by credit rules."""
    states: dict[Phase, SystemState] = {}
    if free is not None:
        states[Phase.FREE] = free
    if nudged is not None:
        states[Phase.NUDGED] = nudged
    return states


def forward_pass(
    substrate: Substrate, geometry: Geometry, x: Tensor, *args, **kwargs
) -> list[Tensor] | Tensor | None:
    """Substrate+geometry forward with state-noise injection."""
    acts = geometry.forward(x, substrate, *args, **_graph_kwargs_for(geometry, kwargs))
    if acts is not None:
        acts = substrate.inject_state_noise(acts)
    return acts


def _owned_free_state(
    substrate: Substrate,
    geometry: Geometry,
    credit: CreditAssignment,
    x: Tensor,
    y: Tensor,
) -> SettableState | None:
    """The credit's own FREE-phase state, or ``None`` when the pipeline settles.

    The rule's own autograd context governs its pass; the pipeline only injects
    the substrate's state noise, the same contract as ``forward_pass``.
    """
    if not _is_free_pass_owner(credit):
        return None
    state = SystemState(x=x, y=y)
    acts = credit.free_activations(substrate, geometry, x)
    state.activations = (
        [substrate.inject_state_noise(act) for act in acts]
        if isinstance(acts, list)
        else substrate.inject_state_noise(acts)
    )
    return state


def task_loss(
    state: SettableState,
    y: Tensor,
    loss_fn: LossFn | None = None,
    *,
    sequence: bool = False,
) -> Tensor:
    """Loss on the state's output activations, through the task's own ``loss_fn``.

    ``loss_fn`` is the task's declared loss (``DomainTask.compute_loss``): the
    one source for what this cell optimizes. Without it the fallback is
    cross-entropy, which is only correct for classification — a regression
    task's float targets are not class indices and must arrive with their loss.

    ``sequence`` declares a time-major head ``(time, batch, classes)`` whose
    targets are ``(time, batch)``: every step is supervised, so the loss folds
    the time axis into rows (a sequence geometry's contract, TODO93 §19).

    Writes accuracy into ``state.metrics`` (pre-aggregated float contract).
    """
    acts = state.activations
    if acts is None:
        return torch.tensor(0.0, device=y.device)
    logits = acts[-1] if isinstance(acts, list) else acts
    if sequence:
        logits, y = fold_time(logits, y)
    y = _align_target_rows(logits, y)
    loss = compute_loss(loss_fn, logits, y)
    with torch.no_grad():
        acc = accuracy_tensor(logits, y).item()
    set_state_field(state, "metrics", {**(state.metrics or {}), "accuracy": acc})
    return loss


def _task_loss_tensor(
    state: SettableState,
    y: Tensor,
    loss_fn: LossFn | None = None,
    *,
    sequence: bool = False,
) -> tuple[Tensor, Tensor]:
    """Loss on the state's output activations (tensor-returning variant).

    Returns (loss, accuracy_tensor) where accuracy_tensor is a scalar tensor.
    Writes accuracy tensor into ``state.metrics`` for downstream use; the
    ``sequence`` flag is ``task_loss``'s time-axis fold.
    """
    acts = state.activations
    if acts is None:
        zero = torch.tensor(0.0, device=y.device)
        return zero, zero
    logits = acts[-1] if isinstance(acts, list) else acts
    if sequence:
        logits, y = fold_time(logits, y)
    y = _align_target_rows(logits, y)
    loss = compute_loss(loss_fn, logits, y)
    with torch.no_grad():
        acc = accuracy_tensor(logits, y)
    set_state_field(state, "metrics", {**(state.metrics or {}), "accuracy": acc})
    return loss, acc


def _to_float(value: Tensor | float) -> float:
    return value.item() if isinstance(value, Tensor) else float(value)


def _step_psi(
    plasticity: _Plasticity,
    psi: dict[str, Tensor],
    settled: SettableState,
    x: Tensor,
    y: Tensor,
    phase: Phase,
    credit: CreditAssignment,
    context: object | None,
    geometry: Geometry | None = None,
) -> dict[str, Tensor]:
    """One P-axis step (see ``run_train_step`` — the ψ contract)."""
    psi_phase = getattr(plasticity, "psi_phase", None)
    step_here = (
        phase is Phase.NUDGED if psi_phase == "nudged" else phase is credit.phases[0]
    )
    if not step_here or context is None:
        return psi

    acts = settled.activations
    act_list = acts if isinstance(acts, list) else None
    post = acts[-1] if isinstance(acts, list) else acts
    # The plastic step reads features, and a layered geometry's first
    # activation *is* its input: the token lane's raw ``x`` is discrete
    # ids, so a plastic read of it is a dtype cast, not a projection.
    pre = act_list[0] if act_list else x
    activity: dict[str, ActivityValue] = {"x": pre}
    if post is not None:
        activity["y"] = post
    if act_list is not None and len(act_list) >= 2:
        h = act_list[-2]
        # Pooled readout: the plastic read of the pre-readout stream must
        # reduce nodes to graphs exactly as the forward did, or rows
        # disagree with the per-graph target/logits (TODO136 F11).
        pool = pool_context_of(geometry) if geometry is not None else None
        if pool is not None and h.shape[0] == pool.index.numel():
            h = pool.pool(h)
        activity["h"] = h
    if phase is Phase.NUDGED:
        activity["target"] = y
    # Carry substrate state (σ) in the joint state so plasticity laws
    # that declare ψ ≡ σ can read it. The substrate state is the
    # persistent parameters θ (geometry weights) for digital substrates;
    # other substrates may override via their own state representation.
    # Accept any context with a `theta` mapping (SystemContext or minimal).
    from collections.abc import Mapping

    substrate_state: dict[str, Tensor] = {}
    theta = getattr(context, "theta", None)
    if isinstance(theta, Mapping):
        substrate_state = dict(theta)
    z = CompositeState(activity=activity, plastic=psi, substrate=substrate_state)
    new_psi = plasticity.step(psi, z, context)
    # Writeback: the caller's psi dict must observe the stepped state
    # across episodes (plasticity.step may return a fresh dict — without
    # the in-place sync the P-axis silently resets every call).
    if new_psi is not psi:
        psi.clear()
        psi.update(new_psi)
    return new_psi


def _global_norm_clip(grads: list[Tensor], max_norm: float = 1.0) -> list[Tensor]:
    """Clip gradients by global norm (clip_grad_norm_ semantics)."""
    if max_norm is None or max_norm <= 0 or not grads:
        return grads
    stacked_norms = torch.stack([g.norm() for g in grads])
    total_norm = torch.linalg.vector_norm(stacked_norms)
    if total_norm > max_norm:
        scale = max_norm / (total_norm + 1e-8)
        grads = [g * scale for g in grads]
    return grads


@dataclass(frozen=True, slots=True)
class _PhaseContext:
    """Context for running credit phases."""

    credit: CreditAssignment
    dynamics: StateDynamics
    geometry: Geometry
    substrate: Substrate
    initial_activations: list[Tensor] | Tensor | None
    x: Tensor
    y: Tensor
    plasticity: object | None
    psi: dict[str, Tensor] | None
    context: object | None
    loss_fn: LossFn | None = None
    graph_kwargs: dict[str, Tensor] | None = None
    owned_free: SettableState | None = None


@dataclass(frozen=True, slots=True)
class _TrainStepContext:
    """Context for run_train_step_tensor."""

    substrate: Substrate
    geometry: Geometry
    dynamics: StateDynamics
    credit: CreditAssignment
    update: ParameterUpdate
    x: Tensor
    y: Tensor
    plasticity: object | None
    psi: dict[str, Tensor] | None
    context: object | None
    loss_fn: LossFn | None = None
    graph_kwargs: dict[str, Tensor] | None = None


def _run_phases(ctx: _PhaseContext) -> dict[Phase, SettableState]:
    """Run all credit phases and return phase-keyed settled states."""
    states: dict[Phase, SettableState] = {}
    grad_ctx = nullcontext() if ctx.credit.requires_autograd else torch.no_grad()
    with grad_ctx:
        for phase in ctx.credit.phases:
            if phase is Phase.FREE and ctx.owned_free is not None:
                settled = ctx.owned_free
            else:
                state = SystemState(x=ctx.x, y=ctx.y)
                state.activations = ctx.initial_activations
                target = ctx.y if phase is Phase.NUDGED else None
                # Forward graph kwargs (edge_index, batch) to settle; filter out
                # on_step which is a Callable and not in graph_kwargs
                settle_kwargs = {
                    k: v
                    for k, v in (ctx.graph_kwargs or {}).items()
                    if k in _GRAPH_KWARGS
                }
                settled = ctx.dynamics.settle(
                    state,
                    ctx.geometry,
                    ctx.substrate,
                    target=target,
                    on_step=None,  # explicit to avoid pyright thinking **settle_kwargs binds on_step
                    **settle_kwargs,
                )
            # Stamp the batched-graph inputs on the settled state: estimator
            # credits re-run the geometry forward and need the same
            # edge_index/batch the settle consumed (TODO136 F11).
            if ctx.graph_kwargs:
                set_state_field(
                    settled,
                    "graph_kwargs",
                    {k: v for k, v in ctx.graph_kwargs.items() if k in _GRAPH_KWARGS},
                )

            # P-axis: ψ steps ONCE per episode. Default phase is the credit's
            # first phase (target-free settled activity); a primitive may
            # declare ``psi_phase = "nudged"`` to step on the NUDGED settle
            # instead — the z state then also carries the target (D22's
            # missing-supervised-term: no ψ law can consume a loss term it
            # never sees). Modulation applies to every phase after the step.
            if ctx.psi is not None and _is_plasticity(ctx.plasticity):
                psi = _step_psi(
                    ctx.plasticity,
                    ctx.psi,
                    settled,
                    ctx.x,
                    ctx.y,
                    phase,
                    ctx.credit,
                    ctx.context,
                    ctx.geometry,
                )
                modulate = getattr(ctx.plasticity, "modulate", None)
                if modulate is not None:
                    # Get activation layout from geometry for proper feature matching
                    layout = ctx.geometry.activation_layout(batch_size=ctx.x.shape[0])
                    set_state_field(
                        settled,
                        "activations",
                        modulate(settled.activations, psi, layout),
                    )

            if phase is Phase.NUDGED:
                loss_tensor, _ = _task_loss_tensor(
                    settled,
                    ctx.y,
                    ctx.loss_fn,
                    sequence=is_sequence_geometry(ctx.geometry),
                )
                set_state_field(settled, "loss", loss_tensor)
            set_state_field(
                settled, "energy", ctx.dynamics.compute_energy(settled, ctx.geometry)
            )
            states[phase] = settled
    return states


def _prepare_output_state(
    states: dict[Phase, SettableState],
    initial_activations: list[Tensor] | Tensor | None,
    x: Tensor,
    y: Tensor,
    dynamics: StateDynamics,
    geometry: Geometry,
    loss_fn: LossFn | None = None,
) -> tuple[SettableState, Tensor, Tensor]:
    """Prepare output state and compute loss/energy tensors."""
    output = states.get(Phase.NUDGED, states.get(Phase.FREE))
    if output is None:
        # No declared phases: activity comes from the bare forward pass.
        output = SystemState(x=x, y=y)
        output.activations = initial_activations
    loss = output.loss
    if loss is None:
        loss, _ = _task_loss_tensor(
            output, y, loss_fn, sequence=is_sequence_geometry(geometry)
        )
        set_state_field(output, "loss", loss)
    elif not isinstance(loss, Tensor):
        loss = torch.as_tensor(loss)
    energy = state_energy(output)
    if energy is None:
        energy = dynamics.compute_energy(output, geometry)
        set_state_field(output, "energy", energy)
    if not isinstance(energy, Tensor):
        energy = torch.as_tensor(energy)
    return output, loss, energy


def _compute_pseudo_grads(
    credit: CreditAssignment,
    states: dict[Phase, SettableState],
    loss: Tensor,
    geometry: Geometry,
) -> tuple[list[Tensor], dict[str, Tensor] | None]:
    """Compute pseudo-gradients and bias gradients."""
    pseudo_grads = credit.compute_pseudo_gradient(states, loss, geometry)
    bias_grads = (
        credit.compute_bias_pseudo_gradients(states, loss, geometry)
        if _is_bias_gradient_source(credit)
        else None
    )
    return pseudo_grads, bias_grads


def _finite_grads(
    pseudo_grads: list[Tensor], bias_grads: dict[str, Tensor] | None
) -> tuple[list[Tensor], dict[str, Tensor] | None]:
    """Drop non-finite pseudo-gradient entries before the update.

    A credit that overflows on a diverged forward or settle can emit NaN or
    inf into an otherwise finite gradient list. Those entries poison the
    parameters for every later step, so they become zero: a diverged layer
    stays put instead of turning the whole cell non-finite.
    """
    grads = [torch.nan_to_num(g, nan=0.0, posinf=0.0, neginf=0.0) for g in pseudo_grads]
    if bias_grads is None:
        return grads, None
    biases = {
        name: torch.nan_to_num(g, nan=0.0, posinf=0.0, neginf=0.0)
        for name, g in bias_grads.items()
    }
    return grads, biases


def _apply_update(
    geometry: Geometry,
    update: ParameterUpdate,
    pseudo_grads: list[Tensor],
    bias_grads: dict[str, Tensor] | None,
) -> None:
    """Apply parameter update with optional gradient clipping."""
    pseudo_grads, bias_grads = _finite_grads(pseudo_grads, bias_grads)
    # Safety net: global-norm clip pseudo-gradients before update.
    # Only apply for update types that lack internal clipping (config flag).
    if not getattr(update.config, "handles_own_clipping", False):
        clip_val = getattr(update.config, "grad_clip", 0.5)
        pseudo_grads = _global_norm_clip(pseudo_grads, clip_val)

    geometry.update_params(
        update.step(geometry.params, pseudo_grads, geometry, bias_grads)
    )


def _compute_free_metrics(
    credit: CreditAssignment,
    substrate: Substrate,
    geometry: Geometry,
    dynamics: StateDynamics,
    x: Tensor,
    y: Tensor,
    *,
    loss_fn: LossFn | None = None,
    **graph_kwargs,
) -> tuple[Tensor, Tensor, Tensor]:
    """Compute post-update free metrics (target-free)."""
    with torch.no_grad():
        settled = _owned_free_state(substrate, geometry, credit, x, y)
        if settled is None:
            free_state = SystemState(x=x, y=y)
            free_state.activations = forward_pass(
                substrate, geometry, x, **graph_kwargs
            )
            settled = dynamics.settle(
                free_state, geometry, substrate, target=None, **graph_kwargs
            )
        free_loss, _ = _task_loss_tensor(
            settled, y, loss_fn, sequence=is_sequence_geometry(geometry)
        )
        free_energy = dynamics.compute_energy(settled, geometry)
        free_accuracy = (settled.metrics or {}).get("accuracy", torch.tensor(0.0))
        if not isinstance(free_accuracy, Tensor):
            free_accuracy = torch.as_tensor(free_accuracy)
    return free_loss, free_energy, free_accuracy


def _run_train_step_tensor_impl(ctx: _TrainStepContext) -> dict[str, Tensor]:
    """Internal implementation of run_train_step_tensor using context object."""
    owned_free = (
        _owned_free_state(ctx.substrate, ctx.geometry, ctx.credit, ctx.x, ctx.y)
        if Phase.FREE in ctx.credit.phases
        else None
    )
    # The owned set is the FREE phase for every reader: a later phase settles
    # from it exactly as it would from the pipeline's forward.
    initial_activations = (
        forward_pass(ctx.substrate, ctx.geometry, ctx.x, **(ctx.graph_kwargs or {}))
        if owned_free is None
        else owned_free.activations
    )
    phase_ctx = _PhaseContext(
        credit=ctx.credit,
        dynamics=ctx.dynamics,
        geometry=ctx.geometry,
        substrate=ctx.substrate,
        initial_activations=initial_activations,
        x=ctx.x,
        y=ctx.y,
        plasticity=ctx.plasticity,
        psi=ctx.psi,
        context=ctx.context,
        loss_fn=ctx.loss_fn,
        graph_kwargs=ctx.graph_kwargs,
        owned_free=owned_free,
    )
    states = _run_phases(phase_ctx)

    output, loss, energy = _prepare_output_state(
        states,
        initial_activations,
        ctx.x,
        ctx.y,
        ctx.dynamics,
        ctx.geometry,
        ctx.loss_fn,
    )

    pseudo_grads, bias_grads = _compute_pseudo_grads(
        ctx.credit, states, loss, ctx.geometry
    )
    _apply_update(ctx.geometry, ctx.update, pseudo_grads, bias_grads)

    # Post-update, target-free forward+settle for honest learning metrics.
    free_loss, free_energy, free_accuracy = _compute_free_metrics(
        ctx.credit,
        ctx.substrate,
        ctx.geometry,
        ctx.dynamics,
        ctx.x,
        ctx.y,
        loss_fn=ctx.loss_fn,
        **(ctx.graph_kwargs or {}),
    )

    metrics: dict[str, Tensor] = {
        "loss": loss,
        "energy": energy,
        "nudged_fit_accuracy": torch.as_tensor(
            (output.metrics or {}).get("accuracy", 0.0)
        ),
        "free_loss": free_loss,
        "free_energy": free_energy,
        "free_accuracy": torch.as_tensor(free_accuracy),
    }
    metrics.update({
        k: v
        for k, v in (output.metrics or {}).items()
        if isinstance(v, Tensor)
        and k not in {"accuracy", "free_accuracy", "nudged_fit_accuracy"}
    })  # type: ignore[arg-type]
    return metrics


def run_train_step_tensor(  # 5/6-axis pipeline contract + x/y  # ruff: ignore[too-many-arguments]
    substrate: Substrate,
    geometry: Geometry,
    dynamics: StateDynamics,
    credit: CreditAssignment,
    update: ParameterUpdate,
    x: Tensor,
    y: Tensor,
    *,
    plasticity: object | None = None,
    psi: dict[str, Tensor] | None = None,
    context: object | None = None,
    loss_fn: LossFn | None = None,
    **graph_kwargs,
) -> dict[str, Tensor]:
    """Execute one training step through the 5/6-layer pipeline, returning tensor metrics.

    This variant returns tensor metrics (no .item() calls) to enable torch.compile.
    Use run_train_step() for the float-returning public API.

    Extra keyword arguments (e.g., edge_index, batch for graph classification) are
    forwarded to geometry.forward and dynamics.settle.
    """
    ctx = _TrainStepContext(
        substrate=substrate,
        geometry=geometry,
        dynamics=dynamics,
        credit=credit,
        update=update,
        x=x,
        y=y,
        plasticity=plasticity,
        psi=psi,
        context=context,
        loss_fn=loss_fn,
        graph_kwargs=graph_kwargs or None,
    )
    return _run_train_step_tensor_impl(ctx)


def run_train_step(  # 5/6-axis pipeline contract + x/y  # ruff: ignore[too-many-arguments]
    substrate: Substrate,
    geometry: Geometry,
    dynamics: StateDynamics,
    credit: CreditAssignment,
    update: ParameterUpdate,
    x: Tensor,
    y: Tensor,
    *,
    plasticity: object | None = None,
    psi: dict[str, Tensor] | None = None,
    context: object | None = None,
    loss_fn: LossFn | None = None,
    **graph_kwargs,
) -> dict[str, float]:
    """Execute one training step through the 5/6-layer pipeline.

    Settles exactly the phases declared by ``credit.phases``; runs under
    ``no_grad`` unless ``credit.requires_autograd`` is declared (pseudo-
    gradients are consumed as plain values — keeping settle graphs from
    accumulating is the default for every non-autograd family).

    If ``plasticity`` and ``psi`` are provided, the P-axis is engaged:
    ψ steps once per episode via ``plasticity.step(psi, z, context)`` and
    can modulate activity via ``plasticity.modulate(activations, psi)`` if
    the primitive implements it. J2/J3 invariants: θ untouched intra-episode;
    ψ mutates only via ``plasticity.step``.

    Returns:
        Metrics with parity-guaranteed keys ``loss``/``energy``/``nudged_fit_accuracy``
        (output-phase state — target-conditioned for contrastive credits; training
        diagnostics only) plus ``free_loss``/``free_energy``/``free_accuracy``
        (post-update target-free settle — the only claim-grade metrics, imp-20/imp-46).
    """
    ctx = _TrainStepContext(
        substrate=substrate,
        geometry=geometry,
        dynamics=dynamics,
        credit=credit,
        update=update,
        x=x,
        y=y,
        plasticity=plasticity,
        psi=psi,
        context=context,
        loss_fn=loss_fn,
        graph_kwargs=graph_kwargs or None,
    )
    tensor_metrics = _run_train_step_tensor_impl(ctx)
    return {k: _to_float(v) for k, v in tensor_metrics.items()}


def run_forward(
    substrate: Substrate,
    geometry: Geometry,
    dynamics: StateDynamics,
    x: Tensor,
    *args,
    **kwargs,
) -> Tensor:
    """Inference forward pass (free-phase activity generation, no update).

    Extra args/kwargs (e.g., edge_index, batch for graph classification) are
    forwarded to both geometry.forward and dynamics.settle.
    """
    state = SystemState(x=x)
    # Common graph classification args: edge_index, batch — normalized to
    # kwargs so the geometry-conditional filter sees them.
    settle_kwargs = dict(kwargs)
    if len(args) >= 1:
        settle_kwargs.setdefault("edge_index", args[0])
    if len(args) >= 2:
        settle_kwargs.setdefault("batch", args[1])
    state.activations = forward_pass(substrate, geometry, x, **settle_kwargs)
    settled = dynamics.settle(state, geometry, substrate, target=None, **settle_kwargs)
    acts = settled.activations
    if acts is None:
        return torch.empty(0)
    return acts[-1] if isinstance(acts, list) else acts


def apply_autograd_update(system: object) -> None:
    """Consolidate autograd gradients through the System's own ParameterUpdate.

    For harnesses that compute a custom task loss outside the standard
    pipeline (EWC penalties, probe objectives, annealing probes): Δθ must
    still flow through the composed update rule — never an external torch
    optimizer, which would bypass the U-axis entirely.
    """
    from computronium.ontology.utils import _learnable_weight_names

    geometry = system.geometry  # type: ignore[attr-defined]
    params = geometry.params
    names = _learnable_weight_names(params)
    grads = [params[n].grad for n in names]
    if all(g is None for g in grads):
        return
    pseudo_grads = [
        g if g is not None else torch.zeros_like(params[n])
        for n, g in zip(names, grads, strict=True)
    ]
    geometry.update_params(
        system.update.step(params, pseudo_grads, geometry)  # type: ignore[attr-defined]
    )
