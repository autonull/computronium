"""What a measurement actually carries, and which objectives can read it.

``OBJECTIVES`` states what the research program cares about; it is not a claim
that the kernel measures any of it. This module is the single declaration of
the two facts that turn an objective name into a number:

* :data:`HISTORY_METRICS` — the per-epoch observations the trainer reports, and
  :data:`MEASURED_METRICS`, those plus what the evaluator measures around them.
  ``evaluate.history_metrics`` filters on this set, so a metric nobody
  declares does not reach a payload.
* :data:`MEASURED_OBJECTIVES` — the objective names a payload key satisfies.

Everything else in ``OBJECTIVES`` is a research target awaiting a measurement.
It stays registered, and it carries the reason (``ObjectiveSpec``), because an
objective a run names and cannot measure is a claim the run makes and then
withdraws silently — the shape TODO46 §2.0 describes.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

__all__ = [
    "HISTORY_METRICS",
    "MEASURED_METRICS",
    "MEASURED_OBJECTIVES",
    "STABILITY_METRICS",
    "ObjectiveResolutionError",
    "UnknownObjectiveError",
    "UnmeasuredObjectiveError",
    "measured_objectives",
    "objective_metric",
    "objective_name",
    "objective_values",
    "optimizes",
]

# Per-epoch observations the trainer reports in its history.
HISTORY_METRICS: Final[frozenset[str]] = frozenset({
    "train_acc",
    "train_loss",
    "train_energy",
    "val_acc",
    "val_loss",
    "val_ppl",
    # RL metrics
    "reward",
    "mean_reward",
    "std_reward",
    # Graph metrics (same as vision but with different keys)
    "accuracy",
})

# What a record's payload offers an objective: the history plus the cost the
# evaluator itself timed and counted.
MEASURED_METRICS: Final[frozenset[str]] = HISTORY_METRICS | {
    "epochs_run",
    "walltime_s",
    "param_count",
    "settle_steps",
    "settle_converged",
    "settle_horizon",
    "spectral_radius",
    "max_singular_value",
    "min_singular_value",
    "lyapunov_exponent",
    "stability_margin",
    "nonnormality",
    "drift_spectral_radius",
    "drift_max_singular_value",
    "drift_nonnormality",
    "settle_step_size",
    "contraction_rate",
    # Family-specific energy metrics (free_energy is an alias for hopfield_energy)
    "hopfield_energy",
    "pc_free_energy",
    "augmented_lagrangian",
    "spike_proxy_energy",
    "instantaneous_proxy_energy",
    "free_energy",  # backward compatibility alias for hopfield_energy
    "energy_per_batch",
    "energy_per_sample",
    "energy_per_mac",
    "macs_per_step",
    "forward_energy_per_batch",
    "update_energy_per_batch",
    "energy_efficiency",
    # New cost metrics (P0)
    "memory_usage",
    "flops",
    "latency_ms",
    # Substrate objectives (P0)
    "energy_per_step",
    "energy_per_op",
    "spike_rate",
    "ir_drop_variance",
    "phase_noise",
    "gate_fidelity",
    "coherence_time_us",
    "synaptic_ops_per_sample",
    "thermal_noise_variance",
    "nonlinearity_error",
    "settle_steps_used",
    "free_energy_final",
    "write_energy_pj",
    "endurance_cycles",
    "event_density",
    "spike_energy_pj",
    "optical_power_mw",
    "insertion_loss_db",
    "phase_shifter_energy_pj",
    "shot_noise",
    "qubit_count",
    "drift_rate",
    "precision_bits",
    # Plasticity objectives (P0)
    "psi_capacity",
    # Quantum objectives
    "fidelity",
    "consolidation_cost",
    "rewrite_rate",
    # Energy clamping flag
    "energy_clamped",
    # Statistical validity: confidence intervals (WS1.4)
    "val_acc_ci_lower",
    "val_acc_ci_upper",
    "val_acc_mean",
    "val_acc_std",
    "val_acc_n_seeds",
    # Derived measurements the evaluator computes from history and the payload
    "convergence_steps",
    "generalization_gap",
    "training_time",
    "stability_plasticity_ratio",
    # RL episode length: emitted by the RL evaluator, filtered as a history key
    "mean_length",
}

# Objective name -> the payload key that satisfies it.
# free_energy maps to hopfield_energy (energy-based family only).
# Other families have their own objectives: pc_free_energy, augmented_lagrangian, etc.
MEASURED_OBJECTIVES: Final[Mapping[str, str]] = MappingProxyType({
    "validation_accuracy": "val_acc",
    "validation_loss": "val_loss",
    "perplexity": "val_ppl",
    "walltime_total": "walltime_s",
    "param_count": "param_count",
    "settle_steps": "settle_steps",
    "spectral_radius": "spectral_radius",
    "max_singular_value": "max_singular_value",
    "lyapunov_exponent": "lyapunov_exponent",
    "free_energy": "hopfield_energy",
    "hopfield_energy": "hopfield_energy",
    "pc_free_energy": "pc_free_energy",
    "augmented_lagrangian": "augmented_lagrangian",
    "spike_proxy_energy": "spike_proxy_energy",
    "instantaneous_proxy_energy": "instantaneous_proxy_energy",
    "energy_per_step": "energy_per_step",
    "energy_per_mac": "energy_per_mac",
    "macs_per_step": "macs_per_step",
    "stability_margin": "stability_margin",
    "nonnormality": "nonnormality",
    "drift_spectral_radius": "drift_spectral_radius",
    "drift_max_singular_value": "drift_max_singular_value",
    "contraction_rate": "contraction_rate",
    "energy_efficiency": "energy_efficiency",
    # New cost metrics (P0)
    "memory_usage": "memory_usage",
    "flops": "flops",
    "latency_ms": "latency_ms",
    # Substrate objectives (P0)
    "spike_rate": "spike_rate",
    "ir_drop_variance": "ir_drop_variance",
    "phase_noise": "phase_noise",
    "gate_fidelity": "gate_fidelity",
    "coherence_time": "coherence_time_us",
    "energy_per_op": "energy_per_op",
    "synaptic_ops_per_sample": "synaptic_ops_per_sample",
    "thermal_noise_variance": "thermal_noise_variance",
    "nonlinearity_error": "nonlinearity_error",
    "settle_steps_used": "settle_steps_used",
    "free_energy_final": "free_energy_final",
    # Plasticity objectives (P0)
    "psi_capacity": "psi_capacity",
    "consolidation_cost": "consolidation_cost",
    "rewrite_rate": "rewrite_rate",
    # Statistical validity: confidence intervals (WS1.4)
    "val_acc_ci_lower": "val_acc_ci_lower",
    "val_acc_ci_upper": "val_acc_ci_upper",
    "val_acc_mean": "val_acc_mean",
    "val_acc_std": "val_acc_std",
    "val_acc_n_seeds": "val_acc_n_seeds",
    # Derived measurements (one payload key each, computed by the evaluator)
    "convergence_steps": "convergence_steps",
    "generalization_gap": "generalization_gap",
    "training_time": "training_time",
    "stability_plasticity_ratio": "stability_plasticity_ratio",
    # RL objectives
    "mean_reward": "mean_reward",
    "std_reward": "std_reward",
    "mean_length": "mean_length",
    # Graph objectives
    "accuracy": "accuracy",
})


# Payload keys that only the free-settle/spectral probe emits. A run that names
# none of them must not pay for the probe: on the measured cell it is the
# Jacobian, not the training, that dominates the profiled CPU share (TODO107
# D13). The settle telemetry is included because the same probe emits it.
STABILITY_METRICS: Final[frozenset[str]] = frozenset({
    "spectral_radius",
    "max_singular_value",
    "min_singular_value",
    "lyapunov_exponent",
    "stability_margin",
    "nonnormality",
    "drift_spectral_radius",
    "drift_max_singular_value",
    "drift_nonnormality",
    "contraction_rate",
    "settle_step_size",
    "settle_steps",
    "settle_converged",
    "settle_horizon",
    "hopfield_energy",
    "free_energy",
    "pc_free_energy",
    "augmented_lagrangian",
    "spike_proxy_energy",
    "instantaneous_proxy_energy",
    "energy_clamped",
})


class ObjectiveResolutionError(LookupError):
    """An objective name cannot be turned into a measurement."""


class UnknownObjectiveError(ObjectiveResolutionError):
    """No such objective in ``OBJECTIVES``."""


class UnmeasuredObjectiveError(ObjectiveResolutionError):
    """The objective is registered, but nothing emits a metric for it."""


def measured_objectives() -> tuple[str, ...]:
    """The objective names a payload key can satisfy."""
    return tuple(sorted(MEASURED_OBJECTIVES))


def objective_name(metric_key: str) -> str | None:
    """The objective name a payload key satisfies, or ``None`` if none does.

    The reverse of :func:`objective_metric`, so a consumer holding a payload key
    can still ask which declared objective it is — and in which direction.
    """
    for name, key in MEASURED_OBJECTIVES.items():
        if key == metric_key:
            return name
    return None


def _seeded() -> None:
    """Seed the registries before a reader names an objective.

    A library consumer can reach this module before any CLI command runs, and an
    unseeded registry reports every objective unknown (`available: []`): the
    hypothesis path then failed on every cycle (TODO46 D11).
    """
    from computronium.experiment.schema.registries import OBJECTIVES_REGISTRY

    if OBJECTIVES_REGISTRY:
        return
    from computronium.experiment.schema.seed_registries import seed_all_registries

    seed_all_registries()


def optimizes(name: str) -> bool:
    """Whether an objective is maximized (True) or minimized (False)."""
    from computronium.experiment.schema.registries import OBJECTIVES_REGISTRY

    _seeded()
    return OBJECTIVES_REGISTRY[name].direction == "maximize"


def objective_metric(name: str) -> str:
    """The payload key that satisfies one objective name.

    Args:
        name: An objective name from ``OBJECTIVES``.

    Returns:
        The payload key holding that objective's value.

    Raises:
        UnknownObjectiveError: No such registered objective.
        UnmeasuredObjectiveError: Registered, but no measurement produces it.
    """
    from computronium.experiment.schema.registries import OBJECTIVES_REGISTRY

    _seeded()
    if name not in OBJECTIVES_REGISTRY:
        msg = f"unknown objective {name!r}; available: {sorted(OBJECTIVES_REGISTRY.keys())}"
        raise UnknownObjectiveError(msg)
    key = MEASURED_OBJECTIVES.get(name)
    if key is None:
        spec = OBJECTIVES_REGISTRY[name]
        msg = (
            f"objective {name!r} is registered but unmeasured: "
            f"{spec.unavailable_reason or 'no evaluator metric is declared for it'}. "
            f"Measured objectives: {list(measured_objectives())}"
        )
        raise UnmeasuredObjectiveError(msg)
    return key


def objective_values(
    names: Sequence[str], payload: Mapping[str, object]
) -> tuple[float, ...] | None:
    """The values a record's payload holds for the given objectives.

    Args:
        names: Objective names, in the order the study declared them.
        payload: A record's measured payload.

    Returns:
        One float per objective, or ``None`` when the payload did not measure
        one of them — a trial that was told a value it never earned is the
        silent-maximize defect §3.4 names.

    Raises:
        UnknownObjectiveError: A name is not a registered objective.
        UnmeasuredObjectiveError: A name has no measurement behind it.
    """
    values: list[float] = []
    for name in names:
        key = objective_metric(name)
        raw = payload.get(key)
        if not isinstance(raw, int | float) or isinstance(raw, bool):
            return None
        values.append(float(raw))
    return tuple(values)
