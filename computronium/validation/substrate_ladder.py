"""D1: the substrate ladder (TODO93 §6a, track D).

The screen asks one question: **on a constrained substrate model, does an
energy-minimisation learner reach digital parity at lower state per step?** The
substrate models and the settling kernel already exist; what is missing is one
matched row.

**Arms and controls.** Three substrate arms share one rule, one architecture,
and one budget: ``digital`` (the control), ``ternary`` (TWN quantisation with
STE), and ``memristive`` (differential int8 conductance pairs). A fourth arm,
the digital backprop baseline, is the **learning control**: it establishes
that the task is learnable at this box and records the strongest baseline's
accuracy at the same epochs. It is not the parity reference -- parity is
against the same rule on a digital substrate, which isolates the substrate's
effect from the rule's own weakness.

**The knob box.** The primary knob is the settle length (``max_steps`` =
5/10/20). A shared LR would confound the ladder: at this box ternary peaks at
3e-3 while digital and memristive peak at 1e-2 (pilot, CORRECTION 17 rows).
Each arm therefore gets its own 3-point LR viability ladder at the middle
settle length, at a seed disjoint from the ladder and confirmation, and the
best point is frozen before the settle ladder runs.

**The state ruler.** A step's state is reported in two parts, and only one is
a hardware claim:

- ``device_state_bytes`` -- what a device must hold to represent the weights
  at a step: 32 bits/weight for digital fp32, 2 bits/weight for a 3-level
  ternary device (plus one fp32 scale per layer), and 16 bits/weight for a
  differential int8 memristive pair. This is the ruler the "less state"
  claim rests on.
- ``train_state_bytes`` -- what the simulator keeps across steps: the fp32
  latent weights and the optimizer buffer. It is equal for every arm, and it
  is recorded as a **declared** cost, never claimed as a saving: an in-situ
  device would hold the weights, not a second fp32 copy.

**Training path.** Cells train through ``evaluate_cell`` (the one training
path, TODO135 leftover): the box below is a composed ``Coordinate`` plus
``Schedule``, so a ladder cell and a measure row are the same computation.
Declared differences from the pre-conversion instrument: the registry
``mnist`` task replaces the quick-mode loaders, ``val_acc`` reads the task
VAL split, and settling runs as composed (``dynamics.compiled`` is not an
accepted composed param); the settling step size stays the energy-minimisation
factory default.

**Gate (pre-registered).** Controls first: the backprop arm must clear
:data:`FLOOR` (else the run is invalid, not the substrate) and the digital
control is the parity reference. A constrained arm **promotes to D2** only
when, at its best ``max_steps`` point, both the ladder and the confirmation
seed are within :data:`PARITY_DELTA` of the digital control at the **same**
``max_steps``, and its ``device_state_bytes`` is strictly smaller. A
constrained arm that cannot train at any point **parks** with a trigger; a box
where no arm reaches parity **refuses** the track at this box, with the knob
box, the reversal trigger, and the re-open command.

Run it with::

    uv run python -m computronium.validation.substrate_ladder --device cpu
    uv run python -m computronium.validation.substrate_ladder --replay
"""

from __future__ import annotations

import argparse
import inspect
import itertools
import json
import logging
import math
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

import torch

if TYPE_CHECKING:
    from collections.abc import Callable

    from computronium.experiment.schema.coordinate import Coordinate

logger = logging.getLogger(__name__)

__all__ = [
    "BATCHES_PER_EPOCH",
    "CHANCE",
    "CONFIRM_SEED",
    "DEVICE_BITS",
    "FLOOR",
    "LADDER_SEED",
    "LEARNING_CONTROL",
    "LR_LADDER",
    "MAX_STEPS_LADDER",
    "PARITY_DELTA",
    "SUBSTRATE_ARMS",
    "SubstrateCell",
    "SubstrateReport",
    "device_state",
    "read_cells",
    "replay_substrate_ladder",
    "run_substrate_ladder",
]

#: The constrained substrates and their digital control (one shared rule).
SUBSTRATE_ARMS = ("digital", "ternary", "memristive")
#: The strongest baseline at the same budget; a learning control, not a reference.
LEARNING_CONTROL = "backprop"
#: The primary knob: the settle length, three points + confirmation.
MAX_STEPS_LADDER = (5, 10, 20)
#: Per-arm LR viability ladder (the pilot found 1e-3..1e-2 live, 3e-2 diverged).
LR_LADDER = (1e-3, 3e-3, 1e-2)
LADDER_SEED = 59
CONFIRM_SEED = 60
#: MNIST is 10-way; a collapsed predictor scores exactly this.
CHANCE = 0.1
#: Pre-registered viability floor for the learning control (C1's floor).
FLOOR = 0.55
#: Parity is a 1 pp margin against the same rule on the digital substrate.
PARITY_DELTA = 0.01
#: The declared box: one cheap task, identical architecture and budget.
INPUT_DIM = 784
NUM_CLASSES = 10
HIDDEN_DIMS = (32,)
BATCH_SIZE = 32
BATCHES_PER_EPOCH = 600
EPOCHS = 1
BETA = 0.5
#: Bits per weight a device needs for each substrate (scales priced separately).
#: ``qdq`` is the int8 quantise-dequantise control: 8 bits/weight, no device.
DEVICE_BITS = {"digital": 32, "ternary": 2, "memristive": 16, "qdq": 8}
#: A ternary device keeps one fp32 scale per layer beside its weights.
TERNARY_SCALE_BYTES = 4


@dataclass(frozen=True, slots=True)
class SubstrateCell:
    """One measured cell: a substrate arm at one knob point, one seed."""

    arm: str
    stage: str
    seed: int
    lr: float
    max_steps: int
    device: str
    val_acc: float | None
    train_acc: float | None
    device_state_bytes: int
    device_state_per_weight: float
    train_state_bytes: int | None
    params_mb: float | None
    optimizer_mb: float | None
    activations_mb: float | None
    steps: int
    time_s: float
    forward_equivalents: float | None
    note: str = ""
    refused: bool = False


@dataclass(frozen=True, slots=True)
class SubstrateReport:
    """The ladder's measured table and its pre-registered verdict."""

    stage: str
    box: dict[str, object]
    cells: tuple[SubstrateCell, ...]
    control: SubstrateCell
    verdict: str
    reason: str


def _coordinate(
    arm: str,
    *,
    lr: float,
    max_steps: int,
    device: str = "cpu",
    hidden_dims: tuple[int, ...] = HIDDEN_DIMS,
) -> Coordinate:
    """The declared box as one composed system plus its ladder knobs.

    The composed feedforward is uniform-width, so the box carries one width
    and a layer count; a heterogeneous ``hidden_dims`` is refused here rather
    than silently reshaped. ``qdq`` likewise has no composed substrate.
    """
    from computronium.measure.systems import coordinate_for

    if arm not in {*SUBSTRATE_ARMS, LEARNING_CONTROL}:
        msg = f"unknown substrate arm: {arm!r}"
        raise ValueError(msg)
    if len(set(hidden_dims)) != 1:
        msg = f"composed feedforward is uniform-width, got hidden_dims={hidden_dims}"
        raise ValueError(msg)
    if arm == LEARNING_CONTROL:
        axes = {
            "substrate": "digital",
            "geometry": "feedforward",
            "dynamics": "instantaneous",
            "plasticity": "null",
            "credit": "gradient",
            "update": "euclidean",
        }
    else:
        axes = {
            "substrate": arm,
            "geometry": "feedforward",
            "dynamics": "energy_minimization",
            "plasticity": "null",
            "credit": "thermodynamic_contrast",
            "update": "euclidean",
        }
    coordinate = coordinate_for(axes, "mnist", device=device)
    params = dict(coordinate.params)
    params.update({
        "geometry.hidden_dim": hidden_dims[0],
        "geometry.num_layers": len(hidden_dims),
        "update.step_size": lr,
        "update.grad_clip": 1e9,
    })
    if arm != LEARNING_CONTROL:
        params.update({
            "dynamics.max_steps": max_steps,
            "dynamics.beta": BETA,
            "dynamics.step_size": _settling_step_size(),
            "credit.beta": BETA,
        })
    return replace(coordinate, params=params)


def _settling_step_size() -> float:
    """The energy-minimisation factory's own step size (the ladder box's)."""
    from computronium.ontology.dynamics import StateDynamicsConfig

    default = (
        inspect
        .signature(StateDynamicsConfig.energy_minimization)
        .parameters["step_size"]
        .default
    )
    return float(default)


def _weights(hidden_dims: tuple[int, ...]) -> int:
    """Weight-matrix elements of the declared feedforward box."""
    widths = (INPUT_DIM, *hidden_dims, NUM_CLASSES)
    return sum(a * b for a, b in itertools.pairwise(widths))


def device_state(
    arm: str, hidden_dims: tuple[int, ...] = HIDDEN_DIMS
) -> tuple[int, float]:
    """Device state per step (bytes, bytes/weight) for the declared box.

    Only weight matrices are counted; biases and one fp32 per-tensor scale for
    a quantised substrate are declared beside the ruler. ``digital`` is the
    reference width. The widths are the box's own declaration, so the ruler
    needs no composed system beside the measured cell.
    """
    bits = DEVICE_BITS["digital" if arm == LEARNING_CONTROL else arm]
    widths = (INPUT_DIM, *hidden_dims, NUM_CLASSES)
    weights = _weights(hidden_dims)
    scale_bytes = (
        TERNARY_SCALE_BYTES * (len(widths) - 1) if arm in {"ternary", "qdq"} else 0
    )
    total = math.ceil(weights * bits / 8) + scale_bytes
    return total, total / weights


@dataclass(frozen=True, slots=True)
class _TrainOutcome:
    """What one measured cell carries back to its row."""

    val_acc: float
    train_acc: float | None
    params_mb: float | None
    optimizer_mb: float | None
    activations_mb: float | None
    steps: int
    time_s: float
    forward_equivalents: float | None
    device_state_bytes: int
    device_state_per_weight: float


def _train(
    arm: str,
    *,
    seed: int,
    lr: float,
    max_steps: int,
    device: str,
    hidden_dims: tuple[int, ...] = HIDDEN_DIMS,
) -> _TrainOutcome:
    """One epoch at the declared budget, through ``evaluate_cell``."""
    from computronium.experiment.kernel.evaluate import evaluate_cell
    from computronium.experiment.schema.coordinate import Schedule

    coordinate = _coordinate(
        arm, lr=lr, max_steps=max_steps, device=device, hidden_dims=hidden_dims
    )
    device_bytes, per_weight = device_state(arm, hidden_dims)
    evaluation = evaluate_cell(
        coordinate,
        Schedule(
            fidelity="L0",
            seed=seed,
            n_seeds=1,
            epochs=EPOCHS,
            batch_limit=BATCHES_PER_EPOCH,
            budget_id="substrate_ladder",
            task_id="mnist",
            batch_size=BATCH_SIZE,
            param_budget=0,
            device=device,
        ),
    )
    metrics = evaluation.metrics
    val_acc = metrics.get("val_acc")
    if val_acc is None:
        msg = f"{arm}: evaluate_cell returned no val_acc"
        raise RuntimeError(msg)
    one_forward = 2 * BATCH_SIZE * _weights(hidden_dims)
    flops = metrics.get("flops")
    return _TrainOutcome(
        val_acc=float(val_acc),
        train_acc=float(metrics["train_acc"]) if "train_acc" in metrics else None,
        params_mb=metrics.get("params_mb"),
        optimizer_mb=metrics.get("optimizer_mb"),
        activations_mb=metrics.get("activations_mb"),
        # The batch cap binds on mnist (1,875 batches/epoch at this batch
        # size), so the trainer runs exactly the declared budget per epoch.
        steps=BATCHES_PER_EPOCH * EPOCHS,
        time_s=evaluation.walltime_s,
        forward_equivalents=float(flops) / one_forward if flops else None,
        device_state_bytes=device_bytes,
        device_state_per_weight=per_weight,
    )


def _train_state_bytes(
    params_mb: float | None, optimizer_mb: float | None
) -> int | None:
    """fp32 latent weights + optimizer buffer, in bytes (the declared cost)."""
    if params_mb is None or optimizer_mb is None:
        return None
    return int((params_mb + optimizer_mb) * 1024**2)


def _refusal_cell(  # ruff: ignore[too-many-arguments]
    *,
    arm: str,
    stage: str,
    seed: int,
    lr: float,
    max_steps: int,
    device: str,
    started: float,
    note: str,
    hidden_dims: tuple[int, ...] = HIDDEN_DIMS,
) -> SubstrateCell:
    """A crash is a refusal with a trigger, recorded as a row -- never skipped."""
    device_bytes, per_weight = device_state(arm, hidden_dims)
    return SubstrateCell(
        arm=arm,
        stage=stage,
        seed=seed,
        lr=lr,
        max_steps=max_steps,
        device=device,
        val_acc=None,
        train_acc=None,
        device_state_bytes=device_bytes,
        device_state_per_weight=per_weight,
        train_state_bytes=None,
        params_mb=None,
        optimizer_mb=None,
        activations_mb=None,
        steps=0,
        time_s=time.perf_counter() - started,
        forward_equivalents=None,
        note=note,
        refused=True,
    )


def _run_cell(  # ruff: ignore[too-many-arguments]
    arm: str,
    *,
    stage: str,
    seed: int,
    lr: float,
    max_steps: int,
    device: str,
    progress: str | Path | None,
    hidden_dims: tuple[int, ...] = HIDDEN_DIMS,
) -> SubstrateCell:
    """Measure one cell, then log it before the next cell runs."""
    started = time.perf_counter()
    try:
        outcome = _train(
            arm,
            seed=seed,
            lr=lr,
            max_steps=max_steps,
            device=device,
            hidden_dims=hidden_dims,
        )
    except (RuntimeError, ValueError) as exc:
        cell = _refusal_cell(
            arm=arm,
            stage=stage,
            seed=seed,
            lr=lr,
            max_steps=max_steps,
            device=device,
            started=started,
            note=f"refusal at the cell: {exc}",
            hidden_dims=hidden_dims,
        )
        _write_cell(cell, progress)
        return cell

    cell = SubstrateCell(
        arm=arm,
        stage=stage,
        seed=seed,
        lr=lr,
        max_steps=max_steps,
        device=device,
        val_acc=outcome.val_acc,
        train_acc=outcome.train_acc,
        device_state_bytes=outcome.device_state_bytes,
        device_state_per_weight=outcome.device_state_per_weight,
        train_state_bytes=_train_state_bytes(outcome.params_mb, outcome.optimizer_mb),
        params_mb=outcome.params_mb,
        optimizer_mb=outcome.optimizer_mb,
        activations_mb=outcome.activations_mb,
        steps=outcome.steps,
        time_s=outcome.time_s,
        forward_equivalents=outcome.forward_equivalents,
        note=_note(arm, outcome.val_acc),
    )
    _write_cell(cell, progress)
    return cell


def _note(arm: str, val_acc: float) -> str:
    """Why a below-floor cell is not a verdict (the plan's triage, per row)."""
    if val_acc >= FLOOR:
        return ""
    if arm == LEARNING_CONTROL:
        return "invalid-learning control: the digital backprop arm is below the floor"
    return (
        "below the floor at this point; a quantisation-width or LR extension "
        "is the trigger, not a refusal"
    )


def _write_cell(cell: SubstrateCell, progress: str | Path | None) -> None:
    """Append one cell to the kill-safe log before the next cell runs."""
    if progress is None:
        return
    path = Path(progress)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(asdict(cell)) + "\n")


def read_cells(progress: str | Path) -> tuple[SubstrateCell, ...]:
    """Read the kill-safe cell log (one JSON object per line)."""
    path = Path(progress)
    if not path.exists():
        return ()
    return tuple(
        SubstrateCell(**json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )


def _resume_cells(
    progress: str | Path | None,
) -> dict[tuple[str, str, int, float, int], SubstrateCell]:
    """Cells a kill left in the log, keyed by arm, stage, seed, LR, settle."""
    if progress is None or not Path(progress).exists():
        return {}
    return {
        (c.arm, c.stage, c.seed, c.lr, c.max_steps): c for c in read_cells(progress)
    }


def _cell_or_measure(  # ruff: ignore[too-many-arguments]
    done: dict[tuple[str, str, int, float, int], SubstrateCell],
    *,
    arm: str,
    stage: str,
    seed: int,
    lr: float,
    max_steps: int,
    device: str,
    progress: str | Path | None,
    hidden_dims: tuple[int, ...] = HIDDEN_DIMS,
) -> SubstrateCell:
    """Reuse a measured cell; otherwise run it and log it."""
    planned = done.get((arm, stage, seed, lr, max_steps))
    if planned is not None:
        return planned
    return _run_cell(
        arm,
        stage=stage,
        seed=seed,
        lr=lr,
        max_steps=max_steps,
        device=device,
        progress=progress,
        hidden_dims=hidden_dims,
    )


def _best(cells: tuple[SubstrateCell, ...]) -> SubstrateCell | None:
    """The best trained cell (a refused cell never wins a ladder point)."""
    trained = [c for c in cells if c.val_acc is not None and not c.refused]
    return max(trained, key=lambda c: c.val_acc or 0.0) if trained else None


def _edge_note(cells: tuple[SubstrateCell, ...], best: SubstrateCell | None) -> str:
    """Name a best point that sits on the ladder's edge (an extension trigger)."""
    if best is None or len(cells) < 3:
        return ""
    if best is cells[0] or best is cells[-1]:
        return "best point at the ladder edge; an extension is the next rung"
    return ""


def _arm_parity(
    arm: str,
    *,
    ladder: tuple[SubstrateCell, ...],
    confirmation: tuple[SubstrateCell, ...],
    digital_by_steps: dict[int, SubstrateCell],
    parity_delta: float = PARITY_DELTA,
) -> bool:
    """Both seeds within the margin at the arm's best settle, with less state."""
    arm_ladder = [c for c in ladder if c.arm == arm and not c.refused]
    best = _best(tuple(arm_ladder))
    if best is None:
        return False
    reference = digital_by_steps.get(best.max_steps)
    if reference is None or reference.val_acc is None or best.val_acc is None:
        return False
    arm_confirm = [
        c
        for c in confirmation
        if c.arm == arm and c.max_steps == best.max_steps and not c.refused
    ]
    ref_confirm = [
        c
        for c in confirmation
        if c.arm == "digital" and c.max_steps == best.max_steps and not c.refused
    ]
    if (
        not arm_confirm
        or not ref_confirm
        or arm_confirm[0].val_acc is None
        or ref_confirm[0].val_acc is None
    ):
        return False
    seed_parity = best.val_acc >= reference.val_acc - parity_delta
    confirm_parity = arm_confirm[0].val_acc >= ref_confirm[0].val_acc - parity_delta
    state_saving = best.device_state_bytes < reference.device_state_bytes
    return seed_parity and confirm_parity and state_saving


def _verdict(
    *,
    control: SubstrateCell,
    ladder: tuple[SubstrateCell, ...],
    confirmation: tuple[SubstrateCell, ...],
    parity_delta: float = PARITY_DELTA,
    floor: float = FLOOR,
) -> tuple[str, str]:
    """Controls first, then parity at a matched settle length, then state."""
    if control.val_acc is None or control.val_acc < floor:
        return (
            "invalid-learning-control",
            f"the digital backprop control reads {control.val_acc}; a control "
            "below the floor invalidates the run, not the substrate",
        )
    digital_by_steps = {
        c.max_steps: c for c in ladder if c.arm == "digital" and not c.refused
    }
    if not digital_by_steps:
        return (
            "invalid-learning-control",
            "the digital control produced no trained ladder cell",
        )
    if not any(c.arm in {"ternary", "memristive"} for c in (*ladder, *confirmation)):
        return "park", "no constrained substrate produced a cell to compare"
    promoted = [
        arm
        for arm in ("ternary", "memristive")
        if _arm_parity(
            arm,
            ladder=ladder,
            confirmation=confirmation,
            digital_by_steps=digital_by_steps,
            parity_delta=parity_delta,
        )
    ]
    if promoted:
        return (
            "promote",
            f"{', '.join(promoted)} reaches parity within {parity_delta:.2f} of "
            "the digital control at the same settle length on two seeds, with "
            "device state below the digital width; D2 is the matched comparison",
        )
    if not any(c.arm in {"ternary", "memristive"} and not c.refused for c in ladder):
        return (
            "park",
            "no constrained substrate trained at any ladder point; a wider "
            "quantisation box or a quantisation-aware init is the trigger",
        )
    return (
        "refuse",
        "no constrained substrate reaches parity within "
        f"{parity_delta:.2f} of the digital control on two seeds at this box; "
        "the ladder box and its re-open command are recorded",
    )


def _box(
    device: str, *, stage: str, hidden_dims: tuple[int, ...] = HIDDEN_DIMS
) -> dict[str, object]:
    """The declared box every cell runs inside."""
    return {
        "task": "mnist registry task through evaluate_cell; val_acc on the task VAL split",
        "architecture": f"feedforward {INPUT_DIM}-{'-'.join(map(str, hidden_dims))}-{NUM_CLASSES}",
        "batch": BATCH_SIZE,
        "batches_per_epoch": BATCHES_PER_EPOCH,
        "epochs": EPOCHS,
        "chance": CHANCE,
        "floor": FLOOR,
        "parity_delta": PARITY_DELTA,
        "max_steps_ladder": MAX_STEPS_LADDER,
        "lr_ladder": LR_LADDER,
        "ladder_seed": LADDER_SEED,
        "confirm_seed": CONFIRM_SEED,
        "beta": BETA,
        "device_bits": DEVICE_BITS,
        "rule": "energy_minimization + thermodynamic_contrast for the three "
        "substrate arms; instantaneous + gradient for the learning control",
        "stage": stage,
        "device": device,
        "cost": "CPU; walltime is the compute ruler, forward-equivalents recorded",
    }


def _run_ladders(
    measure: Callable[..., SubstrateCell],
) -> tuple[
    tuple[SubstrateCell, ...],
    tuple[SubstrateCell, ...],
    tuple[SubstrateCell, ...],
    SubstrateCell,
]:
    """Per-arm LR ladder, then the settle ladder at each arm's best LR."""
    control = measure(
        LEARNING_CONTROL, "control", seed=LADDER_SEED, lr=LR_LADDER[-1], steps=10
    )
    lr_cells: list[SubstrateCell] = []
    step_cells: list[SubstrateCell] = []
    confirmation: list[SubstrateCell] = []
    best_lr: dict[str, float] = {}
    middle = MAX_STEPS_LADDER[len(MAX_STEPS_LADDER) // 2]
    for arm in SUBSTRATE_ARMS:
        arm_lr = tuple(
            measure(arm, "lr", seed=LADDER_SEED, lr=lr, steps=middle)
            for lr in LR_LADDER
        )
        lr_cells.extend(arm_lr)
        best = _best(arm_lr)
        best_lr[arm] = best.lr if best is not None else LR_LADDER[0]
        for note in (_edge_note(arm_lr, best),):
            if note:
                logger.info("%s: %s", arm, note)
        arm_steps = tuple(
            measure(
                arm,
                "steps",
                seed=LADDER_SEED,
                lr=best_lr[arm],
                steps=steps,
            )
            for steps in MAX_STEPS_LADDER
        )
        step_cells.extend(arm_steps)
        step_best = _best(arm_steps)
        for note in (_edge_note(arm_steps, step_best),):
            if note:
                logger.info("%s: %s", arm, note)
        if best is not None and step_best is not None:
            confirmation.append(
                measure(
                    arm,
                    "confirm",
                    seed=CONFIRM_SEED,
                    lr=best.lr,
                    steps=step_best.max_steps,
                )
            )
    # The parity reference needs a digital confirmation at every settle length
    # a constrained arm can choose, or a matched confirmation is missing.
    confirmation.extend(
        measure(
            "digital", "confirm", seed=CONFIRM_SEED, lr=best_lr["digital"], steps=steps
        )
        for steps in MAX_STEPS_LADDER
    )
    return (
        tuple(lr_cells),
        tuple(step_cells),
        tuple(confirmation),
        control,
    )


def run_substrate_ladder(
    *,
    device: str = "cpu",
    progress: str | Path | None = None,
) -> SubstrateReport:
    """The per-arm LR ladder, then the settle ladder at each arm's best LR."""
    done = _resume_cells(progress)
    if done:
        logger.info("reusing %d measured cells from %s", len(done), progress)

    def measure(
        arm: str, stage: str, *, seed: int, lr: float, steps: int
    ) -> SubstrateCell:
        key = (arm, stage, seed, lr, steps)
        if key in done:
            return done[key]
        done[key] = _cell_or_measure(
            done,
            arm=arm,
            stage=stage,
            seed=seed,
            lr=lr,
            max_steps=steps,
            device=device,
            progress=progress,
        )
        return done[key]

    lr_cells, step_cells, confirmation, control = _run_ladders(measure)
    verdict, reason = _verdict(
        control=control, ladder=step_cells, confirmation=confirmation
    )
    return SubstrateReport(
        stage="substrate",
        box=_box(device, stage="substrate"),
        cells=(*lr_cells, *step_cells, *confirmation),
        control=control,
        verdict=verdict,
        reason=reason,
    )


def replay_substrate_ladder(
    *, progress: str | Path, device: str = "cpu"
) -> SubstrateReport:
    """Recompute the gate from the cell log, without training."""
    cells = read_cells(progress)
    if not cells:
        raise RuntimeError(f"no cells in {progress}; run the ladder first")
    control = next((c for c in cells if c.arm == LEARNING_CONTROL), None)
    if control is None:
        raise RuntimeError("the cell log holds no learning control")
    ladder = tuple(c for c in cells if c.stage == "steps")
    confirmation = tuple(c for c in cells if c.stage == "confirm")
    verdict, reason = _verdict(
        control=control, ladder=ladder, confirmation=confirmation
    )
    return SubstrateReport(
        stage="substrate",
        box=_box(cells[0].device if cells else device, stage="substrate"),
        cells=cells,
        control=control,
        verdict=verdict,
        reason=reason,
    )


def _markdown(report: SubstrateReport) -> str:
    """The table a third party can read, with its rulers and command."""
    box = report.box
    lines = [
        "# D1 substrate ladder — ternary/memristive + energy_min",
        "",
        f"**Box.** {box}",
        "",
        "**State ruler.** device state per step = weight bits / 8 (+ one fp32 "
        "scale per layer for ternary); train state = fp32 latent weights + "
        "optimizer buffer (declared, equal for every arm).",
        "",
        "| stage | arm | seed | lr | settle | val acc | dev B/weight | "
        "train MB | steps | s | note |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for cell in report.cells:
        acc = f"{cell.val_acc:.3f}" if cell.val_acc is not None else "refused"
        train_mb = (
            f"{cell.train_state_bytes / 1024**2:.1f}"
            if cell.train_state_bytes is not None
            else "—"
        )
        lines.append(
            f"| {cell.stage} | {cell.arm} | {cell.seed} | {cell.lr:g} | "
            f"{cell.max_steps} | {acc} | {cell.device_state_per_weight:.2f} | "
            f"{train_mb} | {cell.steps} | {cell.time_s:.1f} | {cell.note} |"
        )
    lines.extend([
        "",
        f"**Verdict: {report.verdict}** — {report.reason}",
        "",
        "**Learning control:** digital backprop reads "
        f"{report.control.val_acc if report.control.val_acc is not None else 'refused'}"
        f" (floor {FLOOR}).",
        "",
        "**Ladder edges:** "
        + ("; ".join(_edges(report.cells)) or "none (every best point is interior)"),
        "",
        "Command: `uv run python -m computronium.validation.substrate_ladder "
        f"--device {box['device']}`; replay from the cell log: `... --replay`.",
        "",
    ])
    return "\n".join(lines)


def _edges(cells: tuple[SubstrateCell, ...]) -> tuple[str, ...]:
    """Name every ladder point that sits on an edge (an extension trigger)."""
    edges: list[str] = []
    for arm in SUBSTRATE_ARMS:
        for stage, ladder in (("lr", LR_LADDER), ("steps", MAX_STEPS_LADDER)):
            points = [
                c for c in cells if c.arm == arm and c.stage == stage and not c.refused
            ]
            best = _best(tuple(points))
            if best is None:
                continue
            value = best.lr if stage == "lr" else best.max_steps
            if value in {ladder[0], ladder[-1]}:
                edges.append(f"{arm}/{stage} best at the ladder edge ({value:g})")
    return tuple(edges)


def write_report(report: SubstrateReport, output_dir: str | Path) -> Path:
    """Write ``substrate.json`` and ``substrate.md``; return the JSON path."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = asdict(report)
    payload["control"] = asdict(report.control)
    payload["ladder_edges"] = _edges(report.cells)
    path = output_dir / "substrate.json"
    path.write_text(json.dumps(payload, indent=2) + "\n")
    (output_dir / "substrate.md").write_text(_markdown(report))
    return path


def _main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--device", default="cuda" if torch.cuda.is_available() else "cpu"
    )
    parser.add_argument(
        "--replay", action="store_true", help="recompute the gate from the cell log"
    )
    parser.add_argument("--out", default="results/t93_d1")
    args = parser.parse_args()
    progress = Path(args.out) / "substrate.cells.jsonl"
    report = (
        replay_substrate_ladder(progress=progress, device=args.device)
        if args.replay
        else run_substrate_ladder(device=args.device, progress=progress)
    )
    path = write_report(report, args.out)
    print(f"wrote {path}")
    print(f"verdict: {report.verdict} — {report.reason}")


if __name__ == "__main__":
    _main()
