"""Task Registry: Enriched task specifications for cross-domain coverage.

Extends SUPPORTED_TASKS with domain, shape, objective defaults, cost class,
and measured objectives per task. Wires F0 objective emission + F0b normalization.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum

from computronium.domains.base import DomainType
from computronium.domains.registry import SUPPORTED_TASKS


class CostClass(StrEnum):
    CHEAP = "cheap"  # < 1 min on GPU (xor, iris, spiral)
    MEDIUM = "medium"  # 1-10 min (mnist, digits, fashion_mnist)
    EXPENSIVE = "expensive"  # > 10 min (cifar10, language, RL)


@dataclass(frozen=True, slots=True)
class TaskObjective:
    """Objective specification for a task."""

    name: str
    direction: str  # "minimize" or "maximize"
    normalizer: str | None  # "minmax", "log", "zscore", "none"
    weight: float = 1.0
    is_measured: bool = False  # Whether the evaluator emits this metric
    payload_key: str | None = None  # Key in payload dict
    axis_tag: str | None = None
    description: str = ""
    # Required when the objective is declared but not emitted: a row that is
    # neither measured nor explained is a claim the run withdraws silently.
    unavailable_reason: str | None = None


@dataclass(frozen=True, slots=True)
class TaskSpecEnriched:
    """Enriched task specification with cross-domain coverage info."""

    name: str
    domain: DomainType
    input_shape: tuple[int, ...] | None = None
    output_dim: int | None = None
    cost_class: CostClass = CostClass.MEDIUM
    primary_objective: str = "validation_accuracy"
    # The chance/majority ruler the primary metric must clear for a gate PASS.
    # Accuracy tasks default to the random-guess rate (1/output_dim); a task
    # whose ruler is not derivable (return, perplexity, MSE) declares it here.
    pass_bar: float | None = None
    objectives: tuple[TaskObjective, ...] = field(default_factory=tuple)
    geometry_hint: str | None = None  # Suggested geometry for this task
    typical_batch_size: int = 32
    typical_lr: float = 1e-3
    tags: tuple[str, ...] = field(default_factory=tuple)
    description: str = ""
    #: The declared task families this task is screened on, in base-preference
    #: order (TODO97 §6.2). A task may serve more than one family
    #: (``split_mnist``: vision + continual); an empty tuple is undeclared, so
    #: no family filter applies. The task's own row, not a domain lookup.
    task_families: tuple[str, ...] = ()
    #: Held-out samples the primary ruler resolves a claim at. A bar read at
    #: chance alone is a coin flip; with the resolution it carries its 2σ band
    #: (TODO95 S2). ``None`` keeps the chance floor, uncalibrated.
    resolution: int | None = None
    #: The epoch floor a contrast needs before its control can train. A
    #: screening cell runs one epoch (rung 1), but a step-limited task's
    #: epoch is one optimizer step: a control tuned there is noise. Measured
    #: 2026-12-07: digits at L0/1 epoch, lr 0.05 reads 0.10 (chance), at
    #: 10 epochs 0.83 and at 20 epochs 0.92. ``1`` keeps the screening
    #: budget for a task whose epoch already holds many steps.
    learning_floor: int = 1

    def measured_objectives(self) -> list[TaskObjective]:
        """Return only objectives that are actually measured."""
        return [o for o in self.objectives if o.is_measured]

    def unmeasured_objectives(self) -> list[TaskObjective]:
        """Return objectives registered but not yet measured."""
        return [o for o in self.objectives if not o.is_measured]


@dataclass(frozen=True, slots=True)
class PassBar:
    """The ruler a cell's primary metric must clear for a gate PASS.

    ``value`` is a floor when ``direction`` is ``maximize`` and a ceiling when
    it is ``minimize``. The value is the chance/majority rate, not the domain
    target: a PASS says the cell learned something a trivial predictor cannot,
    while a claim still needs L2, n>=5 and a preregistration.
    """

    metric_key: str
    direction: str
    value: float
    #: The chance/majority rate the bar starts from, and the band it gains
    #: when the task declares its resolution (TODO95 S2).
    floor: float = 0.0
    resolution: int | None = None
    sigma: float | None = None


# Accuracy metrics whose random-guess rate is 1/output_dim.
_ACCURACY_KEYS: frozenset[str] = frozenset({"val_acc", "accuracy"})


def primary_pass_bar(spec: TaskSpecEnriched) -> PassBar | None:
    """Resolve a task's gate bar from its primary objective.

    A declared ``pass_bar`` wins; otherwise an accuracy objective defaults to
    the random-guess floor. A metric whose ruler is not derivable from the
    spec returns ``None`` rather than inventing a threshold.
    """
    objective = next(
        (o for o in spec.objectives if o.name == spec.primary_objective), None
    )
    if objective is None or objective.payload_key is None:
        return None
    value = spec.pass_bar
    if value is None:
        if (
            objective.direction == "maximize"
            and objective.payload_key in _ACCURACY_KEYS
        ):
            if spec.output_dim is None or spec.output_dim < 2:
                return None
            value = 1.0 / spec.output_dim
        else:
            return None
    floor = float(value)
    sigma = (
        math.sqrt(floor * (1.0 - floor) / spec.resolution)
        if spec.resolution and 0.0 < floor < 1.0
        else None
    )
    if sigma is not None and objective.direction == "maximize":
        # The bar is the difficulty rate plus its 2σ noise band at the task's
        # own resolution: a cell inside the band has cleared no floor.
        value = floor + 2.0 * sigma
    return PassBar(
        objective.payload_key,
        objective.direction,
        float(value),
        floor=floor,
        resolution=spec.resolution,
        sigma=sigma,
    )


def _graph_classification_spec(
    name: str,
    description: str,
    tags: tuple[str, ...],
    pass_bar: float,
    num_features: int,
) -> TaskSpecEnriched:
    """One TU graph-classification dataset.

    Datasets differ only in split size, so they share one objective set: the
    resolution of a claim comes from the dataset, not from the objective list.
    Each dataset declares its own majority rate: a 2-class accuracy of 0.55 is
    below the trivial classifier on both, so the random 0.5 floor would pass a
    cell that learned nothing.
    """
    return TaskSpecEnriched(
        name=name,
        domain=DomainType.GRAPH,
        task_families=("graph",),
        input_shape=(num_features,),  # One graph row per node, not per sample
        output_dim=2,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        pass_bar=pass_bar,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="graph",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=tags,
        description=description,
    )


# Task enrichments with domain, objectives, and cost class
TASK_ENRICHMENTS: dict[str, TaskSpecEnriched] = {
    # Vision tasks
    "xor": TaskSpecEnriched(
        name="xor",
        domain=DomainType.VISION,
        task_families=("vision",),
        input_shape=(2,),
        output_dim=2,
        cost_class=CostClass.CHEAP,
        learning_floor=10,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
                "Binary classification accuracy",
            ),
            TaskObjective(
                "validation_loss",
                "minimize",
                "log",
                0.5,
                True,
                "val_loss",
                "task",
                "Cross-entropy loss",
            ),
            TaskObjective(
                "walltime_total",
                "minimize",
                "minmax",
                0.3,
                True,
                "walltime_s",
                "cost",
                "Total wall time",
            ),
            TaskObjective(
                "param_count",
                "minimize",
                "minmax",
                0.2,
                True,
                "param_count",
                "cost",
                "Parameter count",
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-2,
        tags=("vision", "toy", "binary"),
        description="XOR problem - 2D binary classification",
    ),
    "spiral": TaskSpecEnriched(
        name="spiral",
        domain=DomainType.VISION,
        task_families=("vision",),
        input_shape=(2,),
        output_dim=2,  # The spiral loader draws two arms
        cost_class=CostClass.CHEAP,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
                "Multi-class accuracy",
            ),
            TaskObjective(
                "validation_loss",
                "minimize",
                "log",
                0.5,
                True,
                "val_loss",
                "task",
                "Cross-entropy loss",
            ),
            TaskObjective(
                "walltime_total",
                "minimize",
                "minmax",
                0.3,
                True,
                "walltime_s",
                "cost",
                "Total wall time",
            ),
            TaskObjective(
                "param_count",
                "minimize",
                "minmax",
                0.2,
                True,
                "param_count",
                "cost",
                "Parameter count",
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-2,
        tags=("vision", "toy", "spiral"),
        description="Spiral classification - 2D 3-class",
    ),
    "circles": TaskSpecEnriched(
        name="circles",
        domain=DomainType.VISION,
        task_families=("vision",),
        input_shape=(2,),
        output_dim=2,
        cost_class=CostClass.CHEAP,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-2,
        tags=("vision", "toy", "circles"),
        description="Concentric circles binary classification",
    ),
    "digits": TaskSpecEnriched(
        name="digits",
        domain=DomainType.VISION,
        task_families=("vision",),
        input_shape=(1, 8, 8),  # sklearn digits are 8x8 images
        output_dim=10,
        cost_class=CostClass.CHEAP,
        learning_floor=10,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("vision", "sklearn", "digits"),
        description="Scikit-learn digits dataset (8x8 images)",
    ),
    "mnist": TaskSpecEnriched(
        name="mnist",
        domain=DomainType.VISION,
        task_families=("vision",),
        input_shape=(1, 28, 28),
        output_dim=10,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="conv",
        typical_batch_size=64,
        typical_lr=1e-3,
        resolution=10_000,
        tags=("vision", "mnist", "classification"),
        description="MNIST handwritten digits",
    ),
    # Split-MNIST is the batch-1 continual-learning thesis task. It had no
    # domain, so it resolved to ``unknown`` and no gate bar: a domain filter
    # could not see it and the gate could not bar it (TODO95 D9).
    "split_mnist": TaskSpecEnriched(
        name="split_mnist",
        domain=DomainType.VISION,
        task_families=("vision", "continual"),
        input_shape=(1, 28, 28),
        output_dim=2,  # The first split is binary; later splits replay it
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=1,
        typical_lr=1e-3,
        resolution=1_000,
        tags=("vision", "mnist", "continual", "classification"),
        description="Split-MNIST (5 binary tasks, batch-1 continual setting)",
    ),
    "fashion_mnist": TaskSpecEnriched(
        name="fashion_mnist",
        domain=DomainType.VISION,
        task_families=("vision",),
        input_shape=(1, 28, 28),
        output_dim=10,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="conv",
        typical_batch_size=64,
        typical_lr=1e-3,
        tags=("vision", "fashion", "classification"),
        description="Fashion-MNIST clothing classification",
    ),
    "kmnist": TaskSpecEnriched(
        name="kmnist",
        domain=DomainType.VISION,
        task_families=("vision",),
        input_shape=(1, 28, 28),
        output_dim=10,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="conv",
        typical_batch_size=64,
        typical_lr=1e-3,
        tags=("vision", "kana", "classification"),
        description="Kuzushiji-MNIST Japanese characters",
    ),
    "usps": TaskSpecEnriched(
        name="usps",
        domain=DomainType.VISION,
        task_families=("vision",),
        input_shape=(1, 16, 16),
        output_dim=10,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="conv",
        typical_batch_size=64,
        typical_lr=1e-3,
        tags=("vision", "usps", "classification"),
        description="USPS handwritten digits (16x16)",
    ),
    "cifar10": TaskSpecEnriched(
        name="cifar10",
        domain=DomainType.VISION,
        task_families=("vision",),
        input_shape=(3, 32, 32),
        output_dim=10,
        cost_class=CostClass.EXPENSIVE,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
            TaskObjective(
                "energy_per_step",
                "minimize",
                "log",
                0.3,
                True,
                "energy_per_step",
                "cost",
            ),
        ),
        geometry_hint="conv",
        typical_batch_size=128,
        typical_lr=3e-4,
        tags=("vision", "cifar", "classification"),
        description="CIFAR-10 color images",
    ),
    "sequential_mnist": TaskSpecEnriched(
        name="sequential_mnist",
        domain=DomainType.VISION,
        task_families=("vision",),
        input_shape=(784,),
        output_dim=10,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "backward_transfer",
                "maximize",
                "minmax",
                0.5,
                False,
                "backward_transfer",
                "task",
                unavailable_reason=(
                    "no task sequence: the pipeline trains one task per cell, so "
                    "there is no later-task accuracy to compare against an earlier one"
                ),
            ),
            TaskObjective(
                "forgetting",
                "minimize",
                "minmax",
                0.5,
                False,
                "forgetting",
                "task",
                unavailable_reason=(
                    "needs a task sequence plus a per-task accuracy monitor; the "
                    "computation exists in core/continual/metrics.py but no task "
                    "sequence feeds it. Trigger: the first continual-domain task (S3)"
                ),
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="recurrent",
        typical_batch_size=64,
        typical_lr=1e-3,
        tags=("vision", "sequential", "continual"),
        description="Sequential MNIST for continual learning",
    ),
    "spiking_mnist": TaskSpecEnriched(
        name="spiking_mnist",
        domain=DomainType.NEUROMORPHIC,
        task_families=("neuromorphic",),
        input_shape=(784,),
        output_dim=10,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        resolution=10_000,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("neuromorphic", "spiking", "mnist"),
        description="MNIST frames as binary spike rasters",
    ),
    "dvs_gestures": TaskSpecEnriched(
        name="dvs_gestures",
        domain=DomainType.NEUROMORPHIC,
        task_families=("neuromorphic",),
        input_shape=(20, 2, 32, 32),  # (time_bins, channels, height, width)
        output_dim=11,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        resolution=10_000,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=16,
        typical_lr=1e-3,
        tags=("neuromorphic", "dvs", "event", "gesture"),
        description="DVS Gestures: event-based gesture recognition",
    ),
    "optical_mnist_sim": TaskSpecEnriched(
        name="optical_mnist_sim",
        domain=DomainType.PHOTONIC,
        task_families=("photonic",),
        input_shape=(1, 28, 28),
        output_dim=10,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        resolution=10_000,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("photonic", "optical", "mnist", "simulation"),
        description="Optical MNIST: MNIST with simulated optical noise and diffraction",
    ),
    "quantum_circuit_learning": TaskSpecEnriched(
        name="quantum_circuit_learning",
        domain=DomainType.QUANTUM,
        task_families=("quantum",),
        input_shape=(36,),  # num_qubits * num_layers * 3
        output_dim=2,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        resolution=10_000,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "fidelity", "maximize", "minmax", 0.8, True, "fidelity", "task"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=16,
        typical_lr=1e-2,
        tags=("quantum", "vqe", "variational", "circuit"),
        description="Quantum circuit learning: variational state preparation",
    ),
    "memristor_simulation": TaskSpecEnriched(
        name="memristor_simulation",
        domain=DomainType.ANALOG,
        task_families=("analog",),
        input_shape=(1, 28, 28),
        output_dim=10,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        resolution=10_000,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("analog", "memristor", "crossbar", "mnist", "simulation"),
        description="Memristor simulation: MNIST with memristor crossbar non-idealities",
    ),
    "copy_task": TaskSpecEnriched(
        name="copy_task",
        domain=DomainType.MEMORY,
        task_families=("sequence", "continual"),
        input_shape=(21,),  # 10 source tokens + delimiter + up to 10 copied prefix
        output_dim=8,  # vocabulary; the delimiter (8) and pad (9) are never targets
        cost_class=CostClass.CHEAP,
        # Measured 2026-12-07, feedforward/L1/lr 0.01: 0.225 at 5 epochs
        # (bar 0.125), 0.446 at 10. Five is the floor: the control clears its
        # bar by 1.8x and keeps 0.775 of headroom, which a 10-epoch cell spends.
        learning_floor=5,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="ntm",
        typical_batch_size=64,
        typical_lr=1e-3,
        tags=("memory", "sequence", "copy"),
        description="Neural Turing Machine copy task",
    ),
    "delayed_cue": TaskSpecEnriched(
        name="delayed_cue",
        domain=DomainType.MEMORY,
        task_families=("sequence", "continual"),
        input_shape=(10,),
        output_dim=10,
        cost_class=CostClass.CHEAP,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="recurrent",
        typical_batch_size=64,
        typical_lr=1e-1,
        tags=("memory", "sequence", "temporal"),
        description="Delayed cue over a noisy stream (time-major batches)",
    ),
    "tiny_shakespeare": TaskSpecEnriched(
        name="tiny_shakespeare",
        domain=DomainType.LANGUAGE,
        task_families=("sequence", "lm"),
        input_shape=(128,),  # seq_len
        output_dim=65,  # character vocab
        cost_class=CostClass.EXPENSIVE,
        primary_objective="perplexity",
        # Uniform over the vocabulary: 65 is the no-information perplexity.
        pass_bar=65.0,
        objectives=(
            TaskObjective(
                "perplexity",
                "minimize",
                "log",
                1.0,
                True,
                "val_ppl",
                "task",
                "Language model perplexity",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "accuracy",
                "maximize",
                "minmax",
                0.3,
                True,
                "accuracy",
                "task",
                "Token-level accuracy",
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="causal_transformer",
        typical_batch_size=16,
        typical_lr=3e-4,
        tags=("language", "char_lm", "shakespeare"),
        description="Tiny Shakespeare character-level LM",
    ),
    "char_ngram": TaskSpecEnriched(
        name="char_ngram",
        domain=DomainType.LANGUAGE,
        task_families=("sequence", "lm"),
        # The task predicts one character from a flat context window of
        # ``context_len`` previous characters; it is not a token sequence, so
        # the shape is the window and the geometry is the MLP that reads it.
        input_shape=(3,),
        output_dim=27,
        cost_class=CostClass.MEDIUM,
        primary_objective="perplexity",
        # Uniform over 27 characters is the no-information perplexity.
        pass_bar=27.0,
        objectives=(
            TaskObjective(
                "perplexity", "minimize", "log", 1.0, True, "val_ppl", "task"
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("language", "char_ngram"),
        description="Character n-gram language model",
    ),
    "pendulum": TaskSpecEnriched(
        name="pendulum",
        domain=DomainType.RL,
        task_families=("rl",),
        input_shape=(3,),  # cos(theta), sin(theta), theta_dot
        output_dim=1,  # torque
        cost_class=CostClass.MEDIUM,
        primary_objective="mean_reward",
        # Pendulum-v1 random-policy return, measured ~-1200 (plan §2).
        pass_bar=-1200.0,
        objectives=(
            TaskObjective(
                "mean_reward",
                "maximize",
                "minmax",
                1.0,
                True,
                "mean_reward",
                "task",
                "Episode return",
            ),
            TaskObjective(
                "std_reward",
                "minimize",
                "minmax",
                0.3,
                True,
                "std_reward",
                "task",
                "Reward variance",
            ),
            TaskObjective(
                "mean_length",
                "minimize",
                "minmax",
                0.2,
                True,
                "mean_length",
                "task",
                "Episode length",
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=3e-4,
        tags=("rl", "continuous", "pendulum"),
        description="Pendulum swing-up (continuous control)",
    ),
    "acrobot": TaskSpecEnriched(
        name="acrobot",
        domain=DomainType.RL,
        task_families=("rl",),
        input_shape=(6,),
        output_dim=3,
        cost_class=CostClass.MEDIUM,
        primary_objective="mean_reward",
        # Acrobot-v1 random-policy return: -1 per step to the 500-step cap.
        pass_bar=-500.0,
        objectives=(
            TaskObjective(
                "mean_reward", "maximize", "minmax", 1.0, True, "mean_reward", "task"
            ),
            TaskObjective(
                "std_reward", "minimize", "minmax", 0.3, True, "std_reward", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=3e-4,
        tags=("rl", "acrobot"),
        description="Acrobot swing-up (discrete actions)",
    ),
    "cartpole": TaskSpecEnriched(
        name="cartpole",
        domain=DomainType.RL,
        task_families=("rl",),
        input_shape=(4,),
        output_dim=2,
        cost_class=CostClass.CHEAP,
        primary_objective="mean_reward",
        # CartPole-v1 random policy balances for ~20 steps.
        pass_bar=20.0,
        objectives=(
            TaskObjective(
                "mean_reward", "maximize", "minmax", 1.0, True, "mean_reward", "task"
            ),
            TaskObjective(
                "std_reward", "minimize", "minmax", 0.3, True, "std_reward", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=3e-4,
        tags=("rl", "cartpole"),
        description="CartPole balancing (discrete actions)",
    ),
    "cora": TaskSpecEnriched(
        name="cora",
        domain=DomainType.GRAPH,
        task_families=("graph",),
        input_shape=(1433,),  # Node features
        output_dim=7,  # Classes
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        # 500-node public split: the largest class holds 158 of 500.
        pass_bar=0.316,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="graph",
        typical_batch_size=1,  # Full graph
        typical_lr=1e-3,
        tags=("graph", "node_classification", "citation"),
        description="Cora citation network node classification",
    ),
    "citeseer": TaskSpecEnriched(
        name="citeseer",
        domain=DomainType.GRAPH,
        task_families=("graph",),
        input_shape=(3703,),
        output_dim=6,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        pass_bar=0.2107,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="graph",
        typical_batch_size=1,
        typical_lr=1e-3,
        tags=("graph", "node_classification", "citation"),
        description="CiteSeer citation network node classification",
    ),
    "pubmed": TaskSpecEnriched(
        name="pubmed",
        domain=DomainType.GRAPH,
        task_families=("graph",),
        input_shape=(500,),
        output_dim=3,
        cost_class=CostClass.MEDIUM,
        primary_objective="validation_accuracy",
        pass_bar=0.3994,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="graph",
        typical_batch_size=1,
        typical_lr=1e-3,
        tags=("graph", "node_classification", "citation"),
        description="PubMed citation network node classification",
    ),
    "graph_classification": _graph_classification_spec(
        "graph_classification",
        "Graph classification benchmark (MUTAG, 188 graphs)",
        ("graph", "graph_classification"),
        0.6579,
        7,
    ),
    # R1: a second, larger TU set. MUTAG holds out 38 graphs (0.026/graph,
    # majority 0.658), so no cell there can carry a ">0.70" claim; PROTEINS
    # holds out 222 (0.005/graph, majority 0.596).
    "proteins": _graph_classification_spec(
        "proteins",
        "Graph classification — PROTEINS (1113 graphs)",
        ("graph", "graph_classification", "tu"),
        0.5964,
        3,
    ),
    "breast_cancer": TaskSpecEnriched(
        name="breast_cancer",
        domain=DomainType.TABULAR,
        task_families=("tabular",),
        input_shape=(30,),
        output_dim=2,
        cost_class=CostClass.CHEAP,
        # Measured 2026-12-07, feedforward/L1/lr 0.1: 0.632 at 1 epoch (the
        # bar), 0.842 at 2, then 0.956/0.947/0.956 at 3 for seeds 0-2. Two is
        # unstable (a ladder seed measured 0.6316 there), so three is the
        # floor: the control is consistent and clears its bar by 0.32.
        learning_floor=3,
        primary_objective="validation_accuracy",
        # Val split (114 rows): the majority class holds 72.
        pass_bar=0.6316,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("tabular", "sklearn", "medical"),
        description="Breast cancer Wisconsin dataset",
    ),
    "iris": TaskSpecEnriched(
        name="iris",
        domain=DomainType.TABULAR,
        task_families=("tabular",),
        input_shape=(4,),
        output_dim=3,
        cost_class=CostClass.CHEAP,
        primary_objective="validation_accuracy",
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        resolution=30,
        tags=("tabular", "sklearn", "iris"),
        description="Iris flower classification",
    ),
    "wine": TaskSpecEnriched(
        name="wine",
        domain=DomainType.TABULAR,
        task_families=("tabular",),
        input_shape=(13,),
        output_dim=3,
        cost_class=CostClass.CHEAP,
        primary_objective="validation_accuracy",
        # Val split (36 rows): the majority class holds 14.
        pass_bar=0.3889,
        objectives=(
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                1.0,
                True,
                "val_acc",
                "task",
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("tabular", "sklearn", "wine"),
        description="Wine classification dataset",
    ),
    "diabetes": TaskSpecEnriched(
        name="diabetes",
        domain=DomainType.TABULAR,
        task_families=("tabular",),
        input_shape=(10,),
        output_dim=1,
        cost_class=CostClass.CHEAP,
        primary_objective="validation_loss",
        # Standardized target: MSE 1.0 is the train-mean predictor.
        pass_bar=1.0,
        objectives=(
            TaskObjective(
                "validation_loss",
                "minimize",
                "log",
                1.0,
                True,
                "val_loss",
                "task",
                "MSE on the standardized disease-progression target",
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("tabular", "sklearn", "regression"),
        description=(
            "Diabetes disease-progression regression (sklearn, offline; continuous "
            "target so the primary number is MSE, not a class rate)"
        ),
    ),
    "synthetic_forecast": TaskSpecEnriched(
        name="synthetic_forecast",
        domain=DomainType.TIMESERIES,
        task_families=("sequence",),
        input_shape=(32,),
        output_dim=1,
        cost_class=CostClass.CHEAP,
        primary_objective="validation_loss",
        # Measured mean-predictor val MSE on the sine split: 0.516.
        pass_bar=0.516,
        objectives=(
            TaskObjective(
                "validation_loss",
                "minimize",
                "log",
                1.0,
                True,
                "val_loss",
                "task",
                "MSE loss",
            ),
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                0.5,
                True,
                "val_acc",
                "task",
                "Negative MSE as accuracy proxy",
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="recurrent",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("timeseries", "forecasting", "synthetic"),
        description="Synthetic sine-wave forecasting",
    ),
    "pendulum_state": TaskSpecEnriched(
        name="pendulum_state",
        domain=DomainType.SCIENTIFIC,
        task_families=("scientific",),
        input_shape=(3,),  # sin(theta), cos(theta), theta_dot
        output_dim=3,  # next sin(theta), cos(theta), theta_dot
        cost_class=CostClass.CHEAP,
        primary_objective="validation_loss",
        # Measured mean-predictor val MSE on the next-state targets: 1.331.
        pass_bar=1.331,
        objectives=(
            TaskObjective(
                "validation_loss",
                "minimize",
                "log",
                1.0,
                True,
                "val_loss",
                "task",
                "MSE on the next pendulum state",
            ),
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                0.5,
                True,
                "val_acc",
                "task",
                "Negative MSE as accuracy proxy",
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("scientific", "simulation", "physics", "pendulum"),
        description="Pendulum one-step state prediction (offline ODE integration)",
    ),
    "lorenz_state": TaskSpecEnriched(
        name="lorenz_state",
        domain=DomainType.SCIENTIFIC,
        task_families=("scientific",),
        input_shape=(3,),  # x, y, z
        output_dim=3,  # next x, y, z
        cost_class=CostClass.CHEAP,
        primary_objective="validation_loss",
        # Measured mean-predictor val MSE on the next-state targets: 67.415.
        pass_bar=67.415,
        objectives=(
            TaskObjective(
                "validation_loss",
                "minimize",
                "log",
                1.0,
                True,
                "val_loss",
                "task",
                "MSE on the next Lorenz state",
            ),
            TaskObjective(
                "validation_accuracy",
                "maximize",
                "minmax",
                0.5,
                True,
                "val_acc",
                "task",
                "Negative MSE as accuracy proxy",
            ),
            TaskObjective(
                "walltime_total", "minimize", "minmax", 0.3, True, "walltime_s", "cost"
            ),
            TaskObjective(
                "param_count", "minimize", "minmax", 0.2, True, "param_count", "cost"
            ),
        ),
        geometry_hint="feedforward",
        typical_batch_size=32,
        typical_lr=1e-3,
        tags=("scientific", "simulation", "physics", "lorenz", "chaotic"),
        description="Lorenz one-step state prediction (offline integration)",
    ),
}


class TaskRegistry:
    """Registry of enriched task specifications for cross-domain coverage."""

    def __init__(self) -> None:
        self._enrichments = TASK_ENRICHMENTS
        # Verify all supported tasks have enrichments
        missing = set(SUPPORTED_TASKS) - set(self._enrichments.keys())
        if missing:
            # Create default enrichments for missing tasks
            for task in missing:
                self._enrichments[task] = self._default_enrichment(task)

    def _default_enrichment(self, name: str) -> TaskSpecEnriched:
        """Create default enrichment for unknown tasks."""
        return TaskSpecEnriched(
            name=name,
            domain=DomainType.UNKNOWN,
            cost_class=CostClass.MEDIUM,
            primary_objective="validation_accuracy",
            objectives=(
                TaskObjective(
                    "validation_accuracy",
                    "maximize",
                    "minmax",
                    1.0,
                    True,
                    "val_acc",
                    "task",
                ),
                TaskObjective(
                    "validation_loss", "minimize", "log", 0.5, True, "val_loss", "task"
                ),
            ),
            description=f"Auto-generated enrichment for {name}",
        )

    def get(self, name: str) -> TaskSpecEnriched:
        """Get enriched task spec."""
        return self._enrichments.get(name, self._default_enrichment(name))

    def task_ids(self) -> tuple[str, ...]:
        """Every registered task name, sorted: the census a launcher validates."""
        return tuple(sorted(self._enrichments))

    def __contains__(self, name: str) -> bool:
        return name in self._enrichments

    def __iter__(self):
        return iter(self._enrichments.values())

    def by_domain(self, domain: DomainType) -> list[TaskSpecEnriched]:
        """Get all tasks for a domain."""
        return [t for t in self._enrichments.values() if t.domain == domain]

    def by_cost_class(self, cost: CostClass) -> list[TaskSpecEnriched]:
        """Get all tasks for a cost class."""
        return [t for t in self._enrichments.values() if t.cost_class == cost]

    def all_domains(self) -> set[DomainType]:
        """Get all domains present in the registry."""
        return {t.domain for t in self._enrichments.values()}

    def coverage_matrix(self) -> dict[DomainType, int]:
        """Count tasks per domain."""
        counts: dict[DomainType, int] = {}
        for task in self._enrichments.values():
            counts[task.domain] = counts.get(task.domain, 0) + 1
        return counts

    def unmeasured_objectives_report(self) -> dict[str, list[str]]:
        """Report unmeasured objectives per task."""
        report = {}
        for name, task in self._enrichments.items():
            unmeasured = [o.name for o in task.unmeasured_objectives()]
            if unmeasured:
                report[name] = unmeasured
        return report


def normalize_per_task_baseline(
    raw_values: dict[str, float],
    task_name: str,
    baseline_values: dict[str, float] | None = None,
) -> dict[str, float]:
    """Normalize raw values per task against baseline (ruler-relative).

    This implements F0b: raw values across vision/language/RL/graph are not
    comparable, so normalize against that task's online baseline.

    Args:
        raw_values: Raw objective values {objective_name: value}
        task_name: Task name for task-specific normalization
        baseline_values: Baseline values for the same objectives

    Returns:
        Normalized values where 0 = baseline, <0 = better than baseline
    """
    from computronium.experiment.optimization.multi_objective import (
        normalize_value,
    )
    from computronium.experiment.registry.task_registry import TaskRegistry

    registry = TaskRegistry()
    task_spec = registry.get(task_name)
    objectives = task_spec.measured_objectives()

    normalized = {}
    for obj in objectives:
        raw = raw_values.get(obj.name)
        if raw is None:
            continue

        baseline = baseline_values.get(obj.name) if baseline_values else None

        if baseline is not None:
            # Ruler-relative: (value - baseline) / baseline for ratios, or value - baseline for differences
            if obj.direction == "maximize":
                # For accuracy: (value - baseline) / baseline
                normalized[obj.name] = (raw - baseline) / max(abs(baseline), 1e-12)
            else:
                # For loss/perplexity/time: (baseline - value) / baseline
                normalized[obj.name] = (baseline - raw) / max(abs(baseline), 1e-12)
        else:
            # Fallback: use minmax normalization
            normalized[obj.name] = normalize_value(raw, obj.normalizer, obj.direction)

    return normalized


def get_task_registry() -> TaskRegistry:
    """Get the global task registry."""
    return TaskRegistry()


__all__ = [
    "TASK_ENRICHMENTS",
    "CostClass",
    "DomainType",
    "PassBar",
    "TaskObjective",
    "TaskRegistry",
    "TaskSpecEnriched",
    "get_task_registry",
    "normalize_per_task_baseline",
    "primary_pass_bar",
]
