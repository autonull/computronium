"""Gradient-estimator credits: forward-mode, score-function, zeroth-order,
settle-aware and implicit stationary-mean.

Each estimator is an unbiased estimate of the exact gradient of a scalar
objective, built from forward evaluations only. The reference uses
``torch.func`` (jvp / grad / two forwards) so the estimator's sampling
variance is isolated from reverse-mode plumbing; a kernel can replace the
functional closure with a cheaper device path without changing the signal.
The settle-aware and diffusion estimators read a settled or
stationary-mean output, so a settling dynamics is not inert in them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, cast

import torch
from torch import Tensor, nn
from torch.func import functional_call, grad, jvp

from computronium.core.identity_card import AlgorithmIdentityCard
from computronium.core.losses import cross_entropy, mean_squared_error
from computronium.ontology._utils import (
    _align_target_rows,
    _learnable_weight_names,
    apply_norm,
)
from computronium.ontology.credit._base import Phase

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from computronium.ontology.credit import CreditAssignmentConfig
    from computronium.ontology.dynamics._state import SettableState
    from computronium.ontology.geometry import Geometry


def _task_loss(logits: Tensor, target: Tensor) -> Tensor:
    """The declared task loss: class-index targets use CE, values use MSE.

    The geometry folds the token lane into its readout rows (``[B*T, V]``), so
    a per-token target must fold with it before the CE broadcast (the same
    one source the trainer reads: ``_align_target_rows``).
    """
    if target.is_floating_point():
        return mean_squared_error(logits, target)
    return cross_entropy(logits, _align_target_rows(logits, target))


def _functional_names(geometry: Geometry) -> tuple[list[str], list[str]]:
    """``(geometry param names, matching functional-call names)``.

    ``geometry.params`` names a layer's tensors ``0.weight`` while
    ``functional_call`` addresses the module as ``_layers.0.weight``. Match
    by parameter identity first, so a geometry with its own naming scheme
    (conv layers, transformer blocks) needs no suffix convention.
    """
    module = cast("nn.Module", geometry)
    functional = dict(module.named_parameters())
    by_identity = {id(param): name for name, param in functional.items()}
    names = list(geometry.params)
    matched = []
    for name in names:
        match = by_identity.get(id(geometry.params[name]))
        if match is None:
            suffix = f".{name}"
            match = next(
                (candidate for candidate in functional if candidate.endswith(suffix)),
                None,
            )
        if match is None:
            raise RuntimeError(
                f"estimator credit: no functional parameter name matches {name!r}"
            )
        matched.append(match)
    return names, matched


class _EstimatorCredit:
    """Shared functional evaluator for the estimator family."""

    config: CreditAssignmentConfig
    phases: ClassVar[tuple[Phase, ...]] = (Phase.FREE,)
    error_blind: ClassVar[bool] = False
    requires_autograd: ClassVar[bool] = False
    #: The pseudo-gradient is a Monte Carlo estimate: one draw may be exactly
    #: zero without the law being a no-op, so rung 0 must not read a single
    #: zero draw as a defect (TODO118 P3).
    stochastic: ClassVar[bool] = True

    def surrogate_objective(
        self,
        free_state: SettableState,
        nudged_state: SettableState,
        geometry: Geometry,
    ) -> Tensor:
        raise NotImplementedError(
            f"{type(self).__name__} does not implement surrogate_objective"
        )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        if config is None:
            raise ValueError(f"{type(self).__name__}: a config is required")
        self.config = config

    def _free(self, states: Mapping[Phase, SettableState]) -> SettableState:
        state = states.get(Phase.FREE)
        if state is None:
            raise RuntimeError(
                f"{type(self).__name__}: the FREE phase is not in the settled set"
            )
        return state

    def _x_y(self, state: SettableState) -> tuple[Tensor, Tensor]:
        x, y = state.x, state.y
        if x is None or y is None:
            raise RuntimeError(
                f"{type(self).__name__}: the FREE state carries no input/target"
            )
        return x, y

    def _forward_kwargs(
        self, geometry: Geometry, state: SettableState
    ) -> dict[str, Tensor]:
        """Batched-graph inputs for a re-run forward, when the geometry takes them.

        The estimator credits re-evaluate the geometry functionally at the
        settled state's ``x``; a graph geometry in batched mode needs the
        same ``edge_index``/``batch`` the pipeline settle consumed, stamped
        on the state (TODO136 F11). Every other geometry runs bare.
        """
        if not getattr(geometry, "accepts_graph_kwargs", False):
            return {}
        raw = getattr(state, "graph_kwargs", None)
        return dict(raw) if isinstance(raw, dict) else {}

    def _closure(
        self,
        geometry: Geometry,
        x: Tensor,
        y: Tensor,
        forward_kwargs: dict[str, Tensor] | None = None,
    ) -> tuple[Callable[[Sequence[Tensor]], Tensor], list[Tensor], list[str]]:
        """``(loss(params), parameter values, parameter names)`` at ``x, y``."""
        names, functional = _functional_names(geometry)
        params = list(geometry.params.values())
        module = cast("nn.Module", geometry)
        kwargs = forward_kwargs or {}

        def loss(values: Sequence[Tensor]) -> Tensor:
            env = dict(zip(functional, values, strict=True))
            logits = functional_call(module, env, (x,), kwargs)
            return _task_loss(logits, y)

        return loss, params, names

    def _weight_grads(
        self,
        geometry: Geometry,
        names: list[str],
        grads: Sequence[Tensor],
    ) -> list[Tensor]:
        """Keep the learnable-weight entries in the geometry's declared order."""
        by_name = dict(zip(names, grads, strict=True))
        ordered = [by_name[name] for name in _learnable_weight_names(geometry.params)]
        return apply_norm(ordered, self.config.credit_norm)

    def _forward_output(
        self,
        geometry: Geometry,
        x: Tensor,
        forward_kwargs: dict[str, Tensor] | None = None,
    ) -> Tensor:
        """The geometry's forward output under one functional call."""
        _names, functional = _functional_names(geometry)
        env = dict(zip(functional, list(geometry.params.values()), strict=True))
        return functional_call(
            cast("nn.Module", geometry), env, (x,), forward_kwargs or {}
        )

    def _loss_gradient_at(self, output: Tensor, y: Tensor) -> Tensor:
        """The task-loss gradient ``∂ℓ/∂a`` at a fixed output tensor."""
        out = output.detach().clone().requires_grad_(True)
        with torch.enable_grad():
            return torch.autograd.grad(_task_loss(out, y), out)[0].detach()

    def _pathwise_at_output(
        self,
        geometry: Geometry,
        x: Tensor,
        output: Tensor,
        y: Tensor,
        forward_kwargs: dict[str, Tensor] | None = None,
    ) -> list[Tensor]:
        """Rademacher forward-tangent estimate of ``J_g(θ)ᵀ c``.

        ``c = ∂ℓ/∂a`` is read at ``output`` (the settled output or the
        stationary mean), while ``jvp(g_θ(x), v)`` differentiates the
        geometry's forward closure. Averaging ``(c · d) v`` over Rademacher
        draws is unbiased for ``J_g(θ)ᵀ c`` and retains no graph over a
        settle: the tangents need no backward pass and no activation tape.
        """
        names, functional = _functional_names(geometry)
        params = list(geometry.params.values())
        module = cast("nn.Module", geometry)
        kwargs = forward_kwargs or {}
        c = self._loss_gradient_at(output, y)

        def output_fn(values: Sequence[Tensor]) -> Tensor:
            env = dict(zip(functional, values, strict=True))
            return functional_call(module, env, (x,), kwargs)

        samples = max(1, int(self.config.estimator_samples))
        grads = [torch.zeros_like(p) for p in params]
        with torch.no_grad(), torch.backends.mkldnn.flags(enabled=False):
            for _ in range(samples):
                tangents = tuple(
                    torch.randint_like(p, 0, 2, dtype=p.dtype) * 2 - 1 for p in params
                )
                directional = (
                    jvp(output_fn, (tuple(params),), (tangents,))[1] * c
                ).sum()
                for i, tangent in enumerate(tangents):
                    grads[i] += directional * tangent
        return self._weight_grads(geometry, names, [g / samples for g in grads])


class ForwardTangentCredit(_EstimatorCredit):
    """Pathwise gradient by random forward-mode tangents.

    ``v ~ Rademacher(θ)``; ``d = jvp(f, θ, v)``; ``ĝ = d · v``. Since
    ``E[vvᵀ] = I``, the estimate is unbiased and its variance falls as
    ``1/√n`` tangents. No reverse-mode graph is retained over the settle.
    """

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="ForwardTangentCredit",
        estimator_kind="forward_mode",
        bias_reference="unbiased_pathwise",
        reference_equations=(
            "forward-mode pathwise estimator; v ~ Rademacher(θ), "
            "d = jvp(f, θ, v), ĝ = d·v (Pearlmutter 1994)"
        ),
        deviations_from_literature=(
            "the reference evaluates the tangent with torch.func.jvp on a "
            "functional closure of the geometry; the kernel may batch tangents",
        ),
        objective_function="the task loss f(θ) at the FREE-phase input/target",
        pseudo_gradient_def="ĝ = (1/n) Σ_i (jvp(f, θ, v_i)) · v_i",
        symmetry_requirements=("none",),
        approximation_parameters=("num_tangents",),
        validated_limits=(
            "cos > 0.3 against the exact gradient at 8 tangents on the "
            "tiny fixture, and the variance falls as 1/√n",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        from computronium.ontology.credit import CreditAssignmentConfig

        super().__init__(config or CreditAssignmentConfig.forward_tangent())

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        state = self._free(states)
        x, y = self._x_y(state)
        loss_fn, params, names = self._closure(
            geometry, x, y, self._forward_kwargs(geometry, state)
        )
        samples = max(1, int(self.config.estimator_samples))
        grads = [torch.zeros_like(p) for p in params]
        # The fused oneDNN LSTM kernel has no forward-AD rule; a recurrent
        # geometry (NTM) would abort the tangent pass. The differentiable
        # ATen path is the tangent's contract, not a different mechanism.
        with torch.no_grad(), torch.backends.mkldnn.flags(enabled=False):
            for _ in range(samples):
                tangents = tuple(
                    torch.randint_like(p, 0, 2, dtype=p.dtype) * 2 - 1 for p in params
                )
                directional = jvp(loss_fn, (tuple(params),), (tangents,))[1]
                for i, tangent in enumerate(tangents):
                    grads[i] += directional * tangent
        return self._weight_grads(
            geometry,
            names,
            [g / samples for g in grads],
        )


class ScoreFunctionCredit(_EstimatorCredit):
    """Score-function (REINFORCE) gradient of an expected task loss.

    ``a ~ Categorical(softmax(logits))``; ``ĝ = ∇_θ log π(a) · (R(a) − b)``
    with ``R(a) = 1[a = y]`` (the finite form of ``−CE(a, y)`` up to a
    baseline-shifted constant) and ``b = mean_batch R``. The estimate is
    unbiased for the expected reward, and its variance falls as ``1/√n``.
    """

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="ScoreFunctionCredit",
        estimator_kind="score_function",
        bias_reference="unbiased_expected",
        reference_equations=(
            "score-function / REINFORCE estimator; a ~ π_θ, "
            "ĝ = ∇_θ log π_θ(a) (R(a) − b) (Williams 1992)"
        ),
        deviations_from_literature=(
            "R(a) = 1[a = y] is the finite reward; the plan's −CE(a, y) "
            "notation is its negative penalty form, and the baseline removes "
            "the constant",
            "the reference builds its own reverse-mode graph inside the "
            "credit; the settle graph stays detached",
        ),
        objective_function="expected reward E_{a~π_θ}[1[a = y]] (negative expected task loss)",
        pseudo_gradient_def="ĝ = -(1/n) Σ_i ∇_θ log π_θ(a_i) (R(a_i) − b), b = mean R",
        symmetry_requirements=("none",),
        approximation_parameters=("num_samples",),
        validated_limits=(
            "cos > 0.9 against the exact gradient of the expected loss at "
            "1024 samples on a two-action fixture",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        from computronium.ontology.credit import CreditAssignmentConfig

        super().__init__(config or CreditAssignmentConfig.score_function())

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        state = self._free(states)
        x, y = self._x_y(state)
        forward_kwargs = self._forward_kwargs(geometry, state)
        _loss_fn, params, names = self._closure(geometry, x, y, forward_kwargs)
        samples = max(1, int(self.config.estimator_samples))

        with torch.no_grad():
            logits = functional_call(
                cast("nn.Module", geometry),
                dict(zip(_functional_names(geometry)[1], params, strict=True)),
                (x,),
                forward_kwargs,
            )
            actions = torch.multinomial(
                torch.softmax(logits, dim=-1),
                samples,
                replacement=True,
            )

        reward = (actions == y.reshape(-1, 1)).float()
        advantage = reward - reward.mean()

        def weighted_log_prob(values: Sequence[Tensor]) -> Tensor:
            env = dict(zip(_functional_names(geometry)[1], values, strict=True))
            logits = functional_call(
                cast("nn.Module", geometry), env, (x,), forward_kwargs
            )
            log_probs = torch.log_softmax(logits, dim=-1)
            return (log_probs.gather(1, actions) * advantage).sum()

        return self._weight_grads(
            geometry,
            names,
            [-g for g in grad(weighted_log_prob)(tuple(params))],
        )


class ZerothOrderCredit(_EstimatorCredit):
    """Gradient-free SPSA estimate from two forward evaluations.

    ``Δ ~ Rademacher(θ)``; ``ĝ = (L(θ + cΔ) − L(θ − cΔ)) / (2c) · Δ``.
    Two forwards per pair, no reverse-mode graph. The variance falls as
    ``1/√n`` pairs at a fixed ``c``.
    """

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="ZerothOrderCredit",
        estimator_kind="zeroth_order",
        bias_reference="finite_difference",
        reference_equations=(
            "SPSA / finite-difference estimator; Δ ~ Rademacher(θ), "
            "ĝ = (L(θ+cΔ) − L(θ−cΔ)) / (2c) · Δ (Spall 1992)"
        ),
        deviations_from_literature=(
            "the reference runs the two forwards through a functional "
            "closure of the geometry; the kernel may fuse the pair",
        ),
        objective_function="the task loss f(θ) at the FREE-phase input/target",
        pseudo_gradient_def="ĝ = (1/n) Σ_i (L(θ+cΔ_i) − L(θ−cΔ_i)) / (2c) · Δ_i",
        symmetry_requirements=("none",),
        approximation_parameters=("num_pairs", "fd_step"),
        validated_limits=(
            "cos > 0.9 against the exact gradient at 256 pairs on a quadratic fixture",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        from computronium.ontology.credit import CreditAssignmentConfig

        super().__init__(config or CreditAssignmentConfig.zeroth_order())

    @classmethod
    def reads(cls, config: CreditAssignmentConfig) -> frozenset[str] | None:
        """The SPSA pair budget and the finite-difference step are read.

        Measured 2026-11-20 (S9e probe): ``feedback_scale`` leaves the
        pseudo-gradient norm bit-identical, while ``fd_step`` moves it
        (76.8 / 79.4 / 115.9 at 0.001/0.01/0.1). The ladder therefore
        withdraws ``feedback_scale`` and sweeps ``credit.fd_step``.
        """
        del config  # the pair budget and the step are the whole config read
        return frozenset({"estimator_samples", "fd_step", "credit_norm"})

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        state = self._free(states)
        x, y = self._x_y(state)
        loss_fn, params, names = self._closure(
            geometry, x, y, self._forward_kwargs(geometry, state)
        )
        pairs = max(1, int(self.config.estimator_samples))
        step = float(self.config.fd_step)
        grads: list[Tensor] = [torch.zeros_like(p) for p in params]
        with torch.no_grad():
            for _ in range(pairs):
                directions = tuple(
                    torch.randint_like(p, 0, 2, dtype=p.dtype) * 2 - 1 for p in params
                )
                plus = loss_fn(
                    tuple(p + step * d for p, d in zip(params, directions, strict=True))
                )
                minus = loss_fn(
                    tuple(p - step * d for p, d in zip(params, directions, strict=True))
                )
                scale = float(plus - minus) / (2 * step * pairs)
                for i, direction in enumerate(directions):
                    grads[i] += scale * direction
        return self._weight_grads(geometry, names, grads)


class SettleAwareEstimatorCredit(_EstimatorCredit):
    """Unbiased forward-mode estimate read at the settled free output.

    A settling dynamics reaches the FREE state by iterating; the loss is
    evaluated on that settled output ``a*_L``, not on the geometry's raw
    forward output. The estimator reads the loss gradient at the settled
    output, ``c = ∂ℓ/∂a(a*_L, y)``, and propagates Rademacher parameter
    tangents through the geometry's forward closure: ``ĝ = (1/n) Σ (c ·
    jvp(g, θ, v_i)) v_i``. It is unbiased for ``J_g(θ)ᵀ c`` and keeps
    O(1) memory in the settle horizon: no settle graph, activation tape or
    adjoint solve is retained.
    """

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="SettleAwareEstimatorCredit",
        estimator_kind="settle_aware",
        bias_reference="unbiased_pathwise",
        reference_equations=(
            "settle-aware forward-mode pathwise estimator; "
            "c = ∂ℓ/∂a(a*_L, y), d = jvp_θ(g_θ(x), v), ĝ = (c · d) v"
        ),
        deviations_from_literature=(
            "the settle map is not differentiated: the loss gradient is read "
            "at the settled output a*_L and the geometry's forward closure "
            "is the path; the fixed-point Jacobian correction is not included",
            "the reference evaluates the tangent with torch.func.jvp on a "
            "functional closure of the geometry at the settled output",
        ),
        objective_function=(
            "the linearized-at-settled-output task loss (∂ℓ/∂a)(a*_L, y) · g_θ(x)"
        ),
        pseudo_gradient_def=(
            "ĝ = (1/n) Σ_i (c · jvp(g, θ, v_i)) v_i, "
            "c = ∂ℓ/∂a(a*_L, y), v_i ~ Rademacher(θ)"
        ),
        symmetry_requirements=("none",),
        approximation_parameters=("num_tangents",),
        validated_limits=(
            "unbiased for J_g(θ)ᵀ c at the settled output; equals the "
            "forward-mode pathwise estimate when the free settle output equals "
            "the forward output",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        from computronium.ontology.credit import CreditAssignmentConfig

        super().__init__(config or CreditAssignmentConfig.settle_aware_estimator())

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        state = self._free(states)
        x, y = self._x_y(state)
        forward_kwargs = self._forward_kwargs(geometry, state)
        acts = state.activations
        if isinstance(acts, list) and acts:
            output = acts[-1]
        elif isinstance(acts, Tensor):
            output = acts
        else:
            output = self._forward_output(geometry, x, forward_kwargs)
        return self._pathwise_at_output(geometry, x, output, y, forward_kwargs)


class DiffusionEstimatorCredit(_EstimatorCredit):
    """Implicit stationary-mean estimate for a nonzero-temperature settle.

    The diffusion settle samples around the stationary mean of its drift,
    ``∇E(h) = 0``. For the quadratic Hopfield energy the mean is independent
    of the Langevin temperature, so the credit solves the nudged stationary
    mean ``μ⁺`` directly (``DiffusionDynamics.solve_stationary_mean`` with
    the credit's beta nudge) and evaluates the settle-aware forward-mode
    pathwise estimate at ``μ⁺_L``. No noisy Langevin sample enters the
    update, so the temperature ladder does not collapse.
    """

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="DiffusionEstimatorCredit",
        estimator_kind="implicit_mean",
        bias_reference="smoothed_objective",
        reference_equations=(
            "implicit stationary-mean estimator; H μ⁺ = b_β(y), "
            "c = ∂ℓ/∂a(μ⁺_L, y), d = jvp_θ(g_θ(x), v), ĝ = (c · d) v"
        ),
        deviations_from_literature=(
            "the Gibbs expectation over the nonzero-temperature stationary "
            "distribution is replaced by its stationary mean (the drift's "
            "fixed point), which is temperature-independent for the "
            "quadratic Hopfield energy",
            "the stationary mean is solved directly by the linear "
            "stationarity system instead of sampling the Langevin chain",
        ),
        objective_function=(
            "the task loss at the nudged stationary mean of the diffusion "
            "drift: (∂ℓ/∂a)(μ⁺_L, y) · g_θ(x)"
        ),
        pseudo_gradient_def=(
            "ĝ = (1/n) Σ_i (c · jvp(g, θ, v_i)) v_i, H μ⁺ = b_β(y), c = ∂ℓ/∂a(μ⁺_L, y)"
        ),
        symmetry_requirements=("symmetric Hopfield energy (diffusion drift)",),
        approximation_parameters=("num_tangents", "beta"),
        validated_limits=(
            "identical pseudo-gradient at temperature 0.1 and 1.0; the "
            "stationary mean solves ∇E = 0 without a step horizon",
        ),
    )

    def __init__(self, config: CreditAssignmentConfig | None = None):
        from computronium.ontology.credit import CreditAssignmentConfig

        super().__init__(config or CreditAssignmentConfig.diffusion_estimator())

    def _stationary_output(self, geometry: Geometry, x: Tensor, y: Tensor) -> Tensor:
        """The nudged stationary mean's readout, from the drift's linear solve."""
        from computronium.ontology.dynamics import (
            DiffusionDynamics,
            StateDynamicsConfig,
        )
        from computronium.ontology.substrate import (
            DigitalSubstrate,
            SubstrateConfig,
        )
        from computronium.ontology.system import SystemState

        field = DiffusionDynamics(
            StateDynamicsConfig.diffusion(
                beta=float(self.config.beta),
                temperature=0.0,
            )
        )
        mean = field.solve_stationary_mean(
            SystemState(x=x, y=y),
            geometry,
            DigitalSubstrate(SubstrateConfig.digital()),
            target=y,
        )
        acts = mean.activations
        if not isinstance(acts, list) or not acts:
            raise RuntimeError(
                "diffusion estimator: the stationary mean has no activation stack"
            )
        return acts[-1]

    def compute_pseudo_gradient(
        self,
        states: Mapping[Phase, SettableState],
        loss: Tensor | None,
        geometry: Geometry,
    ) -> list[Tensor]:
        state = self._free(states)
        x, y = self._x_y(state)
        forward_kwargs = self._forward_kwargs(geometry, state)
        output = self._stationary_output(geometry, x, y)
        return self._pathwise_at_output(geometry, x, output, y, forward_kwargs)
