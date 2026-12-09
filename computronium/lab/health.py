"""The health matrix: every primitive, every task, one honest cell each.

A star measures the axes against a control; this measures the *ontology*:
one cell per primitive per task at the task's own floor, classified against
the task's bar. The output is the queue — a primitive that cannot clear its
bar on any task is broken, and its row says which way it failed.

A cell that is legal, composes and trains above the bar is healthy. Everything
else is work, and the classification is the same triage the rest of the lab
uses, so a health row and a defect row read the same way.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from computronium.lab.cell import CellResult

__all__ = [
    "BASELINE",
    "KINDS",
    "Health",
    "KindSpec",
    "Regression",
    "baseline",
    "check",
    "health",
    "instrument_ratio",
    "kind_counts",
    "matrix",
    "read",
    "render",
    "render_regressions",
    "summarize",
    "write",
]

#: The committed baseline: the values a later run must not regress.
BASELINE = Path("configs/lab/health_baseline.json")

HealthKind = Literal[
    "healthy",  # ok and above the bar
    "below_bar",  # ok, legal, and at or below the bar
    "illegal",  # the ontology refuses this box as declared: not the primitive
    "instrument",  # the instrument failed: never a verdict on the primitive
    "error",  # raised inside the cell: a fault to triage
    "timeout",  # over its watchdog
    "crash",  # the worker died
]


@dataclass(frozen=True, slots=True)
class KindSpec:
    """One health kind's declaration: the one home every reader derives from.

    ``work`` enters the queue, ``measured`` counts as a verdict row,
    ``mark``/``legend`` render the matrix, ``rank`` picks the best row per
    primitive, ``word`` is the per-primitive verdict when every measured
    row carries this kind, and ``mechanism`` is the queue's sentence.
    """

    work: bool
    measured: bool
    mark: str
    rank: int
    word: str
    legend: str
    mechanism: str


#: Every kind, once (TODO128 R2): matrix, queue and report derive their
#: per-kind facts from here instead of re-listing the kinds.
KINDS: MappingProxyType[HealthKind, KindSpec] = MappingProxyType({
    "healthy": KindSpec(False, True, "+", 0, "healthy", "clears the bar", ""),
    "below_bar": KindSpec(
        True,
        True,
        "-",
        1,
        "broken on every task",
        "is at or below it",
        "does not train above the midpoint of the bar and the control",
    ),
    "illegal": KindSpec(
        False,
        True,
        "I",
        2,
        "inapplicable",
        "the box is illegal",
        "the ontology refuses this box as declared",
    ),
    "error": KindSpec(
        True,
        True,
        "E",
        3,
        "broken on every task",
        "raised",
        "raised inside the cell",
    ),
    "timeout": KindSpec(
        True,
        True,
        "T",
        4,
        "broken on every task",
        "timed out",
        "over its watchdog at the task's learning floor",
    ),
    "crash": KindSpec(
        True, True, "X", 5, "broken on every task", "crashed", "the worker died"
    ),
    "instrument": KindSpec(
        False, False, "?", 6, "instrument", "the machine refused", ""
    ),
})


@dataclass(frozen=True, slots=True)
class Health:
    """One primitive's row: where it was measured and how it did."""

    axis: str
    primitive: str
    task: str
    status: str
    kind: HealthKind
    value: float | None
    bar: float | None
    error: str | None = None
    #: The box that produced the row: a value without its box is a claim.
    box: str = ""

    @property
    def is_work(self) -> bool:
        """Whether this row names something to fix.

        An ``illegal`` row is not work: the ontology refused the box as
        declared — a pairing ``validate`` forbids, or a topology the cell does
        not supply. That is a defect in the design, not in the primitive, and
        a queue entry for it would ask the next session to fix a rule the
        registry already knows cannot compose this way (TODO127 D17).

        An ``instrument`` row is not work either: the GPU ran out of memory,
        the driver failed to initialise, or a worker was lost under shared
        load. Measured 2026-12-08: 37 of 43 ``error`` rows in the 3-task
        matrix were CUBLAS allocation failures at three workers, and reading
        them as broken primitives was the largest source of false defects
        (TODO128 R0).
        """
        return KINDS[self.kind].work

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> Health:
        return cls(
            axis=str(data["axis"]),
            primitive=str(data["primitive"]),
            task=str(data["task"]),
            status=str(data["status"]),
            kind=str(data["kind"]),  # type: ignore[arg-type]
            value=None if data.get("value") is None else float(data["value"]),  # type: ignore[arg-type]
            bar=None if data.get("bar") is None else float(data["bar"]),  # type: ignore[arg-type]
            error=None if data.get("error") is None else str(data["error"]),
            box=str(data.get("box", "")),
        )


def health(
    results: Iterable[CellResult],
    *,
    tasks: Sequence[str],
    axes: Sequence[str] | None = None,
) -> list[Health]:
    """Classify the stored cells into one row per axis value per task.

    Only the single-axis moves against a reference are read: a row is a
    primitive's own health, so a cell that moved two axes is not counted. The
    verdict is relative to the control, not to the chance bar: a rule that
    moves its weights 1e-4 per step sits at the init model's accuracy, which
    clears a chance bar and trains nothing (measured 2026-12-07: four update
    rules read exactly 0.131 on digits against a 0.100 bar while the control
    read 0.889).
    """
    from computronium.lab.space import AXES

    wanted = tuple(axes or AXES)
    stored = list(results)
    controls = _controls(stored, tasks)
    best: dict[tuple[str, str, str], Health] = {}
    for result in stored:
        if result.spec.task not in tasks:
            continue
        moved = [
            axis
            for axis in AXES
            if axis in wanted and _moved_axis(result, axis) is not None
        ]
        if len(moved) != 1:
            continue
        axis = moved[0]
        primitive = getattr(result.spec.box, axis)
        value = result.score(result.ruler) if result.ruler else None
        row = Health(
            axis=axis,
            primitive=primitive,
            task=result.spec.task,
            status=result.status,
            kind=_kind(result, value, controls.get(result.spec.task)),
            value=value,
            bar=result.bar,
            error=result.error,
            box=result.spec.box.key(),
        )
        # One row per primitive per task: the best declared point is the
        # primitive's health (rung 2), not its first or its last cell.
        key = (axis, primitive, result.spec.task)
        held = best.get(key)
        if held is None or _better(row, held, result.direction):
            best[key] = row
    return list(best.values())


def _better(candidate: Health, held: Health, direction: str) -> bool:
    """Whether ``candidate`` is the stronger row: a kind rank, then the value."""
    if KINDS[candidate.kind].rank != KINDS[held.kind].rank:
        return KINDS[candidate.kind].rank < KINDS[held.kind].rank
    if candidate.value is None or held.value is None:
        return candidate.value is not None
    return (
        candidate.value > held.value
        if direction == "maximize"
        else candidate.value < held.value
    )


def _controls(results: Sequence[CellResult], tasks: Sequence[str]) -> dict[str, float]:
    """Each task's control value: the best cell that moved no axis."""
    from computronium.lab.space import AXES, Box

    default = Box()
    best: dict[str, float] = {}
    for result in results:
        if result.spec.task not in tasks:
            continue
        if any(
            getattr(result.spec.box, axis) != getattr(default, axis) for axis in AXES
        ):
            continue
        value = result.score(result.ruler) if result.ruler else None
        if value is None:
            continue
        best[result.spec.task] = max(best.get(result.spec.task, value), value)
    return best


def _moved_axis(result: CellResult, axis: str) -> str | None:
    """The value on ``axis`` when the box differs from the default there."""
    from computronium.lab.space import Box

    default = getattr(Box(), axis)
    value = getattr(result.spec.box, axis)
    return value if value != default else None


def _kind(result: CellResult, value: float | None, control: float | None) -> HealthKind:
    """Healthy means the cell trains, not merely that it beats chance.

    The bar says "learned something a trivial predictor cannot"; the control
    says "learned this task". A cell is healthy when it lands nearer the
    control than chance — the midpoint is the ruler, so a rule that moves its
    weights 1e-4 per step and sits at the init model's accuracy reads as
    broken (measured 2026-12-07: four update rules read exactly 0.131 on
    digits against a 0.100 bar and a 0.889 control). Without a control the
    bar alone decides, and the task's margin is the tolerance.
    """
    from computronium.experiment.schema.record import FailureCause
    from computronium.lab.stats import margin_for

    if result.cause == FailureCause.ILLEGAL:
        return "illegal"
    # Legacy rows stored before the typed instrument cause carry the
    # device's own words in their error text; a re-read names them
    # instrument instead of reading a machine failure as a broken
    # primitive (TODO128 B6; measured 8 such rows in sweep126).
    # Uncaused rows re-read the same way: sweep128's sticky-context
    # fallout was stored with no cause at all (measured 825 rows).
    from computronium.lab.instrument import is_instrument_text

    if result.cause == FailureCause.INSTRUMENT or (
        (result.cause is None or result.cause == FailureCause.RUNTIME_ERROR)
        and result.error
        and is_instrument_text(result.error)
    ):
        return "instrument"
    if result.status in {"error", "timeout", "crash"}:
        return result.status  # type: ignore[return-value]
    if value is None or result.bar is None:
        return "below_bar"
    if control is None:
        margin = margin_for(result.spec.task)
        above = (
            value > result.bar + margin
            if result.direction == "maximize"
            else value < result.bar - margin
        )
        return "healthy" if above else "below_bar"
    midpoint = (result.bar + control) / 2.0
    trains = value > midpoint if result.direction == "maximize" else value < midpoint
    return "healthy" if trains else "below_bar"


def matrix(
    results: Sequence[CellResult], axes: Sequence[str] | None = None
) -> list[Health]:
    """The whole matrix the store holds: its own tasks, and every axis.

    A matrix written from the slice a run walked is that slice's, not the
    store's: measured 2026-12-08, ``comp health --axis credit`` wrote 18 of the
    store's 67 rows over the file the queue reads (TODO127 D20). The tasks are
    the store's own declarations, so a run of one task keeps another's rows.
    """
    stored = list(results)
    tasks = sorted({result.spec.task for result in stored})
    return health(stored, tasks=tasks, axes=axes)


def summarize(rows: Sequence[Health], axes: Sequence[str]) -> dict[str, dict[str, int]]:
    """Count each axis's primitives by kind: the one-line dashboard."""
    out: dict[str, dict[str, int]] = {}
    for axis in axes:
        counts: dict[str, int] = {}
        for row in rows:
            if row.axis == axis:
                counts[row.kind] = counts.get(row.kind, 0) + 1
        out[axis] = counts
    return out


def kind_counts(rows: Sequence[Health]) -> dict[HealthKind, int]:
    """Every health kind's count: zero where no row carries the kind.

    The kinds are derived from ``HealthKind`` itself, so the count a witness
    prints (`comp status --json`) cannot drift from the kinds the matrix
    assigns (TODO128 R0b).
    """
    counts = dict.fromkeys(KINDS, 0)
    for row in rows:
        counts[row.kind] = counts.get(row.kind, 0) + 1
    return counts


def instrument_ratio(rows: Sequence[Health]) -> tuple[int, int]:
    """``(instrument, verdict)``: rows naming the machine, rows naming a primitive.

    A verdict row is every non-instrument row: healthy, below bar, illegal,
    error, timeout or crash each say something about the primitive or its
    design, where an instrument row says the measurement never happened.
    """
    counts = kind_counts(rows)
    instrument = counts["instrument"]
    return instrument, sum(counts.values()) - instrument


def render(rows: Sequence[Health], axes: Sequence[str], tasks: Sequence[str]) -> str:
    """The matrix: one row per primitive, one column per task."""
    lines = [
        "# Primitive health",
        "",
        "- one cell per primitive per task, at the task's own learning floor",
        "- "
        + ", ".join(f"`{spec.mark}` {spec.legend}" for spec in KINDS.values())
        + ", `.` not measured",
        "",
        "| axis | primitive | " + " | ".join(tasks) + " | verdict |",
        "|---|---|" + "---|" * len(tasks) + "---|",
    ]
    keys = sorted({(row.axis, row.primitive) for row in rows})
    for axis, primitive in keys:
        cells: list[str] = []
        kinds: list[HealthKind] = []
        for task in tasks:
            row = next(
                (
                    r
                    for r in rows
                    if r.axis == axis and r.primitive == primitive and r.task == task
                ),
                None,
            )
            if row is None:
                cells.append(".")
                continue
            kinds.append(row.kind)
            mark = KINDS[row.kind].mark
            cells.append(f"{mark} {row.value:.3f}" if row.value is not None else mark)
        measured: list[HealthKind] = [kind for kind in kinds if KINDS[kind].measured]
        words = {KINDS[kind].word for kind in measured}
        verdict = (
            "instrument"
            if not measured
            else next(iter(words))
            if len(words) == 1 and words <= {"healthy", "inapplicable"}
            else "broken on every task"
            if "healthy" not in words
            else "mixed"
        )
        lines.append(
            f"| {axis} | {primitive} | " + " | ".join(cells) + f" | {verdict} |"
        )
    return "\n".join(lines) + "\n"


def write(path: Path, rows: Sequence[Health]) -> None:
    """Persist the matrix where the queue and the next session read it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([row.to_dict() for row in rows], indent=2, sort_keys=True),
        encoding="utf-8",
    )


def read(path: Path) -> list[Health]:
    """Read a stored matrix; an absent file is an empty matrix, not an error."""
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Health.from_dict(row) for row in data]


def baseline(rows: Sequence[Health]) -> list[Health]:
    """The committed baseline: every row, with its box and value."""
    return list(rows)


@dataclass(frozen=True, slots=True)
class Regression:
    """A primitive that was healthy in the baseline and is not now."""

    axis: str
    primitive: str
    task: str
    old_kind: str
    old_value: float | None
    old_box: str
    new_kind: str
    new_value: float | None
    new_box: str


def check(rows: Sequence[Health], baseline_rows: Sequence[Health]) -> list[Regression]:
    """The baseline's healthy rows that the current matrix no longer holds.

    A row is compared only when the current run measured it: ``--check`` on a
    slice must not call the axes it did not walk regressions. A measured row
    that fell from ``healthy`` to any other kind is the regression, and the
    report names both values and both boxes.
    """
    current = {(row.axis, row.primitive, row.task): row for row in rows}
    regressions: list[Regression] = []
    for old in baseline_rows:
        if old.kind != "healthy":
            continue
        new = current.get((old.axis, old.primitive, old.task))
        if new is None or new.kind == "healthy":
            continue
        regressions.append(
            Regression(
                axis=old.axis,
                primitive=old.primitive,
                task=old.task,
                old_kind=old.kind,
                old_value=old.value,
                old_box=old.box,
                new_kind=new.kind,
                new_value=new.value,
                new_box=new.box,
            )
        )
    return regressions


def render_regressions(regressions: Sequence[Regression]) -> str:
    """One line per regression, naming the old value, the new one and both boxes."""
    if not regressions:
        return "health --check: no regression against the baseline\n"
    lines = [
        f"health --check: {len(regressions)} regression(s)",
        "",
        "| axis | primitive | task | was | now | box (was -> now) |",
        "|---|---|---|---|---|---|",
    ]
    for row in regressions:
        was = (
            f"{row.old_kind} {row.old_value:.4f}"
            if row.old_value is not None
            else row.old_kind
        )
        now = (
            f"{row.new_kind} {row.new_value:.4f}"
            if row.new_value is not None
            else row.new_kind
        )
        lines.append(
            f"| {row.axis} | {row.primitive} | {row.task} | {was} | {now} | "
            f"`{row.old_box}` -> `{row.new_box}` |"
        )
    return "\n".join(lines) + "\n"
