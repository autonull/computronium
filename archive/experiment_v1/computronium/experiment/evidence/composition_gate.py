"""G0 — the one-step composition gate over the declared-legal space.

The invariant is ``legal_cell ⇒ (composes ∧ steps) ∨ refused_by_name``. A cell
the space declares legal must run one step, or the space must refuse it by
name. ``legal ∧ raises`` is the only forbidden state, and this module is the
instrument that finds it.

The gate does **not** enumerate the six-axis product (≈1.97M combinations; the
composability check per cell is the cost). It sweeps the interaction layers the
observed defects span, pinning the other axes to the family base box, plus the
five reproducer cells that named the defects in the A6/A7/A8 stores. The
space's own pruner (``iter_candidates``) decides legality, so the gate cannot
drift from what a run would propose.

Rung 0 only: one forward+backward (or one ``settle``) on a representative task
per family. No bar is read here — a below-bar cell is a coordinate result, not
a defect.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal, cast

import torch
from torch import Tensor

from computronium.experiment.kernel.compose import compose_cell_system
from computronium.experiment.kernel.evaluate import _task, task_shape
from computronium.experiment.kernel.search_space import (
    _compose_rejection,
    compiled_void_rules,
    iter_candidates,
    schedule_for,
    search_space_from_spec,
    void_refusal,
)
from computronium.experiment.schema import AxisSelection, Coordinate, RunSpec
from computronium.experiment.schema.axis import StructuralAxis
from computronium.ontology.geometry import is_sequence_geometry

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence
    from pathlib import Path

    from computronium.experiment.schema import Schedule

__all__ = [
    "BASE",
    "LAYERS",
    "MECHANISM_REVISION",
    "REPRODUCERS",
    "CompositionCache",
    "Layer",
    "Reproducer",
    "Verdict",
    "gate_verdicts",
    "layer_cells",
    "reproducer_verdicts",
    "run_verdict",
]

SEED = 0
BATCH_SIZE = 4
# Bump when a mechanism (a credit, plasticity, dynamics or the runner) changes
# in a way the cache cannot see. The cache key carries it, so a changed
# mechanism invalidates its own rows and only those rows.
MECHANISM_REVISION = "g0-2026-12-01"

BASE: tuple[tuple[str, str], ...] = (
    ("substrate", "digital"),
    ("geometry", "feedforward"),
    ("dynamics", "instantaneous"),
    ("plasticity", "null"),
    ("credit", "gradient"),
    ("update", "adam"),
)


@dataclass(frozen=True, slots=True)
class Layer:
    """One interaction layer: the swept axes and the base box around them."""

    name: str
    axes: tuple[str, ...]
    base: tuple[tuple[str, str], ...]
    task: str
    params: tuple[tuple[str, object], ...] = ()


@dataclass(frozen=True, slots=True)
class Reproducer:
    """One observed defect cell, named exactly as the store named it."""

    name: str
    task: str
    selection: tuple[tuple[str, str], ...]
    params: tuple[tuple[str, object], ...] = ()
    note: str = ""


@dataclass(frozen=True, slots=True)
class Verdict:
    """What one declared-legal cell did at rung 0."""

    layer: str
    task: str
    measurement_key: str
    selection: tuple[tuple[str, str], ...]
    status: Literal["composes", "raises", "refused"]
    defect: str | None = None

    @property
    def composes(self) -> bool:
        """Whether the cell ran one step without raising."""
        return self.status == "composes"

    @property
    def refused(self) -> bool:
        """Whether the space refused the cell by name instead of running it."""
        return self.status == "refused"


def _base(**overrides: str) -> tuple[tuple[str, str], ...]:
    values = dict(BASE)
    values.update(overrides)
    return tuple((axis, values[axis]) for axis, _name in BASE)


# Each layer is the axis set the observed defects span. The base box is the
# family box the defect lives in: D1 needs a dynamics that composes with
# fast_weights (instantaneous is already refused), D3/D4 need a recurrent
# geometry, and D5's graph family is the subject of the third layer.
LAYERS: tuple[Layer, ...] = (
    Layer(
        name="plasticity_x_credit",
        axes=("plasticity", "credit"),
        base=_base(dynamics="energy_minimization"),
        task="copy_task",
    ),
    Layer(
        name="sequence_plasticity_x_credit",
        axes=("plasticity", "credit"),
        base=_base(geometry="recurrent"),
        task="delayed_cue",
        params=(("geometry.sequence", True), ("geometry.num_layers", 1)),
    ),
    Layer(
        name="substrate_x_dynamics_x_geometry",
        axes=("substrate", "dynamics", "geometry"),
        base=BASE,
        task="cora",
    ),
    Layer(
        name="substrate_x_dynamics_x_credit",
        axes=("substrate", "dynamics", "credit"),
        base=_base(geometry="recurrent", update="schedule_free"),
        task="mnist",
    ),
    Layer(
        name="substrate_x_dynamics_x_credit_role_split",
        axes=("substrate", "dynamics", "credit"),
        base=_base(
            geometry="recurrent",
            plasticity="temporal_psi",
            update="role_split",
        ),
        task="copy_task",
    ),
)

# The five cells the A6/A7/A8 stores observed. D1's stored cell used
# ``instantaneous`` dynamics, which the declared space now refuses
# (``dynamics_plasticity_compatibility``); its live member is the same
# fast-weight × hybrid interaction on a dynamics the space admits.
REPRODUCERS: tuple[Reproducer, ...] = (
    Reproducer(
        name="D1",
        task="copy_task",
        selection=(
            ("substrate", "optical"),
            ("geometry", "feedforward"),
            ("dynamics", "energy_minimization"),
            ("plasticity", "fast_weights"),
            ("credit", "hybrid"),
            ("update", "adam"),
        ),
        note=(
            "stored cell used instantaneous dynamics; that pair is now void, "
            "so the live reproducer uses energy_minimization"
        ),
    ),
    Reproducer(
        name="D2",
        task="copy_task",
        selection=(
            ("substrate", "digital"),
            ("geometry", "feedforward"),
            ("dynamics", "instantaneous"),
            ("plasticity", "temporal_psi"),
            ("credit", "gradient"),
            ("update", "bayesian_online"),
        ),
        note="readout-replacing plasticity must be refused for gradient credit",
    ),
    Reproducer(
        name="D3",
        task="mnist",
        selection=(
            ("substrate", "quantum"),
            ("geometry", "recurrent"),
            ("dynamics", "energy_minimization"),
            ("plasticity", "routing"),
            ("credit", "thermodynamic_contrast"),
            ("update", "schedule_free"),
        ),
    ),
    Reproducer(
        name="D4",
        task="copy_task",
        selection=(
            ("substrate", "ternary"),
            ("geometry", "recurrent"),
            ("dynamics", "energy_minimization"),
            ("plasticity", "temporal_psi"),
            ("credit", "thermodynamic_contrast"),
            ("update", "role_split"),
        ),
    ),
    Reproducer(
        name="D5",
        task="cora",
        selection=(
            ("substrate", "analog"),
            ("geometry", "graph"),
            ("dynamics", "lazy"),
            ("plasticity", "closed_form_ridge"),
            ("credit", "target_inversion"),
            ("update", "schedule_free"),
        ),
        note="not reproducible at rung 0 on current code (CPU or CUDA)",
    ),
    Reproducer(
        name="D10",
        task="delayed_cue",
        selection=(
            ("substrate", "digital"),
            ("geometry", "recurrent"),
            ("dynamics", "instantaneous"),
            ("plasticity", "null"),
            ("credit", "homeostatic"),
            ("update", "euclidean"),
        ),
        params=(("geometry.sequence", True), ("geometry.num_layers", 1)),
        note=(
            "C1 found the sequence base box missing sequence=True and a "
            "one-hidden-layer width; without both, forward flattens the "
            "time axis into a 640-wide row"
        ),
    ),
    Reproducer(
        name="D11",
        task="delayed_cue",
        selection=(
            ("substrate", "digital"),
            ("geometry", "recurrent"),
            ("dynamics", "instantaneous"),
            ("plasticity", "routing"),
            ("credit", "eligibility_prop"),
            ("update", "adam"),
        ),
        params=(("geometry.sequence", True), ("geometry.num_layers", 1)),
        note=(
            "routing's per-time gate mask did not broadcast across the "
            "batch axis of a time-major sequence (4 vs 3)"
        ),
    ),
)


class CompositionCache:
    """A small persisted verdict map for the gate.

    The key is ``(mechanism revision, measurement key)``. A re-run therefore
    checks only rows whose mechanism revision or measurement changed; a stored
    raise is reused rather than re-run, so a red gate stays red until the
    mechanism is fixed and the revision moves.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._rows: dict[str, dict[str, str]] = {}
        if path is not None and path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            self._rows = {
                key: value
                for key, value in data.items()
                if key.startswith(MECHANISM_REVISION)
            }

    def key(self, measurement_key: str) -> str:
        return f"{MECHANISM_REVISION}:{measurement_key}"

    def get(self, measurement_key: str) -> Verdict | None:
        """The cached verdict, if this mechanism produced one."""
        row = self._rows.get(self.key(measurement_key))
        if row is None:
            return None
        return Verdict(
            layer=row["layer"],
            task=row["task"],
            measurement_key=measurement_key,
            selection=tuple(
                (axis, name) for axis, name in json.loads(row["selection"])
            ),
            status=row["status"],  # type: ignore[arg-type]
            defect=row.get("defect"),
        )

    def put(self, verdict: Verdict) -> None:
        """Store one verdict and persist the map."""
        self._rows[self.key(verdict.measurement_key)] = {
            "layer": verdict.layer,
            "task": verdict.task,
            "selection": json.dumps(list(verdict.selection)),
            "status": verdict.status,
            "defect": verdict.defect or "",
        }
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._rows, indent=1), encoding="utf-8")


def _coordinate(
    selection: Sequence[tuple[str, str]],
    params: Sequence[tuple[str, object]] = (),
) -> Coordinate:
    return Coordinate(**dict(selection), params=dict(params))


def _spec(
    task: str,
    *,
    base: Sequence[tuple[str, str]],
    swept: Sequence[str] = (),
) -> RunSpec:
    axes = tuple(
        AxisSelection(
            axis=StructuralAxis(axis),
            primitives=None if axis in swept else (name,),
        )
        for axis, name in base
    )
    return RunSpec(
        profile="custom",
        task=task,
        fidelity="L0",
        n_seeds=1,
        epochs=1,
        device="cpu",
        axes=axes,
    )


def _schedule(spec: RunSpec, task: str) -> Schedule:
    return schedule_for(spec, task, "L0")


def layer_cells(layer: Layer) -> Iterator[tuple[Coordinate, Schedule]]:
    """The declared-legal cells of one interaction layer.

    The family's structural params are part of the box the space screened, so
    they are merged into each yielded coordinate before the one-step run. A
    sequence box carries ``geometry.sequence`` and one hidden layer; without
    them the cell the space called legal raises in ``forward``.
    """
    spec = _spec(layer.task, base=layer.base, swept=layer.axes)
    space = search_space_from_spec(spec, tasks=(layer.task,))
    cells = list(iter_candidates(spec, space, shape=task_shape))
    for cell, schedule in cells:
        merged = (
            replace(cell, params={**cell.params, **dict(layer.params)})
            if layer.params
            else cell
        )
        yield merged, schedule
    if cells or not layer.params:
        return
    # A structural flag the space does not harvest (``geometry.sequence``) is
    # not in its hyperparameter vocabulary, so the space cannot propose the
    # cell. The exact compose path is still the judge: enumerate the layer's
    # axis values, merge the family's structural params, and yield only the
    # cells ``SystemConfig.validate`` admits.
    from itertools import product

    swept = [space.primitives(axis) for axis in layer.axes]
    for values in product(*swept):
        selection = dict(layer.base)
        selection.update(dict(zip(layer.axes, values, strict=True)))
        coordinate = Coordinate(**selection, params=dict(layer.params))
        if void_refusal(compiled_void_rules(), coordinate, layer.task):
            continue
        if _compose_rejection(coordinate, layer.task, task_shape, spec.param_budget):
            continue
        yield coordinate, _schedule(spec, layer.task)


def _trainer_inputs(
    task_name: str, system: object
) -> tuple[Tensor, Tensor, dict[str, Tensor]]:
    geometry = getattr(system, "geometry", None)
    if is_sequence_geometry(geometry):
        # A sequence task's DataLoader is not a ``get_batch`` tensor pair; the
        # gate only needs one time-major batch at the task's own width.
        shape = task_shape(task_name, "cpu")
        flat = 1
        for extent in shape.input_shape:
            flat *= extent
        time_steps = 3
        return (
            torch.randn(time_steps, BATCH_SIZE, flat),
            torch.randint(0, shape.output_dim, (time_steps, BATCH_SIZE)),
            {},
        )
    task = _task(task_name, "cpu")
    batch = task.get_batch("train", batch_size=BATCH_SIZE)
    x, y = batch[0], batch[1]
    graph_kwargs: dict[str, Tensor] = {}
    if type(x).__name__ == "Data" and hasattr(x, "x") and hasattr(x, "edge_index"):
        data = x
        graph_kwargs["edge_index"] = cast("Tensor", data.edge_index)
        data_batch = getattr(data, "batch", None)
        if data_batch is not None:
            graph_kwargs["batch"] = cast("Tensor", data_batch)
        x = data.x
        y = getattr(data, "y", y)
    x_tensor = cast("Tensor", x)
    y_tensor = cast("Tensor", y)
    geometry = getattr(system, "geometry", None)
    if (
        x_tensor.dim() > 2
        and not is_sequence_geometry(geometry)
        and getattr(geometry, "patch_size", 0) == 0
    ):
        x_tensor = x_tensor.reshape(x_tensor.size(0), -1)
    return x_tensor, y_tensor, graph_kwargs


def _run_one_step(task_name: str, coordinate: Coordinate) -> None:
    """Compose one cell and run exactly one training step on its task."""
    torch.manual_seed(SEED)
    shape = task_shape(task_name, "cpu")
    task = _task(task_name, "cpu")
    cell = compose_cell_system(
        coordinate=coordinate,
        geometry={},
        input_shape=shape.input_shape,
        output_dim=shape.output_dim,
        param_budget=0,
        task=task,
    )
    system = cell.system
    x, y, graph_kwargs = _trainer_inputs(task_name, system)
    system.train_step(x, y, **graph_kwargs)


def run_verdict(
    layer: str,
    task: str,
    coordinate: Coordinate,
    schedule: Schedule,
    *,
    cache: CompositionCache | None = None,
) -> Verdict:
    """Test one cell: compose and step, or report the raise."""
    measurement_key = coordinate.measurement_key(schedule)
    if cache is not None:
        cached = cache.get(measurement_key)
        if cached is not None:
            return cached
    try:
        _run_one_step(task, coordinate)
    except Exception as exc:
        verdict = Verdict(
            layer=layer,
            task=task,
            measurement_key=measurement_key,
            selection=tuple(
                (axis.value, getattr(coordinate, axis.value)) for axis in StructuralAxis
            ),
            status="raises",
            defect=f"{type(exc).__name__}: {exc}",
        )
    else:
        verdict = Verdict(
            layer=layer,
            task=task,
            measurement_key=measurement_key,
            selection=tuple(
                (axis.value, getattr(coordinate, axis.value)) for axis in StructuralAxis
            ),
            status="composes",
        )
    if cache is not None:
        cache.put(verdict)
    return verdict


def _declared_legal(task: str, coordinate: Coordinate) -> bool:
    spec = _spec(
        task,
        base=tuple(
            (axis.value, getattr(coordinate, axis.value)) for axis in StructuralAxis
        ),
    )
    space = search_space_from_spec(spec, tasks=(task,))
    return next(iter_candidates(spec, space, shape=task_shape), None) is not None


def _refusal(task: str, coordinate: Coordinate) -> str:
    reason = void_refusal(compiled_void_rules(), coordinate, task)
    if reason is not None:
        return reason
    compose_reason = _compose_rejection(coordinate, task, task_shape, 0)
    return f"compose: {compose_reason}" if compose_reason else "not yielded"


def reproducer_verdicts(
    *, cache: CompositionCache | None = None
) -> tuple[Verdict, ...]:
    """The five observed cells: composed-and-stepped, or refused by name."""
    verdicts: list[Verdict] = []
    for reproducer in REPRODUCERS:
        coordinate = _coordinate(reproducer.selection, reproducer.params)
        schedule = _schedule(
            _spec(reproducer.task, base=reproducer.selection),
            reproducer.task,
        )
        if not _declared_legal(reproducer.task, coordinate):
            refusal = _refusal(reproducer.task, coordinate)
            verdicts.append(
                Verdict(
                    layer=reproducer.name,
                    task=reproducer.task,
                    measurement_key=coordinate.measurement_key(schedule),
                    selection=reproducer.selection,
                    status="refused",
                    defect=refusal,
                )
            )
            continue
        verdicts.append(
            run_verdict(
                reproducer.name,
                reproducer.task,
                coordinate,
                schedule,
                cache=cache,
            )
        )
    return tuple(verdicts)


def gate_verdicts(
    *,
    cache: CompositionCache | None = None,
    layers: Sequence[Layer] = LAYERS,
) -> tuple[Verdict, ...]:
    """Run the full stratified gate, one step per declared-legal cell."""
    verdicts: list[Verdict] = []
    for layer in layers:
        for coordinate, schedule in layer_cells(layer):
            verdicts.append(
                run_verdict(
                    layer.name,
                    layer.task,
                    coordinate,
                    schedule,
                    cache=cache,
                )
            )
    verdicts.extend(reproducer_verdicts(cache=cache))
    return tuple(verdicts)
