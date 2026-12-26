"""Domain data seeding for experiment registries (WP2 — Gate 1/2 outcomes).

This module populates all registries with the authoritative domain data
from the six implementations' hyperparameter union (Appendix IV),
policy catalog, stage definitions, and capability inventory.
"""

from __future__ import annotations

import inspect
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Final, cast

if TYPE_CHECKING:
    from computronium.core.identity_card import BiasReference, EstimatorKind

from computronium.core.plasticity import READOUT_REPLACING_PLASTICITIES
from computronium.experiment.execution.stage import STAGE_SPECS as EXEC_STAGE_SPECS
from computronium.experiment.legality.dsl import (
    and_,
    const,
    eq,
    ge,
    has_key,
    implies,
    in_,
    le,
    mul,
    not_,
    not_in,
    or_,
    var,
)
from computronium.experiment.schema.axis import (
    AXES_REGISTRIES,
    AxisKind,
    AxisSpec,
    Domain,
    HyperparameterSpec,
    Scale,
    StructuralAxis,
    register_axis_spec,
)
from computronium.experiment.schema.gaps import gap_for
from computronium.experiment.schema.metrics import MEASURED_OBJECTIVES
from computronium.experiment.schema.registries import (
    CAPABILITIES_REGISTRY,
    CONSTRAINTS_REGISTRY,
    OBJECTIVES_REGISTRY,
    PARAM_BUDGET_TOLERANCE,
    POLICIES_REGISTRY,
    PRIORS_REGISTRY,
    STAGES_REGISTRY,
    CapabilityKind,
    CapabilitySpec,
    CapabilityStatus,
    ConstraintKind,
    ConstraintSpec,
    ObjectiveSpec,
    PolicyKind,
    PolicySpec,
    PriorSpec,
    ProofKind,
    StageSpec,
    register_capability,
    register_constraint,
    register_objective,
    register_policy,
    register_prior,
    register_stage,
)
from computronium.ontology.dynamics import SETTLE_STEP_DEFAULT, settle_step_default
from computronium.ontology.system import (
    ATTENTION_INCOMPATIBLE_CREDITS,
    DIFFUSION_ESTIMATOR_CREDITS,
    DIFFUSION_ESTIMATOR_DYNAMICS,
    ESTIMATOR_CREDITS,
    INSTANTANEOUS_DYNAMICS,
    LOCAL_STACK_CREDITS,
    LOCAL_STACK_GEOMETRIES,
    NCA_CELL_MODE_CREDITS,
    NO_FAST_WEIGHT_GEOMETRIES,
    NONLAYERED_GEOMETRIES,
    PC_ALM_CREDIT_DYNAMICS,
    PC_ALM_CREDITS,
    PC_ALM_DUAL_CREDITS,
    PC_ALM_GEOMETRIES,
    PREDICTIVE_SETTLING_CREDITS,
    QUANTUM_DYNAMICS,
    RECURRENT_DYNAMICS,
    SETTLE_AWARE_CREDITS,
    SETTLING_DYNAMICS,
    SPIKE_INTEGRATION_CREDITS,
    THERMO_CREDIT_DYNAMICS,
    THERMO_CREDITS,
    TRANSFORMER_UNPAIRED_CREDITS,
)

# =============================================================================
# AXIS PRIMITIVES — Seed AXES_REGISTRIES with AxisSpec for each primitive
# Required for codegen (WP11.2) - listings, validators, stubs, flag tables
# Sources: the axis definitions below (primitive ids per axis) +
# config-class hyperparameters() for availability/topology params.
# =============================================================================

# Substrate primitives: no primitive-specific topology; all share the
# SubstrateConfig surface. device/precision are structural (dataset/runtime
# determined), searchable substrate params carry availability predicates.
_SUBSTRATE_PRIMS: list[tuple[str, str]] = [
    ("digital", "Digital substrate: exact arithmetic, full precision"),
    ("analog", "Analog substrate: continuous-valued physical state"),
    ("memristive", "Memristive substrate: conductance, IR-drop, noise"),
    ("neuromorphic", "Neuromorphic substrate: asynchronous spike events"),
    ("optical", "Photonic substrate: phase/amplitude modulation"),
    ("quantum", "Quantum substrate: unitary gate simulation"),
    ("complex", "Complex-valued substrate"),
    ("sparse", "Sparse substrate: sparsity-masked state"),
    ("ternary", "Ternary substrate: weights in {-alpha, 0, +alpha}"),
    ("noisy", "Digital substrate with additive state noise"),
]

# Geometry primitives: topology params are fixed by the primitive choice
# (Appendix C: only hidden_dim/num_layers/cube_size/init_scale are searched).
_GEOMETRY_PRIMS: list[tuple[str, str, tuple[str, ...]]] = [
    (
        "feedforward",
        "Feedforward DAG (MLP/CNN)",
        ("input_dim", "output_dim", "hidden_dim", "num_layers"),
    ),
    (
        "recurrent",
        "Recurrent attractor (Hopfield/EqProp)",
        ("input_dim", "output_dim", "hidden_dim", "num_layers"),
    ),
    (
        "causal_transformer",
        "Causal transformer with KV cache",
        (
            "input_dim",
            "output_dim",
            "hidden_dim",
            "num_heads",
            "seq_len",
            "patch_size",
            "patch_embed_dim",
            "image_hw",
            "in_channels",
        ),
    ),
    (
        "tile",
        "TileNet modular tile mesh",
        ("input_dim", "output_dim", "neurons_per_tile", "tiles_per_layer"),
    ),
    (
        "tile_mesh",
        "TileNet mesh topology",
        ("input_dim", "output_dim", "neurons_per_tile", "tiles_per_layer"),
    ),
    (
        "conv",
        "Convolutional geometry",
        ("input_dim", "output_dim", "conv_channels", "kernel_size"),
    ),
    (
        "graph",
        "Arbitrary node-edge fabric (FabricPC)",
        ("input_dim", "output_dim", "hidden_dim"),
    ),
    ("attention", "Attention geometry", ("input_dim", "output_dim", "num_heads")),
    (
        "spatial_lattice",
        "3-D spatial lattice (neural_cube)",
        ("input_dim", "output_dim", "lattice_dims"),
    ),
    ("nca", "Neural cellular automaton fabric", ("input_dim", "output_dim", "grid_hw")),
    (
        "ntm",
        "Neural Turing Machine tape",
        ("input_dim", "output_dim", "mem_slots", "mem_width"),
    ),
    (
        "routing",
        "Hard top-k mixture of experts",
        ("input_dim", "output_dim", "num_experts", "top_k"),
    ),
]

# Dynamics primitives: settling-specific params become topology of the primitive
_DYNAMICS_PRIMS: list[tuple[str, str, tuple[str, ...]]] = [
    (
        "energy_minimization",
        "Equilibrium propagation energy minimization",
        ("max_steps", "convergence_threshold"),
    ),
    (
        "predictive_settling",
        "Predictive coding settling",
        ("max_steps", "convergence_threshold"),
    ),
    (
        "error_predictive_coding",
        "Error predictive coding",
        ("max_steps", "convergence_threshold"),
    ),
    ("spike_integration", "LIF/Izhikevich spike integration", ("max_steps",)),
    ("instantaneous", "Instantaneous pass (FF/Backprop)", ()),
    ("diffusion", "Continuous-time diffusion settling", ("max_steps",)),
    ("lazy", "Lazy/on-demand state dynamics", ()),
    ("pc_alm", "Augmented Lagrangian predictive coding", ("max_steps",)),
]

# Credit primitives: STDP/contrastive/feedback-specific params are structural
_CREDIT_PRIMS: list[tuple[str, str, tuple[str, ...]]] = [
    ("thermodynamic_contrast", "EqProp free/nudged contrast (Scellier-Bengio)", ()),
    ("random_projections", "Fixed random feedback (FA/DFA)", ("feedback_scale",)),
    ("local_goodness", "Forward-Forward / PEPITA goodness", ()),
    (
        "local_contrastive",
        "Local contrastive credit",
        ("ema_beta", "contrast_threshold", "contrast_objective"),
    ),
    (
        "temporal_trace",
        "Hebbian/STDP temporal trace",
        ("a_plus", "a_minus", "tau_pre", "tau_post"),
    ),
    ("target_inversion", "Target propagation inversion", ()),
    ("homeostatic", "Autonomous Lipschitz scaling", ()),
    ("pepita", "PEPITA input-modulation credit", ("feedback_scale",)),
    (
        "hybrid",
        "Lockstep-local trunk + exact-gradient head",
        ("split_layer", "feedback_scale", "trunk_lr"),
    ),
    ("gradient", "Backprop gradient credit (ruler reference)", ()),
    ("pc_alm", "PC-ALM primal-dual credit", ()),
    (
        "forward_tangent",
        "Unbiased forward-mode pathwise estimator",
        ("estimator_samples",),
    ),
    (
        "score_function",
        "Unbiased score-function (REINFORCE) estimator",
        ("estimator_samples",),
    ),
    (
        "zeroth_order",
        "Gradient-free SPSA finite-difference estimator",
        ("estimator_samples", "fd_step"),
    ),
    (
        "settle_aware_estimator",
        "Unbiased forward-mode estimator at the settled free output",
        ("estimator_samples",),
    ),
    (
        "diffusion_estimator",
        "Implicit stationary-mean estimator for a diffusion settle",
        ("estimator_samples",),
    ),
    ("surrogate", "Straight-through surrogate for hard top-k routing", ()),
    (
        "local_supervision",
        "Deep local supervision: one auxiliary head per hidden layer",
        ("aux_head_scale",),
    ),
    (
        "eligibility_prop",
        "e-prop: a decaying eligibility trace",
        ("trace_decay",),
    ),
    (
        "unbiased_rtrl",
        "UORO: an unbiased rank-1 factored Jacobian",
        ("uoro_seed",),
    ),
    ("rtrl_reference", "Exact RTRL (temporal parity reference)", ()),
]

# Update primitives: rule-specific optimizer params are structural
_UPDATE_PRIMS: list[tuple[str, str, tuple[str, ...]]] = [
    ("euclidean", "SGD/Adam Euclidean update", ()),
    ("adam", "Adam adaptive moment", ("beta2", "eps")),
    ("local_adam", "Local Adam", ("beta2", "eps")),
    ("ortho_adam", "Orthogonal Adam", ("beta2", "eps", "ortho_lr")),
    (
        "riemannian_orthogonal",
        "Riemannian orthogonal update (Muon-family)",
        ("ortho_steps",),
    ),
    ("muon", "Muon update", ("ortho_steps", "momentum")),
    ("lion", "Lion optimizer", ("beta2", "eps")),
    ("spectral_constrained", "Spectral-norm constrained update", ("spectral_norm",)),
    ("mean_norm", "Mean-norm update", ()),
    (
        "elastic_consolidation",
        "EWC elastic consolidation",
        ("ewc_lambda", "fisher_damping"),
    ),
    ("natural_gradient", "Natural gradient (Fisher)", ("fisher_damping",)),
    ("role_split", "Role-split update", ()),
    (
        "synaptic_intelligence",
        "Synaptic Intelligence: the penalty lifted into a rule",
        ("si_lambda",),
    ),
    (
        "lwf",
        "Learning without Forgetting: previous-model distillation",
        ("lwf_temperature", "lwf_lambda"),
    ),
    (
        "replay",
        "Experience replay: saved samples from earlier sub-tasks",
        ("replay_capacity", "replay_batch_size"),
    ),
    (
        "cascade_synapse",
        "Benna-Fusi cascade: a metaplastic multi-level state",
        ("cascade_levels", "cascade_up", "cascade_down"),
    ),
    (
        "bayesian_online",
        "VON: an online diagonal Gaussian posterior",
        ("von_init_var", "von_min_var"),
    ),
    (
        "adafactor",
        "Adafactor: a factored row x column second moment",
        ("factor_decay", "eps"),
    ),
    (
        "quantized_adam",
        "8-bit Adam: blockwise-quantized moments",
        ("quant_block", "beta2", "eps"),
    ),
    (
        "schedule_free",
        "Schedule-free AdamW: the averaged sequence iterate",
        ("schedule_beta", "beta2", "eps"),
    ),
]

# Plasticity primitives: psi-specific dims are structural to the primitive
_PLASTICITY_PRIMS: list[tuple[str, str, tuple[str, ...]]] = [
    ("null", "Null plasticity (5-D slice)", ()),
    ("routing", "Routing plasticity: state-dependent gating", ("gate_dim",)),
    ("fast_weights", "Fast-weight episode-local memory", ("fast_weight_dim",)),
    ("substrate_coupled", "Physical substrate-coupled plasticity", ()),
    ("rule_state", "Rule-state plasticity (Z3)", ("num_operators",)),
    (
        "closed_form_ridge",
        "Closed-form ridge plasticity: psi solved, never trained",
        ("ridge_lambda",),
    ),
    (
        "temporal_psi",
        "Trace-decayed supervised psi",
        ("trace_decay", "trace_decay_schedule"),
    ),
    (
        "conflict_adaptive",
        "Conflict-adaptive psi",
        ("trace_decay", "conflict_threshold"),
    ),
]

# Primitives whose target is a class index by construction. Their residual or
# agreement rule is written over one-hot targets (the psi family) or over a
# label channel and a candidate sweep (local_contrastive), so a continuous
# target is a refusal, not a runtime error. Measured 2026-11-14: nine
# regression cells failed on exactly these rows (§8, regression lane).
CLASS_TARGET_ONLY: frozenset[tuple[StructuralAxis, str]] = frozenset({
    (StructuralAxis.CREDIT, "local_contrastive"),
    (StructuralAxis.CREDIT, "score_function"),
    (StructuralAxis.PLASTICITY, "temporal_psi"),
    (StructuralAxis.PLASTICITY, "conflict_adaptive"),
    # `closed_form_ridge` fits a one-hot residual over the readout's class
    # axis; a continuous target raises inside the law (measured 2026-12-07:
    # nine regression cells died on `one_hot` needing a LongTensor).
    (StructuralAxis.PLASTICITY, "closed_form_ridge"),
})

# Geometry rows that consume token ids and fold the sequence into their
# readout. A task declaring ``token_lane`` matches only these; every other
# geometry is refused by name (measured: tiny_shakespeare/feedforward read 128
# token positions as one row). Vision patch mode is rank >= 3, not a token
# lane, and stays admissible for these rows.
READS_TOKENS: frozenset[tuple[StructuralAxis, str]] = frozenset({
    (StructuralAxis.GEOMETRY, "causal_transformer"),
})

# Primitives whose kernel reads the task's raw ``x`` and cannot consume a
# token-lane task's integer ids: a credit that expects a scalar target, a
# dynamics that treats the batch as a graph, or a substrate that casts the ids
# to float. The declared space refuses each on a token task by name; the lock
# asserts the refusal, so a primitive that cannot train on the family is a
# declared-space gap, never a knob (TODO119 T1, measured 2026-11-29).
TOKEN_INCAPABLE: frozenset[tuple[StructuralAxis, str]] = frozenset({
    (StructuralAxis.CREDIT, "local_supervision"),
    (StructuralAxis.CREDIT, "temporal_trace"),
    (StructuralAxis.DYNAMICS, "diffusion"),
    (StructuralAxis.DYNAMICS, "energy_minimization"),
    (StructuralAxis.DYNAMICS, "lazy"),
    (StructuralAxis.DYNAMICS, "spike_integration"),
    (StructuralAxis.SUBSTRATE, "neuromorphic"),
})


# Credits whose contract reads no target or loss (``error_blind=True``). The
# RL lane never calls a credit at all, so an error-aware row there would claim a
# signal the trainer does not apply. Derived from the credit implementations'
# declared ClassVar, never a second table.
def _error_blind_credits() -> tuple[str, ...]:
    from computronium.core.system_trainer.spec import error_blind_credit

    return tuple(
        sorted(
            name
            for name, _description, _params in _CREDIT_PRIMS
            if error_blind_credit(name)
        )
    )


def _sequence_credits() -> tuple[str, ...]:
    """Credits that declare they read a time-major state, from the class.

    ``requires_sequence`` is the credit implementation's own declaration; the
    composer reads the same one to give the geometry its time axis, so this
    list cannot disagree with the cell it refuses.
    """
    from computronium.core.system_trainer.spec import sequence_credit

    return tuple(
        sorted(
            name
            for name, _description, _params in _CREDIT_PRIMS
            if sequence_credit(name)
        )
    )


def _estimator_coordinate(
    axis: StructuralAxis, name: str
) -> tuple[EstimatorKind, BiasReference]:
    """The ``(estimator_kind, bias_reference)`` a credit row declares.

    Read from the credit's identity card so the taxonomy has one source. A
    non-credit axis carries ``unspecified``: ``AxisSpec`` is shared by all six
    axes, and the estimator taxonomy is a property of credit rules alone.
    """
    if axis is not StructuralAxis.CREDIT:
        return ("unspecified", "unspecified")
    from computronium.core.system_trainer.spec import estimator_coordinate

    kind, reference = estimator_coordinate(name)
    return (cast("EstimatorKind", kind), cast("BiasReference", reference))


def _rl_task_ids() -> tuple[str, ...]:
    """Task ids whose declared domain is RL, read from the task registry.

    The constraint needs the ids at declaration time; the registry is the
    single source, so a new RL task joins the rule without a second table.
    """
    from computronium.domains.base import DomainType
    from computronium.experiment.registry.task_registry import get_task_registry

    return tuple(
        sorted(
            spec.name for spec in get_task_registry() if spec.domain is DomainType.RL
        )
    )


def _hyperparameter_spec(
    name: str, axis_name: str, kind: AxisKind
) -> HyperparameterSpec:
    """Build a HyperparameterSpec for a topology (structural) param.

    Topology params are fixed by the primitive choice; they carry a permissive
    domain because they are not searched — only recorded in AxisSpec.
    """
    defaults: dict[str, tuple[float, float, Scale]] = {
        "input_dim": (1, 8192, Scale.LINEAR),
        "output_dim": (1, 8192, Scale.LINEAR),
        "hidden_dim": (8, 4096, Scale.LOG),
        "num_layers": (1, 12, Scale.LINEAR),
        "num_heads": (1, 32, Scale.LINEAR),
        "seq_len": (16, 4096, Scale.LOG),
        "patch_size": (1, 32, Scale.LINEAR),
        "patch_embed_dim": (8, 512, Scale.LOG),
        "image_hw": (1, 224, Scale.LINEAR),
        "in_channels": (1, 4, Scale.LINEAR),
        "neurons_per_tile": (2, 64, Scale.LINEAR),
        "tiles_per_layer": (1, 8, Scale.LINEAR),
        "conv_channels": (4, 256, Scale.LINEAR),
        "kernel_size": (1, 7, Scale.LINEAR),
        "lattice_dims": (2, 32, Scale.LINEAR),
        "grid_hw": (4, 64, Scale.LINEAR),
        "mem_slots": (4, 128, Scale.LOG),
        "mem_width": (4, 128, Scale.LOG),
        "max_steps": (1, 200, Scale.LINEAR),
        "convergence_threshold": (1e-6, 0.01, Scale.LOG),
        "feedback_scale": (0.001, 10.0, Scale.LOG),
        "ema_beta": (0.9, 0.999, Scale.LINEAR),
        "contrast_threshold": (0.5, 10.0, Scale.LINEAR),
        "a_plus": (0.1, 5.0, Scale.LINEAR),
        "a_minus": (0.1, 5.0, Scale.LINEAR),
        "tau_pre": (0.1, 2.0, Scale.LINEAR),
        "tau_post": (0.1, 2.0, Scale.LINEAR),
        "beta2": (0.9, 0.9999, Scale.LINEAR),
        "eps": (1e-10, 1e-4, Scale.LOG),
        "ortho_lr": (1e-5, 1.0, Scale.LOG),
        "ortho_steps": (0, 10, Scale.LINEAR),
        "spectral_norm": (0.1, 10.0, Scale.LOG),
        "ewc_lambda": (0.1, 1e4, Scale.LOG),
        "fisher_damping": (1e-6, 1.0, Scale.LOG),
        "momentum": (0.0, 0.99, Scale.LINEAR),
        "gate_dim": (8, 512, Scale.LINEAR),
        "fast_weight_dim": (64, 2048, Scale.LOG),
        "num_operators": (2, 32, Scale.LINEAR),
        "trace_decay": (0.5, 1.0, Scale.LINEAR),
        "conflict_threshold": (0.1, 0.9, Scale.LINEAR),
    }
    if name in defaults:
        lo, hi, scale = defaults[name]
        return HyperparameterSpec(
            name=name,
            domain=Domain(lo=lo, hi=hi, scale=scale),
            axis_kind=kind,
            axis_name=axis_name,
        )
    return HyperparameterSpec(
        name=name,
        domain=Domain(members=("unknown",)),
        axis_kind=AxisKind.CATEGORICAL,
        axis_name=axis_name,
    )


type PrimitiveRow = tuple[str, str, tuple[str, ...]]


def _axis_primitives() -> tuple[tuple[StructuralAxis, tuple[PrimitiveRow, ...]], ...]:
    """Every axis primitive with its description and structural topology params."""
    substrate: tuple[PrimitiveRow, ...] = tuple((n, d, ()) for n, d in _SUBSTRATE_PRIMS)
    geometry = tuple(_GEOMETRY_PRIMS)
    dynamics = tuple(_DYNAMICS_PRIMS)
    credit = tuple(_CREDIT_PRIMS)
    update = tuple(_UPDATE_PRIMS)
    plasticity = tuple(_PLASTICITY_PRIMS)
    return (
        (StructuralAxis.SUBSTRATE, substrate),
        (StructuralAxis.GEOMETRY, geometry),
        (StructuralAxis.DYNAMICS, dynamics),
        (StructuralAxis.PLASTICITY, plasticity),
        (StructuralAxis.CREDIT, credit),
        (StructuralAxis.UPDATE, update),
    )


def _unavailable_axis_rows() -> dict[tuple[StructuralAxis, str], str]:
    """The unavailable axis rows, projected from the one gap table.

    ``schema.gaps.GAPS`` is the declaration; this is its axis-keyed view, so a
    row's reason is written once (TODO95 D1).
    """
    return {
        (axis, name): gap.reason
        for axis, rows in _axis_primitives()
        for name, _description, _topology in rows
        if (gap := gap_for(f"primitive.{axis.value}.{name}")) is not None
    }


# Primitives the kernel registers but cannot honour, with the reason recorded
# (R78). An unavailable row is excluded from every space, so the run stops
# proposing cells it would only fail. The declaration is ``schema.gaps.GAPS``;
# this name is its derived view.
_UNAVAILABLE: Final[dict[tuple[StructuralAxis, str], str]] = _unavailable_axis_rows()


def _accepted_params(axis: StructuralAxis, primitive: str) -> frozenset[str]:
    """The knob names a primitive's composed config reads.

    Harvested once, here, so composition never reflects on a signature. Every
    factory mirrors its config dataclass, so a wide signature is not evidence of
    use; this is the narrower truth about which names a call may carry.

    Geometry is the exception: its config is built by a normalizer, not a
    factory, so a factory signature names nothing a swept value reaches. The
    normalizer's key vocabulary (``geometry_keys``) is the truth there, and it
    is the same vocabulary composition and the search space read — so a geometry
    knob this set omits is one no cell can use (TODO61 §11.1).
    """
    if axis is StructuralAxis.GEOMETRY:
        from computronium.experiment.schema.geometry_keys import (
            geometry_accepted_params,
        )

        return geometry_accepted_params(primitive)

    from computronium.experiment.schema.harvest import load_axis_config

    config_cls = load_axis_config(axis)
    factory = getattr(config_cls, primitive, None)
    if not callable(factory):
        return frozenset()
    return frozenset(inspect.signature(factory).parameters)


def _seed_axis_primitives() -> None:
    """Register one AxisSpec per primitive in AXES_REGISTRIES.

    Structural topology params are attached per primitive; searchable
    hyperparameters remain the harvest layer's concern (L2).
    """
    for axis, primitives in _axis_primitives():
        for name, description, topology in primitives:
            estimator_kind, bias_reference = _estimator_coordinate(axis, name)
            gap = gap_for(f"primitive.{axis.value}.{name}")
            register_axis_spec(
                AxisSpec(
                    name=name,
                    axis_kind=axis,
                    description=description,
                    available=gap is None,
                    unavailable_reason=None if gap is None else gap.reason,
                    target_kind=(
                        "class_index" if (axis, name) in CLASS_TARGET_ONLY else "any"
                    ),
                    reads_tokens=(axis, name) in READS_TOKENS,
                    token_capable=(axis, name) not in TOKEN_INCAPABLE,
                    estimator_kind=estimator_kind,
                    bias_reference=bias_reference,
                    accepted_params=_accepted_params(axis, name),
                    topology_params=tuple(
                        _hyperparameter_spec(p, axis.value, AxisKind.STRUCTURAL)
                        for p in topology
                    ),
                )
            )


# =============================================================================
# OBJECTIVES — Gate 1/2: full Appendix B.7 union (~39 objectives)
# Task, cost, substrate, ruler-relative, stability, plasticity objectives
# Extended with weight, normalizer, axis_tag (L16)
#
# Whether a row is measurable is NOT decided here: `schema.metrics` owns that
# single declaration, and `_measured` stamps each row with the payload key that
# satisfies it or the reason no measurement produces it.
# =============================================================================


def _measured(objectives: list[ObjectiveSpec]) -> list[ObjectiveSpec]:
    """Stamp each objective with its measurement, or the reason it lacks one."""
    measured = list(MEASURED_OBJECTIVES)
    return [
        replace(
            objective,
            metric_key=MEASURED_OBJECTIVES[objective.name],
        )
        if objective.name in MEASURED_OBJECTIVES
        else replace(
            objective,
            unavailable_reason=UNAVAILABLE_REASONS.get(
                objective.name,
                "registered ahead of measurement: the evaluator emits no payload "
                f"key for it. Measured objectives: {measured}",
            ),
        )
        for objective in objectives
    ]


# A retired objective names what would have to exist for a measurement, not
# merely that none does. These are the rows no evaluator path emits.
UNAVAILABLE_REASONS: Final[dict[str, str]] = {
    "f1_score": (
        "no evaluator path reads per-sample predictions: task.evaluate() "
        "returns accuracy/loss only, so F1 would have to be recomputed from a "
        "second pass per domain. Retired from the task rows until a declared "
        "prediction surface exists; accuracy and loss are the measured pair."
    ),
    "bleu_score": (
        "no registered task generates text: char_ngram and tiny_shakespeare "
        "predict a class per position, so BLEU has no candidate/reference pair."
    ),
    "test_accuracy": (
        "every task loader aliases TEST to VAL (`_test_loader = _val_loader`), "
        "so a test metric would repeat the validation number under a second "
        "name. Requires an independent hold-out per task and a corpus re-pin."
    ),
    "test_loss": (
        "every task loader aliases TEST to VAL (`_test_loader = _val_loader`), "
        "so a test metric would repeat the validation number under a second "
        "name. Requires an independent hold-out per task and a corpus re-pin."
    ),
    "bp_deficit": (
        "needs a discovered baseline accuracy for the task at this hardware "
        "fingerprint and budget; BaselineRegistry holds no record. "
        "compute_ruler_metrics() applies it on the Pareto path when one exists."
    ),
    "ruler_walltime_ratio": (
        "needs a discovered baseline walltime for the task at this hardware "
        "fingerprint and budget; no baseline record is registered, and a "
        "fabricated denominator is not a ruler."
    ),
    "ruler_energy_ratio": (
        "needs a discovered baseline energy for the task at this hardware "
        "fingerprint and budget; no baseline record is registered, and a "
        "fabricated denominator is not a ruler."
    ),
    "ruler_param_ratio": (
        "needs a discovered baseline parameter count for the task; no baseline "
        "record is registered, and cell/baseline with a guessed baseline is "
        "not a ruler."
    ),
    "credit_efficiency": (
        "needs a credit-alignment measurement; the payload carries credit "
        "identity but no alignment score, and FLOPs alone is not efficiency."
    ),
}


OBJECTIVES = _measured([
    # Task objectives
    ObjectiveSpec(
        name="validation_accuracy",
        description="Validation accuracy (primary metric for classification tasks)",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    ObjectiveSpec(
        name="test_accuracy",
        description="Test accuracy (held-out evaluation)",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    ObjectiveSpec(
        name="validation_loss",
        description="Validation loss (primary metric for regression/language tasks)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    ObjectiveSpec(
        name="test_loss",
        description="Test loss (held-out evaluation)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    ObjectiveSpec(
        name="f1_score",
        description="F1 score for classification tasks",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    ObjectiveSpec(
        name="perplexity",
        description="Perplexity for language modeling tasks",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="task",
    ),
    ObjectiveSpec(
        name="bleu_score",
        description="BLEU score for translation/generation tasks",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    # Cost objectives
    ObjectiveSpec(
        name="training_time",
        description="Wall-clock training time per epoch",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="cost",
    ),
    ObjectiveSpec(
        name="walltime_total",
        description="Total wall-clock time for full training run",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="cost",
    ),
    ObjectiveSpec(
        name="memory_usage",
        description="Peak GPU memory usage",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="cost",
    ),
    ObjectiveSpec(
        name="param_count",
        description="Total parameter count",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="cost",
    ),
    ObjectiveSpec(
        name="flops",
        description="Floating-point operations per training step",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="cost",
    ),
    ObjectiveSpec(
        name="energy_per_step",
        description="Energy consumption per training step (joules)",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="cost",
    ),
    ObjectiveSpec(
        name="energy_per_mac",
        description="Energy per multiply-accumulate (joules): the substrate's efficiency",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="cost",
    ),
    ObjectiveSpec(
        name="macs_per_step",
        description="Multiply-accumulates per training step: the arithmetic the cell performs",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="cost",
    ),
    ObjectiveSpec(
        name="latency_ms",
        description="Inference latency in milliseconds",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="cost",
    ),
    # Substrate objectives
    ObjectiveSpec(
        name="spike_rate",
        description="Average spike rate (neuromorphic substrate)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="substrate",
    ),
    ObjectiveSpec(
        name="ir_drop_variance",
        description="IR drop variance (memristive substrate)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="substrate",
    ),
    ObjectiveSpec(
        name="phase_noise",
        description="Phase noise (photonic substrate)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="substrate",
    ),
    ObjectiveSpec(
        name="gate_fidelity",
        description="Gate fidelity (quantum substrate)",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="substrate",
    ),
    ObjectiveSpec(
        name="coherence_time",
        description="Coherence time (quantum substrate)",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="substrate",
    ),
    # Ruler-relative objectives (C1/R31: preserved per-axis)
    ObjectiveSpec(
        name="bp_deficit",
        description="Backprop ruler accuracy - measured accuracy (lower = closer to ruler)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="ruler",
    ),
    ObjectiveSpec(
        name="ruler_walltime_ratio",
        description="Cell walltime / ruler walltime (lower = faster than ruler)",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="ruler",
    ),
    ObjectiveSpec(
        name="ruler_energy_ratio",
        description="Cell energy / ruler energy (lower = more efficient than ruler)",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="ruler",
    ),
    ObjectiveSpec(
        name="ruler_param_ratio",
        description="Cell param_count / ruler param_count",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="ruler",
    ),
    # Stability objectives
    ObjectiveSpec(
        name="spectral_radius",
        description="Spectral radius ρ(J_F) of Jacobian (asymptotic stability margin)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="stability_margin",
        description="1 − ρ(J): how far the settle step is inside the unit circle",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="nonnormality",
        description="σ_max(J)/ρ(J): transient amplification per unit of contraction",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="drift_spectral_radius",
        description="ρ(f(h)-h): the network's own gain, with the relaxation step size divided out",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="drift_max_singular_value",
        description="σ_max of the drift operator: transient amplification of f(h)-h",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="contraction_rate",
        description="1 - eta*ρ(f(h)-h): the contraction linear theory predicts, not the measured ρ_step",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="max_singular_value",
        description="Maximum singular value σ_max(J_F) (transient amplification bound)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="lyapunov_exponent",
        description="Largest Lyapunov exponent (chaos indicator)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="hopfield_energy",
        description="Hopfield energy at convergence (energy_minimization, lazy, diffusion dynamics)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="pc_free_energy",
        description="Variational free energy at convergence (predictive_settling, error_predictive_coding dynamics)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="augmented_lagrangian",
        description="Augmented Lagrangian at convergence (pc_alm dynamics)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="spike_proxy_energy",
        description="Spike energy proxy (spike_integration dynamics; not a Lyapunov function)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="instantaneous_proxy_energy",
        description="Instantaneous energy proxy (instantaneous dynamics; negative log-likelihood or zero)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    # free_energy retained as alias for hopfield_energy (energy-based family only)
    ObjectiveSpec(
        name="free_energy",
        description="Free energy at convergence (energy-based dynamics; alias for hopfield_energy)",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="settle_steps",
        description="Number of settle steps to convergence",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    # Plasticity objectives
    ObjectiveSpec(
        name="psi_capacity",
        description="Plastic state capacity (ψ dimensionality)",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="plasticity",
    ),
    ObjectiveSpec(
        name="consolidation_cost",
        description="Compute cost of ψ→θ consolidation",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="plasticity",
    ),
    ObjectiveSpec(
        name="rewrite_rate",
        description="Rate of ψ rewriting (adaptation speed)",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="plasticity",
    ),
    ObjectiveSpec(
        name="stability_plasticity_ratio",
        description="ρ(J_F) / ψ_capacity (stability-plasticity trade-off)",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="composite",
    ),
    ObjectiveSpec(
        name="credit_efficiency",
        description="Credit alignment / FLOPs (credit efficiency)",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="composite",
    ),
    ObjectiveSpec(
        name="convergence_steps",
        description="Number of steps to reach convergence threshold",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    ObjectiveSpec(
        name="energy_efficiency",
        description="Performance per joule (accuracy / energy)",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="cost",
    ),
    ObjectiveSpec(
        name="generalization_gap",
        description="Train-validation gap (v_loss - train_loss); smaller is better",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    # Substrate objectives, registered now that the payload keys are declared
    ObjectiveSpec(
        name="energy_per_op",
        description="Energy per device operation (substrate)",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="substrate",
    ),
    ObjectiveSpec(
        name="free_energy_final",
        description="Free energy at the final settle step",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="nonlinearity_error",
        description="Deviation of the substrate nonlinearity from its declared model",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="substrate",
    ),
    ObjectiveSpec(
        name="settle_steps_used",
        description="Settle steps the cell actually consumed",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="stability",
    ),
    ObjectiveSpec(
        name="synaptic_ops_per_sample",
        description="Synaptic operations per sample (substrate)",
        direction="minimize",
        weight=1.0,
        normalizer="log",
        axis_tag="substrate",
    ),
    ObjectiveSpec(
        name="thermal_noise_variance",
        description="Thermal noise variance of the substrate",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="substrate",
    ),
    # RL objectives
    ObjectiveSpec(
        name="mean_reward",
        description="Mean episode return",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    ObjectiveSpec(
        name="std_reward",
        description="Episode return variance",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    ObjectiveSpec(
        name="mean_length",
        description="Mean episode length",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    # Graph objectives
    ObjectiveSpec(
        name="accuracy",
        description="Accuracy as emitted by the graph task evaluator",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="task",
    ),
    # Statistical validity objectives (WS1.4)
    ObjectiveSpec(
        name="val_acc_ci_lower",
        description="Lower confidence bound of the seed mean",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="statistical",
    ),
    ObjectiveSpec(
        name="val_acc_ci_upper",
        description="Upper confidence bound of the seed mean (a reported bound)",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="statistical",
    ),
    ObjectiveSpec(
        name="val_acc_mean",
        description="Seed-mean validation accuracy",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="statistical",
    ),
    ObjectiveSpec(
        name="val_acc_std",
        description="Seed-to-seed validation accuracy spread",
        direction="minimize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="statistical",
    ),
    ObjectiveSpec(
        name="val_acc_n_seeds",
        description="Seeds behind a reported mean",
        direction="maximize",
        weight=1.0,
        normalizer="minmax",
        axis_tag="statistical",
    ),
])


# =============================================================================
# CONSTRAINTS — Gate 1/2: from SystemConfig.validate(), task fences, apply_constraints
# Re-expressed as Expr predicates with machine-checkable proof kinds (L5)
# =============================================================================

CONSTRAINTS = [
    # Void constraints (logical infeasibility — globally suppressive at S4)
    # proof_kind: TYPE_MISMATCH | RESOURCE | LOGICAL
    # Task-Credit: the RL lane is credit-blind. DDPG optimises
    # ``system.geometry.params`` and never calls the composed credit, so six
    # error-aware and error-blind rows measured one value (-126.4 at 30
    # episodes, TODO92 §3.3b). Refuse the error-aware rows rather than propose a
    # cell whose credit is not applied; the two error-blind rows are the lane's
    # declared contract.
    ConstraintSpec(
        name="rl_credit_must_be_error_blind",
        kind=ConstraintKind.VOID,
        description=(
            "RL tasks (DDPG) never call the composed credit; only error-blind "
            "credit rows compose, so an RL cell cannot claim a credit signal"
        ),
        predicate=or_(
            not_(in_(var("task"), const(list(_rl_task_ids())))),
            in_(var("credit"), const(list(_error_blind_credits()))),
        ),
        proof_kind=ProofKind.LOGICAL,
        origin="DECLARED",
    ),
    # Geometry-Dynamics: recurrent geometry requires energy/PC-family/diffusion/instantaneous dynamics
    ConstraintSpec(
        name="recurrent_geometry_dynamics",
        kind=ConstraintKind.VOID,
        description="Recurrent geometry requires energy-based, PC-family, diffusion, or instantaneous dynamics",
        predicate=or_(
            not_(in_(var("geometry"), const("recurrent"))),
            in_(var("dynamics"), const(sorted(RECURRENT_DYNAMICS))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Geometry-Dynamics: non-layered geometries cannot host settling dynamics.
    # One table: ``NONLAYERED_GEOMETRIES``/``SETTLING_DYNAMICS`` are the same
    # constants ``SystemConfig.validate`` enforces, so a declared-legal cell
    # cannot be refused at compose time (TODO91 S6 measured three that were).
    ConstraintSpec(
        name="nonlayered_geometry_dynamics",
        kind=ConstraintKind.VOID,
        description=(
            "Non-layered geometries ("
            + ", ".join(sorted(NONLAYERED_GEOMETRIES))
            + ") refuse settling dynamics ("
            + ", ".join(sorted(SETTLING_DYNAMICS))
            + ")"
        ),
        predicate=or_(
            not_in(var("dynamics"), const(sorted(SETTLING_DYNAMICS))),
            not_(in_(var("geometry"), const(sorted(NONLAYERED_GEOMETRIES)))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Geometry: the surrogate differentiates a selection, so it needs
    # the geometry that has one. Without the gate the credit would reach a
    # forward with no surrogate target (measured: a feedforward cell crashes
    # in the credit, not in the planner).
    ConstraintSpec(
        name="surrogate_credit_requires_routing_geometry",
        kind=ConstraintKind.VOID,
        description=(
            "A surrogate credit differentiates a hard top-k gate; only the "
            "routing geometry carries one"
        ),
        predicate=or_(
            not_(eq(var("credit"), const("surrogate"))),
            eq(var("geometry"), const("routing")),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Geometry: a time-major credit reads x (time, batch, input), so the
    # geometry must own the time axis. This is the structural half of the
    # temporal-credit contract; the composer derives geometry.sequence from
    # the credit's own declaration, so a composed cell is refused exactly
    # here, and the raw sequence flag stays the cell path's numeric half.
    # Measured 2026-12-09 on sweep128b: the nine temporal-credit x
    # feedforward boxes ran and every cell failed (27 error rows, no ok), so
    # the rule is corroborated.
    ConstraintSpec(
        name="sequence_credit_requires_recurrent_geometry",
        kind=ConstraintKind.VOID,
        description=(
            "A time-major credit ("
            + ", ".join(_sequence_credits())
            + ") reads (time, batch, input); only a recurrent geometry owns "
            "the time axis"
        ),
        predicate=or_(
            not_in(var("credit"), const(list(_sequence_credits()))),
            eq(var("geometry"), const("recurrent")),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Geometry-Plasticity: fast-weight plasticity needs per-sample activations;
    # nca/ntm give per-cell and tile/tile_mesh give tiled activations. The
    # geometry set is the ontology's declared table, so the runtime refusal and
    # this row cannot disagree.
    ConstraintSpec(
        name="fast_weight_plasticity_geometry",
        kind=ConstraintKind.VOID,
        description=(
            "Fast-weight plasticity needs per-sample activations; "
            + ", ".join(sorted(NO_FAST_WEIGHT_GEOMETRIES))
            + " geometries have per-cell or tiled activations instead"
        ),
        predicate=not_(
            and_(
                in_(var("geometry"), const(sorted(NO_FAST_WEIGHT_GEOMETRIES))),
                eq(var("plasticity"), const("fast_weights")),
            )
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Substrate-Geometry: NCA and NTM forward passes never call the substrate's
    # operators, so off `digital` the substrate changes only the energy model.
    # Measured 2026-11-13 (TODO90 B5): on digits 8x8, 2 epochs, one seed, the
    # cell reproduces the digital arm's train_loss to six decimals on every
    # non-digital substrate (`experiments/experiment_20261113_b5.duckdb`).
    ConstraintSpec(
        name="ntm_substrate_inert",
        kind=ConstraintKind.VOID,
        description="NTM geometry calls no substrate operator: its stock LSTM controller has no single-operator form, so off digital the substrate changes only the energy model (NCA is wired, TODO90 B10)",
        predicate=or_(
            not_(eq(var("geometry"), const("ntm"))),
            eq(var("substrate"), const("digital")),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Dynamics-Credit: diffusion blocks gradient/backprop
    ConstraintSpec(
        name="diffusion_dynamics_credit",
        kind=ConstraintKind.VOID,
        description="Diffusion dynamics produce non-differentiable state; gradient/backprop credit unsupported",
        predicate=not_(
            and_(
                eq(var("dynamics"), const("diffusion")),
                in_(var("credit"), const(["gradient", "backprop"])),
            )
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Dynamics-Credit: diffusion's integrator leaves no layered chain for the
    # FA contract to span, so RandomProjectionsCredit raises (measured
    # 2026-11-13, TODO91 S6: recurrent + diffusion + random_projections ->
    # "layered FA contract would return all-zero pseudo-gradient").
    ConstraintSpec(
        name="diffusion_dynamics_random_projections",
        kind=ConstraintKind.VOID,
        description="Diffusion dynamics leave no layered FA chain; random-projections credit cannot chain",
        predicate=not_(
            and_(
                eq(var("dynamics"), const("diffusion")),
                eq(var("credit"), const("random_projections")),
            )
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Geometry-Credit: routing mixes top-k experts through a gate, so it is
    # not a layered linear chain. RandomProjectionsCredit walks one layered
    # chain for its fixed feedback, finds no pairing on routing's 31 weights
    # and returns all-zero pseudo-gradients (measured 2026-12-15, digits /
    # routing / random_projections: "layered FA contract would return
    # all-zero pseudo-gradient for 31 weights"). The credit refuses the box
    # itself, so the declared space refuses it by name.
    ConstraintSpec(
        name="routing_geometry_random_projections",
        kind=ConstraintKind.VOID,
        description=(
            "A gated mixture of experts has no layered chain for the "
            "random-projections FA contract to span"
        ),
        predicate=not_(
            and_(
                eq(var("geometry"), const("routing")),
                eq(var("credit"), const("random_projections")),
            )
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Plasticity-Credit: a readout-replacing ψ law computes the logits itself,
    # so the geometry's output projection never enters the loss graph and the
    # gradient credit's reachability contract refuses the cell (measured
    # 2026-11-13, TODO91 S6).
    ConstraintSpec(
        name="readout_replacing_plasticity_gradient_credit",
        kind=ConstraintKind.VOID,
        description=(
            "Readout-replacing plasticity ("
            + ", ".join(READOUT_REPLACING_PLASTICITIES)
            + ") leaves the geometry readout unused, so gradient credit cannot reach it"
        ),
        predicate=not_(
            and_(
                in_(var("plasticity"), const(list(READOUT_REPLACING_PLASTICITIES))),
                in_(var("credit"), const(["gradient", "backprop"])),
            )
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Dynamics-Geometry: diffusion requires recurrent geometry
    ConstraintSpec(
        name="diffusion_dynamics_geometry",
        kind=ConstraintKind.VOID,
        description="Diffusion dynamics requires recurrent geometry",
        predicate=or_(
            not_(eq(var("dynamics"), const("diffusion"))),
            in_(var("geometry"), const("recurrent")),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Dynamics-Credit: diffusion settles one batch; a time-major credit asks
    # the composer for a sequence geometry, which unrolls a second time axis.
    ConstraintSpec(
        name="diffusion_dynamics_sequence_credit",
        kind=ConstraintKind.VOID,
        description=(
            "Diffusion dynamics settle one batch; a time-major credit ("
            + ", ".join(_sequence_credits())
            + ") requires a sequence geometry"
        ),
        predicate=or_(
            not_(eq(var("dynamics"), const("diffusion"))),
            not_in(var("credit"), const(list(_sequence_credits()))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Dynamics-Credit: spike_integration needs temporal trace or target inversion credit
    ConstraintSpec(
        name="spike_integration_credit",
        kind=ConstraintKind.VOID,
        description="Spike integration dynamics requires temporal trace or target inversion credit",
        predicate=or_(
            not_(eq(var("dynamics"), const("spike_integration"))),
            in_(var("credit"), const(sorted(SPIKE_INTEGRATION_CREDITS))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Dynamics-Credit: predictive settling needs compatible credit
    ConstraintSpec(
        name="predictive_settling_credit",
        kind=ConstraintKind.VOID,
        description="Predictive settling/error predictive coding dynamics requires thermodynamic_contrast, local_goodness, or forward_only credit",
        predicate=or_(
            not_(
                in_(
                    var("dynamics"),
                    const(["predictive_settling", "error_predictive_coding"]),
                )
            ),
            in_(var("credit"), const(sorted(PREDICTIVE_SETTLING_CREDITS))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Dynamics-Credit-Geometry: pc_alm needs its credit family AND a layered
    # geometry. Both sets are the tables ``SystemConfig.validate`` reads.
    ConstraintSpec(
        name="pc_alm_dynamics",
        kind=ConstraintKind.VOID,
        description=(
            "PC-ALM dynamics requires one of "
            + ", ".join(sorted(PC_ALM_CREDITS))
            + " credit and one of "
            + ", ".join(sorted(PC_ALM_GEOMETRIES))
            + " geometry"
        ),
        predicate=and_(
            or_(
                not_(eq(var("dynamics"), const("pc_alm"))),
                in_(var("credit"), const(sorted(PC_ALM_CREDITS))),
            ),
            or_(
                not_(eq(var("dynamics"), const("pc_alm"))),
                in_(var("geometry"), const(sorted(PC_ALM_GEOMETRIES))),
            ),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Geometry: residual connections only on feedforward
    ConstraintSpec(
        name="residual_connections",
        kind=ConstraintKind.VOID,
        description="Residual connections (residual=True) require feedforward geometry",
        predicate=or_(
            not_(has_key(var("params"), const("residual"))),
            eq(var("geometry"), const("feedforward")),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Geometry-Dynamics-Credit: NCA with instantaneous dynamics is incompatible
    # with credits that assume sample-mode activations (NCA uses cell-mode [B*H*W, C]).
    # ``target_inversion`` is absent: its target folds back to cell rows
    # (``_fold_cell_targets``), measured in TODO89 T10. The credit list is the
    # ontology's declared set (TODO90 B9): a runtime refusal and a registry row
    # cannot disagree, because both read ``NCA_CELL_MODE_CREDITS``.
    *(
        ConstraintSpec(
            name=f"nca_instantaneous_{credit}",
            kind=ConstraintKind.VOID,
            description=(
                "NCA geometry with instantaneous dynamics incompatible with "
                f"{credit} credit (cell-mode activations)"
            ),
            predicate=not_(
                and_(
                    eq(var("geometry"), const("nca")),
                    eq(var("dynamics"), const("instantaneous")),
                    eq(var("credit"), const(credit)),
                )
            ),
            proof_kind=ProofKind.TYPE_MISMATCH,
            origin="DECLARED",
        )
        for credit in NCA_CELL_MODE_CREDITS
    ),
    # Geometry-Dynamics-Credit: the rule once named nine non-layered geometries;
    # the stores now hold PASS gradient cells for all of them including tile
    # (t3_credit_breadth.py; attention 0.9472, spatial_lattice 0.9361, tile 0.9234
    # in t3_credit_gap_sweep.py). Constraint retired — all non-layered geometries
    # now measured with instantaneous + gradient/backprop.
    # Credit-Dynamics: thermodynamic contrast needs energy/PC-family/lazy/pc_alm/diffusion dynamics
    ConstraintSpec(
        name="thermodynamic_contrast_dynamics",
        kind=ConstraintKind.VOID,
        description=(
            "Thermodynamic contrast/equilibrium credit ("
            + ", ".join(sorted(THERMO_CREDITS))
            + ") requires one of "
            + ", ".join(sorted(THERMO_CREDIT_DYNAMICS))
            + " dynamics"
        ),
        predicate=or_(
            not_in(var("credit"), const(sorted(THERMO_CREDITS))),
            in_(var("dynamics"), const(sorted(THERMO_CREDIT_DYNAMICS))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Dynamics: pc_alm credit reads dual_vars written only by PCALMDynamics;
    # with any other dynamics the dual variables are absent and the credit
    # degenerates to zero updates (chance-level performance).
    ConstraintSpec(
        name="pc_alm_credit_dynamics",
        kind=ConstraintKind.VOID,
        description=(
            "PC-ALM credit ("
            + ", ".join(sorted(PC_ALM_DUAL_CREDITS))
            + ") requires one of "
            + ", ".join(sorted(PC_ALM_CREDIT_DYNAMICS))
            + " dynamics (the dual-variables carrier)"
        ),
        predicate=or_(
            not_in(var("credit"), const(sorted(PC_ALM_DUAL_CREDITS))),
            in_(var("dynamics"), const(sorted(PC_ALM_CREDIT_DYNAMICS))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Dynamics: the estimator family evaluates the geometry's forward
    # closure at (x, y) and never reads the settled state. Measured
    # 2026-12-16: forward_tangent on recurrent+instantaneous and
    # recurrent+diffusion gives bit-identical pseudo-gradients, so a settling
    # dynamics is inert in the estimator update. The family declares its
    # compatibility: instantaneous only.
    ConstraintSpec(
        name="estimator_credit_requires_instantaneous_dynamics",
        kind=ConstraintKind.VOID,
        description=(
            "Estimator credits ("
            + ", ".join(sorted(ESTIMATOR_CREDITS))
            + ") evaluate the geometry forward and ignore the settle; only "
            + ", ".join(sorted(INSTANTANEOUS_DYNAMICS))
            + " dynamics is compatible"
        ),
        predicate=or_(
            not_in(var("credit"), const(sorted(ESTIMATOR_CREDITS))),
            in_(var("dynamics"), const(sorted(INSTANTANEOUS_DYNAMICS))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Dynamics: the settle-aware estimator reads the FREE state's
    # settled activation stack; a settling dynamics is the only source of
    # that state.
    ConstraintSpec(
        name="settle_aware_credit_requires_settling_dynamics",
        kind=ConstraintKind.VOID,
        description=(
            "The settle-aware estimator ("
            + ", ".join(sorted(SETTLE_AWARE_CREDITS))
            + ") reads a settled FREE state; it requires one of "
            + ", ".join(sorted(SETTLING_DYNAMICS))
            + " dynamics"
        ),
        predicate=or_(
            not_in(var("credit"), const(sorted(SETTLE_AWARE_CREDITS))),
            in_(var("dynamics"), const(sorted(SETTLING_DYNAMICS))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Dynamics: the diffusion estimator solves the Langevin drift's
    # stationary mean; only the diffusion dynamics owns that fixed point.
    ConstraintSpec(
        name="diffusion_estimator_credit_requires_diffusion_dynamics",
        kind=ConstraintKind.VOID,
        description=(
            "The diffusion estimator ("
            + ", ".join(sorted(DIFFUSION_ESTIMATOR_CREDITS))
            + ") solves the Langevin stationary mean; it requires one of "
            + ", ".join(sorted(DIFFUSION_ESTIMATOR_DYNAMICS))
            + " dynamics"
        ),
        predicate=or_(
            not_in(var("credit"), const(sorted(DIFFUSION_ESTIMATOR_CREDITS))),
            in_(var("dynamics"), const(sorted(DIFFUSION_ESTIMATOR_DYNAMICS))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Dynamics: the FF goodness contrast is a *local* rule — its
    # pseudo-gradient is ∂(G_free − G_nudged)/∂W at the settled activities.
    # Differentiated through an unrolled energy settle it stops being local:
    # the graph is W^N (N relaxation steps), so the direction is dominated by
    # the deep-chain term and the cell diverges. Measured 2026-11-12, mnist /
    # feedforward / local_goodness / adam, 3 epochs: instantaneous 0.9628,
    # energy_minimization 0.0892 with free loss 1.87 -> 289.5 -> 2.1e5
    # (G19/TODO88 N9). The same unroll argument covers the other multi-step
    # settles; each is voided when it is measured, not by inference.
    ConstraintSpec(
        name="local_goodness_energy_minimization",
        kind=ConstraintKind.VOID,
        description=(
            "Forward-Forward goodness credit is not layer-local on "
            "energy_minimization: differentiating the contrast through an "
            "unrolled settle reads activities outside the layer's own state"
        ),
        predicate=or_(
            not_(in_(var("credit"), const(["local_goodness", "forward_only"]))),
            not_(eq(var("dynamics"), const("energy_minimization"))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Substrate-Dynamics: neuromorphic substrate needs temporal dynamics
    ConstraintSpec(
        name="neuromorphic_substrate_dynamics",
        kind=ConstraintKind.VOID,
        description="Neuromorphic substrate requires temporal dynamics (spike_integration, energy_minimization, or diffusion)",
        predicate=or_(
            not_(eq(var("substrate"), const("neuromorphic"))),
            in_(
                var("dynamics"),
                const(["spike_integration", "energy_minimization", "diffusion"]),
            ),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Substrate-Arithmetic: a complex substrate over real weights is the real
    # matmul. ``(a+bi)(c+di)`` with ``b=d=0`` is ``ac``, and every topology in
    # the registry holds real weights, so the operator reproduces digital to the
    # bit. Measured 2026-11-13 (TODO90 B10): feedforward and nca are
    # bit-identical on complex and digital; 279 stored complex cells cannot
    # count as substrate breadth.
    ConstraintSpec(
        name="complex_substrate_real_compute",
        kind=ConstraintKind.VOID,
        description="Complex substrate computes the digital matmul on real weights, so a real-valued cell cannot measure its physics",
        predicate=not_(eq(var("substrate"), const("complex"))),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Substrate-Dynamics: quantum substrate needs compatible dynamics
    ConstraintSpec(
        name="quantum_substrate_dynamics",
        kind=ConstraintKind.VOID,
        description="Quantum substrate requires energy_minimization, instantaneous, or diffusion dynamics",
        predicate=or_(
            not_(eq(var("substrate"), const("quantum"))),
            in_(var("dynamics"), const(sorted(QUANTUM_DYNAMICS))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Substrate-Dynamics: ternary substrate incompatible with pc_alm
    ConstraintSpec(
        name="ternary_substrate_dynamics",
        kind=ConstraintKind.VOID,
        description="Ternary substrate weight quantization causes numerical instability with pc_alm dynamics",
        predicate=or_(
            not_(eq(var("substrate"), const("ternary"))),
            not_(eq(var("dynamics"), const("pc_alm"))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Substrate-Geometry-Dynamics: sparse substrate with recurrent + energy_minimization
    # causes numerical instability (non-finite metrics)
    ConstraintSpec(
        name="sparse_recurrent_energy_minimization",
        kind=ConstraintKind.VOID,
        description="Sparse substrate with recurrent geometry and energy_minimization dynamics causes numerical instability",
        predicate=not_(
            and_(
                eq(var("substrate"), const("sparse")),
                eq(var("geometry"), const("recurrent")),
                eq(var("dynamics"), const("energy_minimization")),
            )
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Geometry: the credits that read a dense Linear stack need
    # feedforward geometry. ``LOCAL_STACK_CREDITS``/``LOCAL_STACK_GEOMETRIES``
    # are the tables the runtime validator reads (TODO94 R1).
    ConstraintSpec(
        name="local_contrastive_geometry",
        kind=ConstraintKind.VOID,
        description=(
            "Credits that read the layer stack ("
            + ", ".join(sorted(LOCAL_STACK_CREDITS))
            + ") require one of "
            + ", ".join(sorted(LOCAL_STACK_GEOMETRIES))
            + " geometry"
        ),
        predicate=or_(
            not_in(var("credit"), const(sorted(LOCAL_STACK_CREDITS))),
            in_(var("geometry"), const(sorted(LOCAL_STACK_GEOMETRIES))),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Geometry: the hybrid dispatches a trunk and a head by layer
    # index; its boundary is a dense stack's Linear output, not a cell/graph.
    ConstraintSpec(
        name="hybrid_geometry",
        kind=ConstraintKind.VOID,
        description="Hybrid credit requires a feedforward layer stack (split at a Linear)",
        predicate=or_(
            not_(eq(var("credit"), const("hybrid"))),
            eq(var("geometry"), const("feedforward")),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Geometry: attention geometry refuses the credits whose per-head
    # shape the multi-head mix breaks (``ATTENTION_INCOMPATIBLE_CREDITS``).
    ConstraintSpec(
        name="attention_geometry_compatibility",
        kind=ConstraintKind.VOID,
        description=(
            "Attention geometry incompatible with "
            + ", ".join(sorted(ATTENTION_INCOMPATIBLE_CREDITS))
            + " credit (shape mismatch in multi-head attention)"
        ),
        predicate=or_(
            not_(eq(var("geometry"), const("attention"))),
            not_in(
                var("credit"),
                const(sorted(ATTENTION_INCOMPATIBLE_CREDITS)),
            ),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Geometry: the transformer's activation chain pairs each weight
    # with the act it consumes, not the act it produces — the credits that
    # need the (pre, post) pair have no partner act there.
    ConstraintSpec(
        name="transformer_pairing_credit",
        kind=ConstraintKind.VOID,
        description=(
            "Causal transformer incompatible with "
            + ", ".join(sorted(TRANSFORMER_UNPAIRED_CREDITS))
            + " credit (no post-activation to pair)"
        ),
        predicate=or_(
            not_(eq(var("geometry"), const("causal_transformer"))),
            not_in(
                var("credit"),
                const(sorted(TRANSFORMER_UNPAIRED_CREDITS)),
            ),
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit-Geometry: feedback alignment needs a layered activation chain.
    # B_k spans two consecutive act widths, so each weight's error width must
    # be the next act's width. A spatial (conv, attention, spatial_lattice) or
    # memory (NTM) act stack breaks that: the layered contract returns all-zero
    # pseudo-gradients for every weight (measured on digits 8x8: conv 5,
    # attention 38, spatial_lattice 98, ntm 7 weights), so the cell cannot
    # train. NCA is *not* listed: its sample-mode readout has a declared cell
    # fold (`NcaGeometry.cell_readout_shape`), measured in TODO89 T9.
    ConstraintSpec(
        name="random_projections_layered_geometry",
        kind=ConstraintKind.VOID,
        description=(
            "Feedback alignment requires a width-aligned layered act chain; "
            "attention, spatial_lattice, conv and ntm have none "
            "(all-zero pseudo-gradients)"
        ),
        predicate=not_(
            and_(
                eq(var("credit"), const("random_projections")),
                in_(
                    var("geometry"),
                    const([
                        "attention",
                        "spatial_lattice",
                        "conv",
                        "ntm",
                    ]),
                ),
            )
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    # Credit: gradient/backprop with beta >= 1.0 has zero pseudo-gradient
    ConstraintSpec(
        name="gradient_credit_beta_clamp",
        kind=ConstraintKind.VOID,
        description="Gradient/backprop credit with beta >= 1.0 has zero pseudo-gradient",
        predicate=not_(
            and_(
                in_(var("credit"), const(["gradient", "backprop"])),
                ge(var("params.beta"), const(1.0)),
            )
        ),
        proof_kind=ProofKind.TYPE_MISMATCH,
        origin="DECLARED",
    ),
    ConstraintSpec(
        name="max_hidden_dim",
        kind=ConstraintKind.VOID,
        description="Hidden dimension exceeds hardware limits",
        predicate=le(var("params.hidden_dim"), const(8192)),
        proof_kind=ProofKind.RESOURCE,
        origin="DECLARED",
    ),
    ConstraintSpec(
        name="max_layers",
        kind=ConstraintKind.VOID,
        description="Layer count exceeds hardware limits",
        predicate=le(var("params.num_layers"), const(64)),
        proof_kind=ProofKind.RESOURCE,
        origin="DECLARED",
    ),
    ConstraintSpec(
        name="max_steps",
        kind=ConstraintKind.VOID,
        description="Settling steps exceed budget",
        predicate=le(var("params.max_steps"), const(1000)),
        proof_kind=ProofKind.RESOURCE,
        origin="DECLARED",
    ),
    # Hard constraints (enforced at S4/S6 — resource/budget limits)
    ConstraintSpec(
        name="gpu_memory_budget",
        kind=ConstraintKind.HARD,
        description="Model must fit in GPU memory",
        predicate=le(var("estimated_gpu_memory_gb"), var("max_gpu_memory_gb")),
        params={"max_gpu_memory_gb": 80},
        proof_kind=ProofKind.RESOURCE,
        origin="DECLARED",
    ),
    ConstraintSpec(
        name="training_time_budget",
        kind=ConstraintKind.HARD,
        description="Training must complete within time budget",
        predicate=le(var("estimated_hours"), var("max_hours")),
        params={"max_hours": 24},
        proof_kind=ProofKind.RESOURCE,
        origin="DECLARED",
    ),
    ConstraintSpec(
        name="fidelity_schedule_consistency",
        kind=ConstraintKind.HARD,
        description="L2 fidelity requires n_seeds >= 5",
        predicate=implies(
            eq(var("fidelity"), const("L2")), ge(var("n_seeds"), const(5))
        ),
        proof_kind=ProofKind.LOGICAL,
        origin="DECLARED",
    ),
    # Fairness constraints (R25: param-budget 25% tolerance)
    ConstraintSpec(
        name="param_budget_fairness",
        kind=ConstraintKind.FAIRNESS,
        description="Param budget tolerance 25% for fair comparison across axes",
        predicate=le(
            var("param_count"),
            mul(var("param_budget"), const(1.0 + PARAM_BUDGET_TOLERANCE)),
        ),
        params={"tolerance": PARAM_BUDGET_TOLERANCE},
        proof_kind=ProofKind.RESOURCE,
        origin="DECLARED",
    ),
    # Operating point constraints (R66)
    ConstraintSpec(
        name="operating_point_min_seeds",
        kind=ConstraintKind.OPERATING_POINT,
        description="Minimum seeds per operating point for statistical validity",
        predicate=ge(var("n_seeds"), const(3)),
        params={"min_seeds": 3},
        proof_kind=ProofKind.RESOURCE,
        origin="APPLY_CONSTRAINTS",
    ),
    ConstraintSpec(
        name="operating_point_max_epochs",
        kind=ConstraintKind.OPERATING_POINT,
        description="Maximum epochs per operating point to prevent overfitting",
        predicate=le(var("epochs"), const(100)),
        params={"max_epochs": 100},
        proof_kind=ProofKind.RESOURCE,
        origin="APPLY_CONSTRAINTS",
    ),
    # apply_constraints derived constraints (from legacy apply_constraints())
    ConstraintSpec(
        name="apply_constraints_max_hidden",
        kind=ConstraintKind.HARD,
        description="Max hidden dim from apply_constraints",
        predicate=le(var("params.hidden_dim"), const(4096)),
        proof_kind=ProofKind.RESOURCE,
        origin="APPLY_CONSTRAINTS",
    ),
    ConstraintSpec(
        name="apply_constraints_max_layers",
        kind=ConstraintKind.HARD,
        description="Max layers from apply_constraints",
        predicate=le(var("params.num_layers"), const(32)),
        proof_kind=ProofKind.RESOURCE,
        origin="APPLY_CONSTRAINTS",
    ),
    ConstraintSpec(
        name="apply_constraints_max_steps",
        kind=ConstraintKind.HARD,
        description="Max settling steps from apply_constraints",
        predicate=le(var("params.max_steps"), const(500)),
        proof_kind=ProofKind.RESOURCE,
        origin="APPLY_CONSTRAINTS",
    ),
]


# =============================================================================
# PRIORS — Gate 1/2: dynamics settling steps + geometry sizes (Appendix IV)
# =============================================================================

PRIORS = [
    # Dynamics settling step priors: the base declaration in
    # ontology/dynamics/_dynamics.py reads `dynamics_step_size_default`; the two
    # rows below override it where the settle step has been calibrated.
    PriorSpec(
        name="dynamics_step_size_default",
        distribution="log_uniform",
        params={"low": 0.001, "high": 1.0, "center": SETTLE_STEP_DEFAULT},
        description="Default dynamics settling step size (the factory's declaration, TODO119)",
        confidence=0.6,
    ),
    PriorSpec(
        name="dynamics_step_size_diffusion",
        distribution="log_uniform",
        params={
            "low": 0.0001,
            "high": 0.01,
            "center": settle_step_default("diffusion"),
        },
        description="Dynamics settling step size for diffusion (the factory's declaration)",
        confidence=0.85,
    ),
    PriorSpec(
        name="dynamics_step_size_predictive_settling",
        distribution="log_uniform",
        params={
            "low": 0.001,
            "high": 0.1,
            "center": settle_step_default("predictive_settling"),
        },
        description="Dynamics settling step size for predictive_settling (the factory's declaration)",
        confidence=0.85,
    ),
    # Harvested geometry size priors: without a prior the unswept value
    # resolved to the domain edge (an 8-unit, 1-layer network).
    PriorSpec(
        name="hidden_width",
        distribution="log_uniform",
        params={"low": 16.0, "high": 256.0, "center": 64.0},
        description="Default geometry width",
        confidence=0.6,
    ),
    PriorSpec(
        name="hidden_depth",
        distribution="log_uniform",
        params={"low": 1.0, "high": 4.0, "center": 2.0},
        description="Default geometry depth",
        confidence=0.6,
    ),
]


# =============================================================================
# POLICIES — Gate 1/2: eight-policy catalog (abc3 §5.3)
# =============================================================================

POLICIES = [
    PolicySpec(
        name="stratified_random",
        kind=PolicyKind.STRATIFIED_RANDOM,
        description="Stratified random sampling across 6 axes for coverage",
        params={"per_stratum": 50},
    ),
    PolicySpec(
        name="round_robin_grid",
        kind=PolicyKind.ROUND_ROBIN_GRID,
        description="Round-robin grid traversal for systematic enumeration",
        params={},
    ),
    PolicySpec(
        name="uniform_random",
        kind=PolicyKind.UNIFORM_RANDOM,
        description="Uniform random sampling over all candidates",
        params={},
    ),
    PolicySpec(
        name="model_based_tpe",
        kind=PolicyKind.MODEL_BASED,
        description="Model-based optimization using Optuna TPE sampler",
        params={"sampler": "tpe", "n_startup_trials": 10},
    ),
    PolicySpec(
        name="model_based_gp",
        kind=PolicyKind.MODEL_BASED,
        description="Model-based optimization using Optuna GP sampler",
        params={"sampler": "gp", "n_startup_trials": 10},
    ),
    PolicySpec(
        name="evolution",
        kind=PolicyKind.EVOLUTION,
        description="Evolutionary search with mutation and crossover",
        params={"population_size": 20, "mutation_rate": 0.1, "crossover_rate": 0.5},
    ),
    PolicySpec(
        name="synthesis",
        kind=PolicyKind.SYNTHESIS,
        description="Synthesis of multiple policies with weighted combination",
        params={"weights": [1.0, 1.0, 1.0, 1.0]},
    ),
    PolicySpec(
        name="strategy_progression",
        kind=PolicyKind.STRATEGY_PROGRESSION,
        description="Progressive strategy: exploration → exploitation → refinement",
        params={},
    ),
    PolicySpec(
        name="trainer_driven",
        kind=PolicyKind.TRAINER_DRIVEN,
        description="Trainer-driven proposals from external learned policy",
        params={},
    ),
]


# =============================================================================
# STAGES — S1-S11 canonical pipeline stages (TODO43 §3.0 / abc3 §5.1)
# =============================================================================


# Convert execution StageSpec to registry StageSpec
def _convert_stage_spec(exec_stage: Any) -> StageSpec:
    """Convert execution.stage.StageSpec to schema.registries.StageSpec."""
    return StageSpec(
        stage_id=exec_stage.stage_id,
        name=exec_stage.name,  # Canonical ID
        display_name=exec_stage.display_name,
        description=exec_stage.description,
        required_fidelity=exec_stage.required_fidelity,
        min_n_seeds=exec_stage.min_n_seeds,
        gate=exec_stage.gate,
        params=exec_stage.params,
    )


# Import STAGE_SPECS after defining conversion

STAGES = [_convert_stage_spec(s) for s in EXEC_STAGE_SPECS]


CAPABILITIES = [
    CapabilitySpec(
        capability_id="C1",
        name="C1",
        kind=CapabilityKind.CORE,
        display_name="Six-axis coordinate space",
        description="Full Substrate×Geometry×Dynamics×Plasticity×Credit×Update coordinate space",
        required=True,
        stage="S1_FRAME",
        owner="schema",
        verifying_test="tests/property/test_experiment_registries_wiring_lock.py::test_all_registries_dict_completeness",
        flags=("axis", "coordinate"),
    ),
    CapabilitySpec(
        capability_id="C2",
        name="C2",
        kind=CapabilityKind.CORE,
        display_name="Unified record schema",
        description="Single record schema with four identity sections and three identity keys",
        required=True,
        stage="S2_SPACE",
        owner="schema",
        verifying_test="tests/property/test_dynamics_wiring_lock.py::test_registry_classes_round_trip_to_spec_from_spec",
        flags=("schema", "record"),
    ),
    CapabilitySpec(
        capability_id="C3",
        name="C3",
        kind=CapabilityKind.CORE,
        display_name="Content-addressed records",
        description="Records identified by content hash (record_id)",
        required=True,
        stage="S8_RECORD",
        owner="store",
        verifying_test="tests/property/test_atomic_append_kill_proof.py::TestAtomicAppendKillProof::test_append_with_artifacts_atomic_on_exception",
        flags=("content_addressed", "dedup"),
    ),
    CapabilitySpec(
        capability_id="C4",
        name="C4",
        kind=CapabilityKind.CORE,
        display_name="Measurement key deduplication",
        description="Unique measurement_key prevents duplicate evaluations",
        required=True,
        stage="S8_RECORD",
        owner="store",
        verifying_test="tests/property/test_atomic_append_kill_proof.py::TestAtomicAppendKillProof::test_append_with_artifacts_atomic_on_duplicate_measurement",
        flags=("dedup", "measurement_key"),
    ),
    CapabilitySpec(
        capability_id="C5",
        name="C5",
        kind=CapabilityKind.CORE,
        display_name="Cell key grouping",
        description="cell_key groups repeated evaluations of same coordinate",
        required=True,
        stage="S2_SPACE",
        owner="schema",
        verifying_test="tests/property/test_atomic_append_kill_proof.py::TestAtomicAppendKillProof::test_concurrent_append_dedup_by_measurement_key",
        flags=("cell_key", "replication"),
    ),
    CapabilitySpec(
        capability_id="C6",
        name="C6",
        kind=CapabilityKind.CORE,
        display_name="Schema versioning",
        description="Append-only schema evolution with UnknownField preservation",
        required=True,
        stage="S1_FRAME",
        owner="schema",
        verifying_test="tests/property/test_experiment_registries_wiring_lock.py::test_registry_integrity_checks_pass",
        flags=("versioning", "unknown_field"),
    ),
    CapabilitySpec(
        capability_id="C7",
        name="C7",
        kind=CapabilityKind.CORE,
        display_name="Legality engine",
        description="Predicate-based constraint engine with void/defect classification",
        required=True,
        stage="S4_GATE",
        owner="legality",
        verifying_test="tests/property/test_legality_boundary_lock.py",
        flags=("legality", "void", "defect"),
    ),
    CapabilitySpec(
        capability_id="C8",
        name="C8",
        kind=CapabilityKind.CORE,
        display_name="S1-S11 pipeline",
        description="Eleven-stage pipeline with wrapper obligations",
        required=True,
        stage="S1_FRAME",
        owner="pipeline",
        verifying_test="tests/acceptance/test_unified_kernel.py::TestU1_SynthesisPolicyPipeline::test_u1_synthesis_policy_end_to_end",
        flags=("pipeline", "stages"),
    ),
    CapabilitySpec(
        capability_id="C9",
        name="C9",
        kind=CapabilityKind.CORE,
        display_name="Eight-policy catalog",
        description="StratifiedRandom, RoundRobinGrid, UniformRandom, ModelBased, Evolution, Synthesis, StrategyProgression, TrainerDriven",
        required=True,
        stage="S3_SCHEDULE",
        owner="policy",
        verifying_test="tests/property/test_sampler_lock.py::TestTheRunReachesThePolicy::test_the_spec_reaches_a_learning_policy",
        flags=("policy", "catalog"),
    ),
    CapabilitySpec(
        capability_id="C10",
        name="C10",
        kind=CapabilityKind.CORE,
        display_name="Evidence-driven allocation",
        description="Non-uniform compute allocation with divergence/stagnation detection",
        required=True,
        stage="S10_DECIDE",
        owner="allocator",
        verifying_test="tests/property/test_allocator_promotion.py::TestEvidenceDrivenAllocation::test_first_observation_nominates_next_fidelity",
        flags=("allocation", "evidence_driven"),
    ),
    CapabilitySpec(
        capability_id="C11",
        name="C11",
        kind=CapabilityKind.CORE,
        display_name="Replay and resume",
        description="Deterministic replay via replay_hash; resume via measurement_key",
        required=True,
        stage="S6_TRAIN",
        owner="replay",
        verifying_test="tests/property/test_atomic_append_kill_proof.py::TestAtomicAppendKillProof::test_monotonic_seq_across_concurrent_writes",
        flags=("replay", "resume"),
    ),
    CapabilitySpec(
        capability_id="C12",
        name="C12",
        kind=CapabilityKind.CORE,
        display_name="Three-tier status model",
        description="Observations, Assessments (procedure-versioned), Derived Claims",
        required=True,
        stage="S7_MEASURE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestClaimPredicates::test_claim_eligible_requires_l2_fidelity",
        flags=("status", "three_tier"),
    ),
    CapabilitySpec(
        capability_id="C13",
        name="C13",
        kind=CapabilityKind.CORE,
        display_name="Claim eligibility predicates",
        description="Pure query predicates for claim_eligible, promoted, beats_baseline",
        required=True,
        stage="S7_MEASURE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestClaimPredicates::test_claim_eligible_requires_pass_verdict",
        flags=("claims", "predicates"),
    ),
    CapabilitySpec(
        capability_id="C14",
        name="C14",
        kind=CapabilityKind.CORE,
        display_name="Failure intelligence",
        description="FailureCause taxonomy, clustering, reproducer emission",
        required=True,
        stage="S7_MEASURE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestAlertPredicates::test_alert_on_divergence",
        flags=("failure", "clustering"),
    ),
    CapabilitySpec(
        capability_id="C15",
        name="C15",
        kind=CapabilityKind.CORE,
        display_name="Unified artifact storage",
        description="Atomic record+artifact transactions in DuckDB",
        required=True,
        stage="S8_RECORD",
        owner="artifacts",
        verifying_test="tests/property/test_atomic_append_kill_proof.py::TestAtomicAppendKillProof::test_kill_during_atomic_append_no_partial_state",
        flags=("artifacts", "atomic"),
    ),
    CapabilitySpec(
        capability_id="C16",
        name="C16",
        kind=CapabilityKind.CORE,
        display_name="Vector retrieval",
        description="Brute-force cosine/dot + optional HNSW via vss",
        required=True,
        stage="S8_RECORD",
        owner="store",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestStoreIntegration::test_store_supports_vector_index",
        flags=("vector", "vss_optional"),
    ),
    CapabilitySpec(
        capability_id="C17",
        name="C17",
        kind=CapabilityKind.CORE,
        display_name="Prior registry",
        description="Dynamics settling steps + geometry sizes as PriorSpec data",
        required=True,
        stage="S1_FRAME",
        owner="priors",
        verifying_test="tests/property/test_active_space_lock.py::test_every_declared_prior_resolves",
        flags=("priors",),
    ),
    CapabilitySpec(
        capability_id="C18",
        name="C18",
        kind=CapabilityKind.CORE,
        display_name="Surrogate policy wrapper",
        description="EI/EHVI/UCB/PI/LOG_EI over any base Policy",
        required=True,
        stage="S5_COMPOSE",
        owner="learning",
        verifying_test="tests/property/test_wp10_learning_integration_lock.py::TestSurrogateStoreWiring::test_training_split_excludes_calibration_test",
        flags=("surrogate", "acquisition"),
    ),
    CapabilitySpec(
        capability_id="C19",
        name="C19",
        kind=CapabilityKind.CORE,
        display_name="I(C,U) metamodel",
        description="Input-conditional uncertainty metamodel with leakage guard",
        required=True,
        stage="S5_COMPOSE",
        owner="learning",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestDataSplitProtocol::test_leakage_detection_calibration_in_training",
        flags=("icu", "leakage_guard"),
    ),
    CapabilitySpec(
        capability_id="C20",
        name="C20",
        kind=CapabilityKind.CORE,
        display_name="Reasoning records",
        description="Hypothesis/literature records with provenance linkage",
        required=True,
        stage="S1_FRAME",
        owner="learning",
        verifying_test="tests/property/test_scientific_validity_protocol_lock.py::TestDataOriginAndTransferProvenance::test_provenance_roundtrip",
        flags=("reasoning", "provenance"),
    ),
    CapabilitySpec(
        capability_id="C21",
        name="C21",
        kind=CapabilityKind.ACCELERATION,
        display_name="torch.compile settle loop",
        description="Compiled settle loop for digital substrate (2x speedup)",
        required=False,
        stage="S6_TRAIN",
        owner="dynamics",
        verifying_test="tests/integration/test_compiled_settle.py",
        flags=("compilation", "experimental"),
    ),
    CapabilitySpec(
        capability_id="C22",
        name="C22",
        kind=CapabilityKind.ACCELERATION,
        display_name="Gradient checkpointing",
        description="Memory-compute tradeoff for deep settling",
        required=False,
        stage="S6_TRAIN",
        owner="dynamics",
        verifying_test="tests/property/test_settle_driver_lock.py::test_gradient_checkpointing_memory",
        flags=("checkpointing", "memory"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="gradient checkpointing: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C23",
        name="C23",
        kind=CapabilityKind.ACCELERATION,
        display_name="Gain control homeostasis",
        description="μPC-style unit RMS and spectral renormalization",
        required=False,
        stage="S6_TRAIN",
        owner="dynamics",
        verifying_test="tests/property/test_settle_driver_lock.py::test_gain_control_unit_rms",
        flags=("gain_control", "homeostasis"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="gain control homeostasis: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C24",
        name="C24",
        kind=CapabilityKind.ACCELERATION,
        display_name="KV cache for transformer",
        description="Key-value cache for autoregressive generation",
        required=False,
        stage="S6_TRAIN",
        owner="geometry",
        verifying_test="tests/property/test_geometry_wiring_lock.py::test_transformer_kv_cache",
        flags=("kv_cache", "transformer"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="transformer KV cache: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C25",
        name="C25",
        kind=CapabilityKind.ACCELERATION,
        display_name="Async orchestration",
        description="asyncio.TaskGroup for concurrent evaluation",
        required=False,
        stage="S6_TRAIN",
        owner="backends",
        verifying_test="tests/property/test_experiment_registries_wiring_lock.py::test_async_backend_works",
        flags=("async", "taskgroup"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="async orchestration: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C26",
        name="C26",
        kind=CapabilityKind.SCALING,
        display_name="Multiprocess backend",
        description="Parallel evaluation via multiprocessing",
        required=False,
        stage="S6_TRAIN",
        owner="backends",
        verifying_test="tests/property/test_experiment_registries_wiring_lock.py::test_multiprocess_backend",
        flags=("multiprocess", "parallel"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="multiprocess backend: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C27",
        name="C27",
        kind=CapabilityKind.SCALING,
        display_name="Multi-GPU DDP/FSDP",
        description="Distributed data parallel and fully sharded data parallel",
        required=False,
        stage="S6_TRAIN",
        owner="backends",
        verifying_test="tests/property/test_experiment_registries_wiring_lock.py::test_ddp_fsdp_works",
        flags=("ddp", "fsdp", "gpu_only"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="multi-GPU DDP/FSDP: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C28",
        name="C28",
        kind=CapabilityKind.SCALING,
        display_name="P2P gossip cluster",
        description="Kademlia-based peer-to-peer worker coordination",
        required=False,
        stage="S6_TRAIN",
        owner="backends",
        verifying_test="tests/property/test_experiment_registries_wiring_lock.py::test_p2p_cluster_works",
        flags=("p2p", "kademlia"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="P2P gossip cluster: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C29",
        name="C29",
        kind=CapabilityKind.SCALING,
        display_name="Batch vectorization",
        description="Vectorized evaluation across batch dimension",
        required=False,
        stage="S6_TRAIN",
        owner="backends",
        verifying_test="tests/property/test_experiment_registries_wiring_lock.py::test_batch_vectorization",
        flags=("vectorization", "batch"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="batch vectorization: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C30",
        name="C30",
        kind=CapabilityKind.SCALING,
        display_name="Pipeline parallelism",
        description="Stage-wise pipeline parallelism for deep networks",
        required=False,
        stage="S6_TRAIN",
        owner="backends",
        verifying_test="tests/property/test_experiment_registries_wiring_lock.py::test_pipeline_parallelism",
        flags=("pipeline_parallel", "experimental"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="pipeline parallelism: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C31",
        name="C31",
        kind=CapabilityKind.REPRODUCIBILITY,
        display_name="Computational reproducibility",
        description="Same env reproduces numerics within tolerance",
        required=True,
        stage="S11_REPORT",
        owner="replay",
        verifying_test="tests/property/test_scientific_validity_protocol_lock.py::TestReproducibilityClasses::test_reproducibility_class_enum",
        flags=("replayable", "computational"),
    ),
    CapabilitySpec(
        capability_id="C32",
        name="C32",
        kind=CapabilityKind.REPRODUCIBILITY,
        display_name="Scientific reproducibility",
        description="Independent env reproduces reported effect",
        required=False,
        stage="S11_REPORT",
        owner="benchmarks",
        verifying_test="tests/property/test_scientific_validity_protocol_lock.py::test_scientific_reproducibility",
        flags=("scientific", "independent_env"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="scientific reproducibility: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C33",
        name="C33",
        kind=CapabilityKind.REPRODUCIBILITY,
        display_name="Reproducibility class tracking",
        description="REPLAYABLE / COMPUTATIONALLY_REPRODUCIBLE / SCIENTIFICALLY_REPRODUCIBLE",
        required=True,
        stage="S7_MEASURE",
        owner="evidence",
        verifying_test="tests/property/test_scientific_validity_protocol_lock.py::TestReproducibilityClasses::test_status_requires_reproducibility_class",
        flags=("reproducibility", "tracking"),
    ),
    CapabilitySpec(
        capability_id="C36",
        name="C36",
        kind=CapabilityKind.REPRODUCIBILITY,
        display_name="Assessment procedure versioning",
        description="Assessments carry procedure version + content hash",
        required=True,
        stage="S7_MEASURE",
        owner="evidence",
        verifying_test="tests/property/test_scientific_validity_protocol_lock.py::TestReproducibilityClasses::test_status_requires_assessment_procedure_version",
        flags=("assessment", "procedure"),
    ),
    CapabilitySpec(
        capability_id="C34",
        name="C34",
        kind=CapabilityKind.REPRODUCIBILITY,
        display_name="Data origin tags",
        description="EXPLORATION / CALIBRATION / TEST tags on every record",
        required=True,
        stage="S3_SCHEDULE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestDataSplitProtocol::test_no_leakage_clean_split",
        flags=("data_origin", "i_cu"),
    ),
    CapabilitySpec(
        capability_id="C35",
        name="C35",
        kind=CapabilityKind.REPRODUCIBILITY,
        display_name="Transfer provenance",
        description="training_tasks, transfer_source_ids, transfer_cutoff, target_task, transfer_mode",
        required=True,
        stage="S1_FRAME",
        owner="evidence",
        verifying_test="tests/property/test_scientific_validity_protocol_lock.py::TestDataOriginAndTransferProvenance::test_transfer_mode_enum",
        flags=("transfer", "provenance"),
    ),
    CapabilitySpec(
        capability_id="C37",
        name="C37",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Comparison guard",
        description="Refuses or labels unmatched cost-tier comparisons",
        required=True,
        stage="S10_DECIDE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestComparisonGuards::test_matched_cost_comparison",
        flags=("comparison", "guard"),
    ),
    CapabilitySpec(
        capability_id="C38",
        name="C38",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Stratification guard",
        description="Requires hardware_class match for walltime comparisons",
        required=True,
        stage="S10_DECIDE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestComparisonGuards::test_same_hardware_class_for_walltime",
        flags=("stratification", "hardware_class"),
    ),
    CapabilitySpec(
        capability_id="C39",
        name="C39",
        kind=CapabilityKind.GOVERNANCE,
        display_name="ICU calibration audit",
        description="Periodic calibration audit per WP5.5 #3 bounded degradation check",
        required=True,
        stage="S10_DECIDE",
        owner="learning",
        verifying_test="tests/property/test_wp10_learning_integration_lock.py::TestSurrogateStoreWiring::test_effect_size_guards",
        flags=("icu", "calibration"),
    ),
    CapabilitySpec(
        capability_id="C40",
        name="C40",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Alert predicates",
        description="Divergence, stagnation, resource exhaustion, constraint violation alerts",
        required=True,
        stage="S7_MEASURE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestAlertPredicates::test_alert_on_resource_exhaustion",
        flags=("alerts", "predicates"),
    ),
    CapabilitySpec(
        capability_id="C41",
        name="C41",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Promotion predicates",
        description="Promoted records must meet maturity and seed thresholds",
        required=True,
        stage="S10_DECIDE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestClaimPredicates::test_promoted_requires_l2_maturity",
        flags=("promotion", "maturity"),
    ),
    CapabilitySpec(
        capability_id="C42",
        name="C42",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Effect size protocol",
        description="Cohen's d with CI, p-value, task-level inference",
        required=True,
        stage="S10_DECIDE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestEffectSizeProtocol::test_effect_size_reports_cohens_d_with_ci",
        flags=("effect_size", "cohens_d"),
    ),
    CapabilitySpec(
        capability_id="C43",
        name="C43",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Budget tier system",
        description="EVAL_COUNT / FLOPS / WALLTIME / ENERGY budget tiers",
        required=True,
        stage="S3_SCHEDULE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestEffectSizeProtocol::test_budget_tier_matching_required",
        flags=("budget_tier", "comparison"),
    ),
    CapabilitySpec(
        capability_id="C44",
        name="C44",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Surface CLI profiles",
        description="Question-first, production-map, maturation, claim profiles",
        required=True,
        stage="S1_FRAME",
        owner="surface",
        verifying_test="tests/property/test_wp11_surface_lock.py::TestDocumentedCommands::test_run_profiles_canonical_stages",
        flags=("cli", "profiles"),
    ),
    CapabilitySpec(
        capability_id="C45",
        name="C45",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Service manager",
        description="Long-running services with auto-restart and webhook alerts",
        required=False,
        stage="S9_ATTRIBUTE",
        owner="operations",
        verifying_test="tests/property/test_public_surface_lock.py::test_service_manager_webhooks",
        flags=("service", "webhooks"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="service manager: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C46",
        name="C46",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Conformance harness gate",
        description="CI gate enforces capability conformance",
        required=True,
        stage="S11_REPORT",
        owner="surface",
        verifying_test="tests/property/test_conformance_harness.py::TestConformanceHarness::test_required_capabilities_have_verifying_tests",
        flags=("conformance", "ci_gate"),
    ),
    CapabilitySpec(
        capability_id="C47",
        name="C47",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Currency lock flags",
        description="Appendix-A flag projection lock tracks capability currency",
        required=True,
        stage="S11_REPORT",
        owner="surface",
        verifying_test="tests/property/test_conformance_harness.py::TestFlagProjectionLock::test_flag_projection_totality",
        flags=("currency_lock", "flags"),
    ),
    CapabilitySpec(
        capability_id="C48",
        name="C48",
        kind=CapabilityKind.GOVERNANCE,
        display_name="Synthesis policy question-first",
        description="Question-first entry profile using Synthesis policy",
        required=True,
        stage="S1_FRAME",
        owner="surface",
        verifying_test="tests/property/test_wp11_surface_lock.py::TestQuestionFirst::test_spec_shape",
        flags=("synthesis", "question_first"),
    ),
    CapabilitySpec(
        capability_id="C49",
        name="C49",
        kind=CapabilityKind.LEARNING,
        display_name="Surrogate-driven acquisition",
        description="EI/EHVI acquisition functions for efficient search",
        required=False,
        stage="S5_COMPOSE",
        owner="learning",
        verifying_test="tests/property/test_statistical_protocol_lock.py::test_surrogate_acquisition_ei",
        flags=("surrogate", "ei"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="surrogate-driven acquisition: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C50",
        name="C50",
        kind=CapabilityKind.LEARNING,
        display_name="Cross-task transfer",
        description="Transfer learning with explicit provenance",
        required=False,
        stage="S1_FRAME",
        owner="learning",
        verifying_test="tests/property/test_statistical_protocol_lock.py::test_cross_task_transfer",
        flags=("transfer", "cross_task"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="cross-task transfer: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C51",
        name="C51",
        kind=CapabilityKind.LEARNING,
        display_name="Prior single source",
        description="PRIORS registry is the single source of prior values",
        required=True,
        stage="S1_FRAME",
        owner="priors",
        verifying_test="tests/property/test_wp10_learning_integration_lock.py::TestPriorSingleSource::test_override_tables_resolve_via_registry",
        flags=("priors", "single_source"),
    ),
    CapabilitySpec(
        capability_id="C52",
        name="C52",
        kind=CapabilityKind.LEARNING,
        display_name="No global singletons",
        description="No module-level mutable state in experiment/ (K10)",
        required=True,
        stage="S1_FRAME",
        owner="kernel",
        verifying_test="tests/property/test_kernel_isolation_lock.py::TestRunScopedState::test_engine_singleton_removed",
        flags=("k10", "singletons"),
    ),
    CapabilitySpec(
        capability_id="C53",
        name="C53",
        kind=CapabilityKind.LEARNING,
        display_name="Reasoning persistence",
        description="Hypothesis/literature records persisted with provenance links",
        required=True,
        stage="S1_FRAME",
        owner="learning",
        verifying_test="tests/property/test_scientific_validity_protocol_lock.py::TestDataOriginAndTransferProvenance::test_provenance_with_data_origin",
        flags=("reasoning", "persistence"),
    ),
    CapabilitySpec(
        capability_id="C54",
        name="C54",
        kind=CapabilityKind.LEARNING,
        display_name="Warm-start from prior runs",
        description="Registered prior/surrogate sources for transfer",
        required=False,
        stage="S5_COMPOSE",
        owner="learning",
        verifying_test="tests/property/test_statistical_protocol_lock.py::test_warm_start_prior_runs",
        flags=("warm_start", "transfer"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="warm-start from prior runs: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C55",
        name="C55",
        kind=CapabilityKind.LEARNING,
        display_name="Coordinate-wide surrogate",
        description="SurrogatePolicy over any Policy, features from full Coordinate",
        required=False,
        stage="S5_COMPOSE",
        owner="learning",
        verifying_test="tests/property/test_statistical_protocol_lock.py::test_coordinate_wide_surrogate",
        flags=("surrogate", "coordinate_wide"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="coordinate-wide surrogate: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C56",
        name="C56",
        kind=CapabilityKind.LEARNING,
        display_name="I(C,U) feature encoder",
        description="Credit×Update interaction surrogate with feature encoder",
        required=False,
        stage="S5_COMPOSE",
        owner="learning",
        verifying_test="tests/property/test_statistical_protocol_lock.py::test_icu_feature_encoder",
        flags=("icu", "feature_encoder"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="I(C,U) feature encoder: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C57",
        name="C57",
        kind=CapabilityKind.LEARNING,
        display_name="Achieved seed claim",
        description="Claim eligibility counts achieved seeds per replication_key",
        required=True,
        stage="S10_DECIDE",
        owner="evidence",
        verifying_test="tests/property/test_statistical_protocol_lock.py::TestClaimPredicates::test_claim_eligible_requires_min_seeds",
        flags=("claims", "achieved_seeds"),
    ),
    CapabilitySpec(
        capability_id="C58",
        name="C58",
        kind=CapabilityKind.LEARNING,
        display_name="Multi-objective Pareto",
        description="Pareto frontier analysis for multi-objective optimization",
        required=True,
        stage="S7_MEASURE",
        owner="learning",
        verifying_test="tests/property/test_wp10_learning_integration_lock.py::TestSurrogateStoreWiring::test_effect_size_guards",
        flags=("pareto", "multi_objective"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="multi-objective Pareto: report.pareto_frontier has no test in the tree; the row's verifying_test asserted an unrelated protocol minimum (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C59",
        name="C59",
        kind=CapabilityKind.LEARNING,
        display_name="Substrate-aware objectives",
        description="Memristive→energy, Neuromorphic→spike_rate, etc.",
        required=False,
        stage="S7_MEASURE",
        owner="substrate",
        verifying_test="tests/property/test_statistical_protocol_lock.py::test_substrate_aware_objectives",
        flags=("substrate", "objectives"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="substrate-aware objectives: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C60",
        name="C60",
        kind=CapabilityKind.LEARNING,
        display_name="Frozen-θ ψ adaptation",
        description="Lab.adapt Pareto over (accuracy, stability, cost) with θ bitwise invariant",
        required=False,
        stage="S10_DECIDE",
        owner="update",
        verifying_test="tests/property/test_statistical_protocol_lock.py::test_frozen_theta_psi_adapt",
        flags=("frozen_theta", "psi"),
        status=CapabilityStatus.UNVERIFIED,
        unverified_reason="frozen-theta psi adaptation: no test in the tree exercises this capability — the row's verifying_test named a test that does not exist (TODO46 D23).",
    ),
    CapabilitySpec(
        capability_id="C61",
        name="C61",
        kind=CapabilityKind.CORE,
        display_name="NTM geometry",
        description="External-memory tape: LSTM controller + content-addressed heads",
        required=False,
        stage="S5_COMPOSE",
        owner="geometry",
        verifying_test="tests/unit/core/test_ntm_geometry.py",
        flags=("ntm", "gate1_accepted", "experimental"),
    ),
    CapabilitySpec(
        capability_id="C62",
        name="C62",
        kind=CapabilityKind.CORE,
        display_name="NCA geometry",
        description="Neural cellular automaton fabric; local credit solves growing NCA",
        required=False,
        stage="S5_COMPOSE",
        owner="geometry",
        verifying_test="tests/unit/core/test_nca_geometry.py",
        flags=("nca", "gate1_accepted", "experimental"),
    ),
    CapabilitySpec(
        capability_id="C63",
        name="C63",
        kind=CapabilityKind.CORE,
        display_name="PEPITA/LEMMA credit",
        description="Published PEPITA input-modulation credit; LEMMA closed-form per-layer",
        required=False,
        stage="S5_COMPOSE",
        owner="credit",
        verifying_test="tests/property/generated/test_algorithm_pepita_invariants.py",
        flags=("pepita", "lemma", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C64",
        name="C64",
        kind=CapabilityKind.CORE,
        display_name="Holomorphic EP",
        description="Complex-valued EP with holomorphic activations and conjugate feedback",
        required=False,
        stage="S5_COMPOSE",
        owner="models_native",
        verifying_test="tests/property/generated/test_algorithm_holomorphic_ep_invariants.py",
        flags=("holomorphic", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C65",
        name="C65",
        kind=CapabilityKind.CORE,
        display_name="Directed EP",
        description="Asymmetric EP implementing Feedback Alignment within energy framework",
        required=False,
        stage="S5_COMPOSE",
        owner="models_native",
        verifying_test="tests/property/generated/test_algorithm_directed_ep_invariants.py",
        flags=("directed_ep", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C66",
        name="C66",
        kind=CapabilityKind.CORE,
        display_name="Finite-nudge EP",
        description="Large β finite nudge instead of infinitesimal limit",
        required=False,
        stage="S5_COMPOSE",
        owner="models_native",
        verifying_test="tests/property/generated/test_algorithm_finite_nudge_ep_invariants.py",
        flags=("finite_nudge", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C67",
        name="C67",
        kind=CapabilityKind.CORE,
        display_name="Ternary EqProp",
        description="Ternary-weight EP with STE-based quantization",
        required=False,
        stage="S5_COMPOSE",
        owner="models_native",
        verifying_test="tests/property/generated/test_algorithm_ternary_eqprop_invariants.py",
        flags=("ternary", "eqprop", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C68",
        name="C68",
        kind=CapabilityKind.CORE,
        display_name="Momentum EqProp",
        description="Heavy-ball settling dynamics for faster equilibrium convergence",
        required=False,
        stage="S5_COMPOSE",
        owner="models_native",
        verifying_test="tests/property/generated/test_algorithm_momentum_eqprop_invariants.py",
        flags=("momentum", "eqprop", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C69",
        name="C69",
        kind=CapabilityKind.CORE,
        display_name="Sparse EqProp",
        description="Dynamic sparsity masks with efficient sparse matmul",
        required=False,
        stage="S5_COMPOSE",
        owner="models_native",
        verifying_test="tests/property/generated/test_algorithm_sparse_eqprop_invariants.py",
        flags=("sparse", "eqprop", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C70",
        name="C70",
        kind=CapabilityKind.CORE,
        display_name="Diffusion EqProp",
        description="Continuous-time diffusion settling dynamics",
        required=False,
        stage="S5_COMPOSE",
        owner="models_native",
        verifying_test="tests/property/generated/test_algorithm_diffusion_eqprop_invariants.py",
        flags=("diffusion", "eqprop", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C71",
        name="C71",
        kind=CapabilityKind.CORE,
        display_name="Routing plasticity",
        description="State-dependent gating, sparse pathway routing",
        required=False,
        stage="S5_COMPOSE",
        owner="plasticity",
        verifying_test="tests/property/generated/test_primitive_plasticity_routing_invariants.py",
        flags=("routing", "plasticity", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C72",
        name="C72",
        kind=CapabilityKind.CORE,
        display_name="Fast-weight plasticity",
        description="Episode-local associative memory via fast-weight matrices",
        required=False,
        stage="S5_COMPOSE",
        owner="plasticity",
        verifying_test="tests/property/generated/test_primitive_plasticity_fast_weights_invariants.py",
        flags=("fast_weight", "plasticity", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C73",
        name="C73",
        kind=CapabilityKind.CORE,
        display_name="Substrate-coupled plasticity",
        description="Physical plasticity (memristive conductance dynamics)",
        required=False,
        stage="S5_COMPOSE",
        owner="plasticity",
        verifying_test="tests/property/generated/test_primitive_plasticity_substrate_coupled_invariants.py",
        flags=("substrate_coupled", "plasticity", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C74",
        name="C74",
        kind=CapabilityKind.CORE,
        display_name="Rule-state plasticity (Z3)",
        description="Rule selection as dynamical variable; frozen-θ ψ benchmarks",
        required=False,
        stage="S5_COMPOSE",
        owner="plasticity",
        verifying_test="tests/property/generated/test_primitive_plasticity_rule_state_invariants.py",
        flags=("z3", "rule_state", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C75",
        name="C75",
        kind=CapabilityKind.CORE,
        display_name="Closed-form ridge plasticity",
        description="Supervised ψ computed, not trained (LEMMA-style)",
        required=False,
        stage="S5_COMPOSE",
        owner="plasticity",
        verifying_test="tests/property/generated/test_primitive_plasticity_closed_form_ridge_invariants.py",
        flags=("closed_form", "ridge", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C76",
        name="C76",
        kind=CapabilityKind.CORE,
        display_name="Temporal ψ plasticity",
        description="Trace-decayed supervised ψ — forgetting enables task migration",
        required=False,
        stage="S5_COMPOSE",
        owner="plasticity",
        verifying_test="tests/property/generated/test_primitive_plasticity_temporal_psi_invariants.py",
        flags=("temporal_psi", "plasticity", "gate1_accepted"),
    ),
    CapabilitySpec(
        capability_id="C77",
        name="C77",
        kind=CapabilityKind.CORE,
        display_name="CEEC core ledger",
        description="Standalone epistemic governance ledger (evidence/beliefs/gates/audit)",
        required=False,
        stage="S8_RECORD",
        owner="ceec_core",
        verifying_test="packages/ceec-core/tests/test_ceec_store.py",
        flags=("ceec", "ledger", "platform"),
    ),
    CapabilitySpec(
        capability_id="C78",
        name="C78",
        kind=CapabilityKind.CORE,
        display_name="Psi-PEFT",
        description="Frozen-backbone task switching via temporal-ψ ridge readouts",
        required=False,
        stage="S10_DECIDE",
        owner="psi_peft",
        verifying_test="packages/psi-peft/tests/test_psi_adaptive.py",
        flags=("psi_peft", "platform"),
    ),
    CapabilitySpec(
        capability_id="C79",
        name="C79",
        kind=CapabilityKind.CORE,
        display_name="Local feedback projections",
        description="Adaptive local feedback for local credit (X-ALI validated)",
        required=False,
        stage="S5_COMPOSE",
        owner="local_feedback",
        verifying_test="packages/local-feedback/tests/test_lf_adaptive.py",
        flags=("local_feedback", "platform"),
    ),
    CapabilitySpec(
        capability_id="C80",
        name="C80",
        kind=CapabilityKind.CORE,
        display_name="Stability guard",
        description="Calibrated stability guard (attach, ROC-calibrated τ=1.029)",
        required=False,
        stage="S6_TRAIN",
        owner="stability",
        verifying_test="packages/stability/tests/test_stability_guard.py",
        flags=("stability", "guard", "platform"),
    ),
    CapabilitySpec(
        capability_id="C81",
        name="C81",
        kind=CapabilityKind.CORE,
        display_name="Computronium Lab synthesis",
        description="ProblemSpec → coordinate + provenance + predicted viability",
        required=False,
        stage="S1_FRAME",
        owner="lab",
        verifying_test=(
            "packages/computronium-lab/tests/test_lab_boundary.py::"
            "test_exploratory_synthesis_records_ceec"
        ),
        flags=("lab", "synthesis", "platform"),
    ),
    CapabilitySpec(
        capability_id="C82",
        name="C82",
        kind=CapabilityKind.CORE,
        display_name="Computronium Lab evolution",
        description="Budgeted evolution with campaign-backed fitness and audited ledger",
        required=False,
        stage="S10_DECIDE",
        owner="lab",
        status=CapabilityStatus.RETIRED,
        retirement_record=(
            "TODO91 S5: the lab package ships synthesis (C81) but no evolution "
            "kernel — no module or test implements budgeted evolution. Re-register "
            "as ACTIVE when packages/computronium-lab implements it with a test "
            "that runs one budgeted generation end to end."
        ),
        flags=("lab", "evolution", "platform"),
    ),
    CapabilitySpec(
        capability_id="C83",
        name="C83",
        kind=CapabilityKind.CORE,
        display_name="Surface CLI dispatcher",
        description="Single comp-surface dispatcher with run profiles as data",
        required=True,
        stage="S11_REPORT",
        owner="surface",
        verifying_test="tests/property/test_cli_readme_lock.py::TestTierZeroIsReal::test_dry_run_prints_a_plan_and_writes_nothing",
        flags=("cli", "surface"),
    ),
    CapabilitySpec(
        capability_id="C84",
        name="C84",
        kind=CapabilityKind.CORE,
        display_name="Report generator",
        description="Run summaries, claim-eligible queries, Pareto frontier, export bundles",
        required=True,
        stage="S11_REPORT",
        owner="surface",
        verifying_test="tests/property/test_wp11_surface_lock.py::TestPublicExports::test_handoff_mentions_intents",
        flags=("report", "export"),
    ),
    CapabilitySpec(
        capability_id="C85",
        name="C85",
        kind=CapabilityKind.CORE,
        display_name="Codegen from registries",
        description="docs/generated listings, compatibility matrix, JSON-Schema validators",
        required=False,
        stage="S11_REPORT",
        owner="surface",
        verifying_test="tests/property/test_codegen_drift_lock.py",
        flags=("codegen", "drift_lock"),
    ),
    CapabilitySpec(
        capability_id="C86",
        name="C86",
        kind=CapabilityKind.CORE,
        display_name="Documented-command conformance",
        description="R80: every CLI command has conformance test",
        required=True,
        stage="S11_REPORT",
        owner="surface",
        verifying_test="tests/property/test_wp11_surface_lock.py::TestDocumentedCommands::test_commands_parse[argv0]",
        flags=("conformance", "cli"),
    ),
    CapabilitySpec(
        capability_id="C87",
        name="C87",
        kind=CapabilityKind.CORE,
        display_name="Gallery lock",
        description="DEMOS registry + docs/figures/manifest.json pinning (R87)",
        required=True,
        stage="S11_REPORT",
        owner="visualization",
        verifying_test="tests/integration/test_gallery_lock.py::test_figure_lock",
        flags=("gallery", "manifest"),
    ),
    CapabilitySpec(
        capability_id="C88",
        name="C88",
        kind=CapabilityKind.CORE,
        display_name="Probe conventions",
        description="scripts/probes/ throwaway scripts with measured-regime docstrings",
        required=True,
        stage="S11_REPORT",
        owner="probes",
        verifying_test="tests/property/test_wp11_surface_lock.py::TestAlertsAndControl::test_operator_intent_factory",
        flags=("probes", "conventions"),
    ),
]


# =============================================================================
# Registration functions
# =============================================================================


_seeding: list[bool] = [False]


def seed_all_registries() -> None:
    """Seed all registries with Gate 1/2 domain data.

    Idempotent: clears registries before seeding. Reentrant-safe.
    """
    if _seeding[0]:
        return
    _seeding[0] = True
    try:
        # Clear registries first (idempotent)
        OBJECTIVES_REGISTRY.clear()
        CONSTRAINTS_REGISTRY.clear()
        PRIORS_REGISTRY.clear()
        POLICIES_REGISTRY.clear()
        STAGES_REGISTRY.clear()
        CAPABILITIES_REGISTRY.clear()
        for axis_registry in AXES_REGISTRIES.values():
            axis_registry.clear()

        # Axis primitives (codegen listings + validators)
        _seed_axis_primitives()

        # Objectives
        for obj in OBJECTIVES:
            register_objective(obj)

        # Constraints
        for constraint in CONSTRAINTS:
            register_constraint(constraint)

        # Priors: the single PRIORS table above is the only registration path
        # (learning.prior's tables migrated here; its accessors read the registry).
        for prior in PRIORS:
            register_prior(prior)

        # Policies
        for policy in POLICIES:
            register_policy(policy)

        # Stages
        for stage in STAGES:
            register_stage(stage)

        # Capabilities
        for cap in CAPABILITIES:
            register_capability(cap)
    finally:
        _seeding[0] = False


def ensure_registries_seeded() -> None:
    """Seed the declared space once, for a caller that asks the rules directly.

    The lazy symbol path seeds on first access; a caller that reads the rule
    registries without naming an axis symbol (rung 0, the legality gate) must
    ask here, or an unseeded registry answers "no rule" for a refused pair
    (TODO117 P2).
    """
    from computronium.experiment.schema import _ensure_registries_seeded

    _ensure_registries_seeded()


def verify_registry_completeness() -> dict[str, int]:
    """Verify all registries have expected counts.

    Returns:
        Dictionary with registry names and their entry counts.
    """
    return {
        "objectives": len(OBJECTIVES_REGISTRY),
        "constraints": len(CONSTRAINTS_REGISTRY),
        "priors": len(PRIORS_REGISTRY),
        "policies": len(POLICIES_REGISTRY),
        "stages": len(STAGES_REGISTRY),
        "capabilities": len(CAPABILITIES_REGISTRY),
    }


__all__ = [
    "CAPABILITIES",
    "CONSTRAINTS",
    "OBJECTIVES",
    "POLICIES",
    "PRIORS",
    "seed_all_registries",
    "verify_registry_completeness",
]
