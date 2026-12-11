"""The lab's report: census, findings, contrasts, clusters and the gap.

Every number names its ruler, its box and its n. A contrast is a paired
difference against the reference box at the same seed; its verdict is
``claim``, ``coordinate`` or ``negative``, never a bare "best". A store with
records always has findings: the outcome census, whether the cell ran, the
distribution, the clustering and the extremes are read before any "cannot".
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import median
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from computronium.lab.cell import CellResult
    from computronium.lab.space import Box
    from computronium.lab.stats import Contrast
    from computronium.lab.store import Store

__all__ = [
    "RUNG_NAMES",
    "BoxSummary",
    "Profile",
    "RanRow",
    "TensorCell",
    "census",
    "clusters",
    "contrasts",
    "direction_for",
    "effect_tensor",
    "extremes",
    "findings",
    "gap",
    "metric_for",
    "pareto",
    "primary_objective",
    "profiles",
    "ran",
    "render",
    "render_profiles",
    "render_tensor",
    "ruler_for",
    "top_boxes",
]

AXIS_NAMES = (
    "substrate",
    "geometry",
    "dynamics",
    "plasticity",
    "credit",
    "update",
)

#: The promotion ladder: a report names the rung it reads, never a bare number.
RUNG_NAMES = (
    "wired",
    "trains",
    "viable",
    "pre-registered claim",
    "HPO",
)


def primary_objective(task: str) -> tuple[str, str]:
    """The task's primary metric key and its direction, from one lookup."""
    from computronium.experiment.registry.task_registry import get_task_registry

    spec = get_task_registry().get(task)
    objective = next(
        (o for o in spec.objectives if o.name == spec.primary_objective), None
    )
    if objective is None or objective.payload_key is None:
        return "val_acc", "maximize"
    return objective.payload_key, objective.direction


def metric_for(task: str) -> str:
    """The task's own primary metric key, never a guessed one."""
    return primary_objective(task)[0]


def direction_for(task: str) -> Literal["minimize", "maximize"]:
    """Whether the primary metric is better higher or lower."""
    return "minimize" if primary_objective(task)[1] == "minimize" else "maximize"


def ruler_for(results: Sequence[CellResult], task: str, metric: str | None) -> str:
    """The ruler a task's cells name: the caller's, a row's own, its declaration.

    A store may mix tasks with different rulers (``val_acc`` beside
    ``mean_reward``); each cell is read on its own scale, so a query over the
    whole store never reads one task's cells on another task's ruler.
    """
    if metric is not None:
        return metric
    for result in results:
        if result.spec.task == task and result.ruler:
            return result.ruler
    return metric_for(task)


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _ok(results: Iterable[CellResult], task: str) -> list[CellResult]:
    return [
        result
        for result in results
        if result.spec.task == task and result.status == "ok"
    ]


def census(results: Iterable[CellResult]) -> dict[str, dict[str, int]]:
    """Count every outcome by task; a failed cell is a row, not a silence."""
    counts: dict[str, dict[str, int]] = {}
    for result in results:
        task = counts.setdefault(result.spec.task, {})
        task[result.status] = task.get(result.status, 0) + 1
        task["total"] = task.get("total", 0) + 1
    return dict(sorted(counts.items()))


@dataclass(frozen=True, slots=True)
class RanRow:
    """Did the cell run? Its epochs, its walltime and its heartbeat."""

    task: str
    cells: int
    ok: int
    epochs_done: int
    epochs_requested: int
    walltime_s: float | None
    heartbeat_age_s: float | None


def ran(results: Iterable[CellResult]) -> list[RanRow]:
    """Did the cell run? The epochs it completed and the clock it paid."""
    grouped: dict[str, list[CellResult]] = {}
    for result in results:
        grouped.setdefault(result.spec.task, []).append(result)
    out: list[RanRow] = []
    for task, cells in sorted(grouped.items()):
        done = [cell for cell in cells if cell.status == "ok"]
        wall = [cell.walltime_s for cell in done]
        beat = [
            cell.heartbeat_age_s for cell in cells if cell.heartbeat_age_s is not None
        ]
        out.append(
            RanRow(
                task=task,
                cells=len(cells),
                ok=len(done),
                epochs_done=sum(cell.epochs for cell in done),
                epochs_requested=sum(cell.spec.epochs for cell in done),
                walltime_s=None if not wall else median(wall),
                heartbeat_age_s=None if not beat else median(beat),
            )
        )
    return out


@dataclass(frozen=True, slots=True)
class BoxSummary:
    """One box's measured cells, averaged over its seeds."""

    box: Box
    metric: float
    std: float
    seeds: int
    params: int

    def to_dict(self) -> dict[str, object]:
        return {
            "box": self.box.to_dict(),
            "metric": self.metric,
            "std": self.std,
            "seeds": self.seeds,
            "params": self.params,
        }


def summaries(
    results: Iterable[CellResult], task: str, metric: str
) -> list[BoxSummary]:
    """One summary per box: the mean ruler over its measured seeds."""
    grouped: dict[str, list[CellResult]] = {}
    for result in _ok(results, task):
        if result.score(metric) is not None:
            grouped.setdefault(result.spec.box.key(), []).append(result)
    out: list[BoxSummary] = []
    for rows in grouped.values():
        values = [row.score(metric) for row in rows]
        clean = [float(value) for value in values if value is not None]
        if not clean:
            continue
        mean = _mean(clean)
        params = sorted(row.param_count for row in rows)[len(rows) // 2]
        out.append(
            BoxSummary(
                box=rows[0].spec.box,
                metric=mean,
                std=(sum((value - mean) ** 2 for value in clean) / len(clean)) ** 0.5,
                seeds=len(clean),
                params=int(params),
            )
        )
    return sorted(out, key=lambda summary: summary.metric, reverse=True)


def top_boxes(
    results: Iterable[CellResult], task: str, metric: str, n: int = 10
) -> list[BoxSummary]:
    """The n boxes with the highest mean ruler at this task."""
    return summaries(results, task, metric)[:n]


def _difference(box: Box, reference: Box) -> dict[str, str]:
    return {
        axis: getattr(box, axis)
        for axis in AXIS_NAMES
        if getattr(box, axis) != getattr(reference, axis)
    }


def _contrast_label(difference: dict[str, str]) -> str:
    return ", ".join(f"{axis}={value}" for axis, value in difference.items())


def _paired_by_move(
    rows: Sequence[CellResult], reference: Box, metric: str
) -> dict[str, list[tuple[float, float]]]:
    """Collect every one-axis treatment with its reference value, by seed."""
    by_seed: dict[int, dict[str, CellResult]] = {}
    for result in rows:
        if result.score(metric) is None:
            continue
        by_seed.setdefault(result.spec.seed, {})[result.spec.box.key()] = result
    reference_key = reference.key()
    grouped: dict[str, list[tuple[float, float]]] = {}
    for cells in by_seed.values():
        control = cells.get(reference_key)
        if control is None:
            continue
        control_value = control.score(metric)
        if control_value is None:
            continue
        for key, treatment in cells.items():
            if key == reference_key:
                continue
            difference = _difference(treatment.spec.box, reference)
            if len(difference) != 1:
                continue
            value = treatment.score(metric)
            if value is None:
                continue
            grouped.setdefault(_contrast_label(difference), []).append((
                float(value),
                float(control_value),
            ))
    return grouped


def reference_clean(
    results: Iterable[CellResult], task: str, reference: Box, metric: str | None = None
) -> bool:
    """Whether the control cleared its own bar: an unclean control claims nothing.

    A star against a reference that has not had its primary knob laddered
    compares a tuned arm with an untuned one (measured 2026-12-07 on xor: the
    reference sat at chance, three one-axis moves reached 1.0, and the ladder
    showed the cause was ``update.step_size=0.01``). The contrast is real
    arithmetic on two boxes; it is not evidence, because the box is not clean.
    """
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    bar = primary_pass_bar(get_task_registry().get(task))
    if bar is None:
        return False
    rows = list(results)
    ruler = ruler_for(rows, task, metric)
    values = [
        value
        for result in _ok(rows, task)
        if result.spec.box.key() == reference.key()
        and (value := result.score(ruler)) is not None
    ]
    if not values:
        return False
    mean = _mean([float(value) for value in values])
    return mean > bar.value if bar.direction == "maximize" else mean < bar.value


def paired_differences(
    results: Iterable[CellResult], task: str, reference: Box, metric: str
) -> dict[str, list[float]]:
    """Per-seed treatment-minus-control differences, by one-axis move.

    The cross-task pool reads differences, not intervals: a bootstrap CI
    cannot be re-pooled without inventing its standard error, but the paired
    values that produced it can be.
    """
    grouped = _paired_by_move(_ok(results, task), reference, metric)
    return {
        label: [treatment - control for treatment, control in pairs]
        for label, pairs in grouped.items()
    }


def contrasts(
    results: Iterable[CellResult],
    task: str,
    reference: Box,
    metric: str,
) -> list[Contrast]:
    """Every one-axis move against the reference, paired by replicate seed.

    A verdict is downgraded to ``coordinate`` when the control has not
    cleared its own bar: the interval is arithmetic, the claim is evidence.
    """
    from dataclasses import replace

    from computronium.lab.stats import floor_for, margin_for, paired_contrast

    grouped = _paired_by_move(_ok(results, task), reference, metric)
    margin = margin_for(task)
    floor = floor_for(task)
    clean = reference_clean(results, task, reference, metric)
    out: list[Contrast] = []
    for label, pairs in sorted(grouped.items()):
        contrast = paired_contrast(
            label,
            [pair[0] for pair in pairs],
            [pair[1] for pair in pairs],
            margin=margin,
            floor=floor,
        )
        if not clean and contrast.verdict != "coordinate":
            contrast = replace(contrast, verdict="coordinate", stop="unclean_control")
        out.append(contrast)
    return out


def findings(
    results: Iterable[CellResult],
    task: str,
    reference: Box,
    metric: str,
    *,
    store: Store | None = None,
) -> dict[str, int]:
    """Count the findings: claims, negatives, coordinates, defects, gaps.

    A claim or a negative comes from a contrast; a defect, a capability gap or
    an unattributed row comes from triage. A finding is counted once, by its
    strongest statement, never once per table: a store's ledger is the defect
    count it recorded, so the triage is not added on top of it.
    """
    from computronium.lab.defects import open_defects
    from computronium.lab.triage import triage

    counts: dict[str, int] = {
        "claim": 0,
        "negative": 0,
        "coordinate": 0,
        "defect": 0,
        "capability_gap": 0,
        "unattributed": 0,
    }
    for contrast in contrasts(results, task, reference, metric):
        counts[contrast.verdict] += 1
    for result in () if store is not None else results:
        if result.spec.task != task:
            continue
        kind = triage(result).kind
        if kind in {"defect", "capability_gap", "unattributed"}:
            counts[kind] += 1
    if store is not None:
        counts["defect"] += len(open_defects(store, task=task))
    return counts


def clusters(results: Iterable[CellResult]) -> list[tuple[str, str, int, int]]:
    """Every axis value's cells and their failures, worst rate first."""
    cells: dict[tuple[str, str], int] = {}
    failures: dict[tuple[str, str], int] = {}
    for result in results:
        for axis in AXIS_NAMES:
            key = (axis, getattr(result.spec.box, axis))
            cells[key] = cells.get(key, 0) + 1
            if result.status != "ok":
                failures[key] = failures.get(key, 0) + 1
    rows = [
        (axis, value, count, failures.get((axis, value), 0))
        for (axis, value), count in cells.items()
    ]
    return sorted(rows, key=lambda row: (-row[3], -row[2], row[0], row[1]))


def extremes(
    results: Iterable[CellResult], task: str, metric: str
) -> tuple[BoxSummary | None, BoxSummary | None]:
    """The best and worst measured box at the task, named with their boxes."""
    ranked = summaries(results, task, metric)
    if not ranked:
        return None, None
    if direction_for(task) == "maximize":
        return ranked[0], ranked[-1]
    return ranked[-1], ranked[0]


def gap(results: Iterable[CellResult], task: str, reference: Box) -> list[str]:
    """The missing instruments: each one names the claim it would unlock."""
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )
    from computronium.lab.stats import MIN_SEEDS

    rows = [result for result in results if result.spec.task == task]
    problems: list[str] = []
    spec = get_task_registry().get(task)
    if primary_pass_bar(spec) is None:
        problems.append(
            f"`{task}` declares no bar: a PASS is not decidable (the bar is the ruler)"
        )
    ok = _ok(rows, task)
    seeds = {result.spec.seed for result in ok}
    reference_rows = [
        result for result in ok if result.spec.box.key() == reference.key()
    ]
    if not reference_rows:
        problems.append(
            "the reference box has no row: every comparison is missing its control"
        )
    elif len(seeds) < MIN_SEEDS:
        problems.append(
            f"n={len(seeds)} paired seeds; a claim needs {MIN_SEEDS} "
            "(the missing seeds are the missing power)"
        )
    if rows and not reference_clean(rows, task, reference, metric_for(task)):
        problems.append(
            "the control is at or below its bar: ladder the reference's primary "
            "knob before reading any contrast (an under-tuned control is not "
            "evidence)"
        )
    if spec.primary_objective in {
        objective.name for objective in spec.unmeasured_objectives()
    }:
        problems.append(
            f"the primary objective `{spec.primary_objective}` is unmeasured on "
            f"`{task}`: the run names a ruler it cannot read"
        )
    return problems


@dataclass(frozen=True, slots=True)
class Frontier:
    """One non-dominated box: the ruler it maximizes and the cost it pays."""

    box: Box
    metric: float
    params: int

    def to_dict(self) -> dict[str, object]:
        return {"box": self.box.to_dict(), "metric": self.metric, "params": self.params}


def pareto(results: Iterable[CellResult], task: str, metric: str) -> list[Frontier]:
    """The boxes no other box beats on both the ruler and the param count."""
    points = [
        Frontier(box=summary.box, metric=summary.metric, params=summary.params)
        for summary in summaries(results, task, metric)
    ]
    front: list[Frontier] = []
    for point in points:
        dominated = any(
            other.metric >= point.metric
            and other.params <= point.params
            and (other.metric > point.metric or other.params < point.params)
            for other in points
            if other is not point
        )
        if not dominated:
            front.append(point)
    return sorted(front, key=lambda point: point.params)


def _box_label(box: Box, reference: Box | None = None) -> str:
    if reference is not None:
        difference = _difference(box, reference)
        label = "**reference**" if not difference else _contrast_label(difference)
    else:
        label = f"{box.geometry}/{box.credit}/{box.update}"
    params = box.params_dict()
    if params:
        knobs = ", ".join(f"{name}={value:g}" for name, value in sorted(params.items()))
        label = f"{label} ({knobs})"
    return label


def _failures(results: Sequence[CellResult]) -> list[tuple[tuple[str, str], int]]:
    """Count every non-ok row by its status and its first cause."""
    counts: dict[tuple[str, str], int] = {}
    for result in results:
        if result.status == "ok":
            continue
        cause = (result.error or "").replace("|", "/").replace("\n", " ")[:120]
        key = (result.status, cause)
        counts[key] = counts.get(key, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def _fmt(value: float | None, digits: int = 4) -> str:
    return "—" if value is None else f"{value:+.{digits}f}"


def _census_section(lines: list[str], results: Sequence[CellResult]) -> None:
    lines += [
        "## Census",
        "",
        "| task | total | ok | error | timeout | crash |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, counts in census(results).items():
        lines.append(
            f"| {name} | {counts.get('total', 0)} | {counts.get('ok', 0)} | "
            f"{counts.get('error', 0)} | {counts.get('timeout', 0)} | "
            f"{counts.get('crash', 0)} |"
        )


def _ran_section(lines: list[str], results: Sequence[CellResult]) -> None:
    lines += [
        "",
        "## Did it run",
        "",
        "| task | ok | epochs done/requested | median walltime s | heartbeat age s |",
        "|---|---:|---|---:|---:|",
    ]
    for row in ran(results):
        lines.append(
            f"| {row.task} | {row.ok} | {row.epochs_done}/{row.epochs_requested} | "
            f"{'—' if row.walltime_s is None else f'{row.walltime_s:.2f}'} | "
            f"{'—' if row.heartbeat_age_s is None else f'{row.heartbeat_age_s:.0f}'} |"
        )


def _findings_section(
    lines: list[str],
    results: Sequence[CellResult],
    task: str,
    reference: Box,
    metric: str,
    store: Store | None,
) -> None:
    lines += ["", "## Findings", "", "| kind | n |", "|---|---:|"]
    for kind, count in findings(results, task, reference, metric, store=store).items():
        lines.append(f"| {kind} | {count} |")


def _defects_section(
    lines: list[str], store: Store | None, task: str, top: int, reference: Box
) -> None:
    if store is None:
        return
    from computronium.lab.defects import law_arms, open_defects

    defects = open_defects(store, task=task)
    if not defects:
        return
    arms = law_arms(defects, {}, reference)
    if not arms:
        return
    lines += [
        "",
        "## Open defects",
        "",
        "| mechanism | arms | probe | test |",
        "|---|---:|---|---|",
    ]
    for box, group in list(arms.values())[:top]:
        held = (
            "the store"
            if any(defect.cause == "ok" for defect in group)
            else f"`{group[0].test}`"
        )
        lines.append(f"| `{box.key()}` | {len(group)} | `{group[0].probe}` | {held} |")


def _failures_section(lines: list[str], results: Sequence[CellResult]) -> None:
    failures = _failures(results)
    if not failures:
        return
    lines += ["", "## Failures", "", "| status | cells | cause |", "|---|---:|---|"]
    for (status, error), count in failures:
        lines.append(f"| {status} | {count} | {error} |")


def _top_section(
    lines: list[str],
    results: Sequence[CellResult],
    task: str,
    ruler: str,
    reference: Box,
    top: int,
) -> None:
    lines += [
        "",
        f"## Top boxes (`{ruler}` ↑)",
        "",
        "| box | mean | std | seeds | params |",
        "|---|---:|---:|---:|---:|",
    ]
    for summary in top_boxes(results, task, ruler, top):
        lines.append(
            f"| {_box_label(summary.box, reference)} | {_fmt(summary.metric)} | "
            f"{summary.std:.4f} | {summary.seeds} | {summary.params} |"
        )


def _contrast_section(
    lines: list[str],
    results: Sequence[CellResult],
    task: str,
    reference: Box,
    ruler: str,
    top: int,
) -> None:
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    bar = primary_pass_bar(get_task_registry().get(task))
    floor = "—" if bar is None else f"{bar.floor:.3f}"
    lines += [
        "",
        f"## Star contrasts (treatment − reference, paired seeds; floor {floor})",
        "",
        "| move | n | effect | 95% CI | p | MDE | verdict |",
        "|---|---:|---:|---|---:|---:|---|",
    ]
    found = contrasts(results, task, reference, ruler)
    # A claim is the page's result: the table's top cut may drop a
    # coordinate, never a finding.
    shown = [contrast for contrast in found if contrast.verdict != "coordinate"]
    shown += [contrast for contrast in found if contrast.verdict == "coordinate"][:top]
    for contrast in shown:
        lines.append(
            f"| {contrast.label} | {contrast.n} | {_fmt(contrast.effect)} | "
            f"[{_fmt(contrast.lo)}, {_fmt(contrast.hi)}] | "
            f"{'—' if contrast.p_value is None else f'{contrast.p_value:.4f}'} | "
            f"{'—' if contrast.mde is None else f'{contrast.mde:.4f}'} | "
            f"{contrast.verdict} |"
        )


def _cluster_section(lines: list[str], results: Sequence[CellResult], top: int) -> None:
    lines += [
        "",
        "## Where the failures cluster",
        "",
        "| axis | value | cells | failed |",
        "|---|---|---:|---:|",
    ]
    for axis, value, cells, failed in clusters(results)[:top]:
        lines.append(f"| {axis} | {value} | {cells} | {failed} |")


def _extremes_section(
    lines: list[str],
    results: Sequence[CellResult],
    task: str,
    reference: Box,
    ruler: str,
) -> None:
    best, worst = extremes(results, task, ruler)
    if best is None or worst is None:
        return
    lines += [
        "",
        "## Extremes",
        "",
        "| | box | ruler | params |",
        "|---|---|---:|---:|",
        f"| best | {_box_label(best.box, reference)} | {_fmt(best.metric)} | "
        f"{best.params} |",
        f"| worst | {_box_label(worst.box, reference)} | {_fmt(worst.metric)} | "
        f"{worst.params} |",
    ]


def _pareto_section(
    lines: list[str],
    results: Sequence[CellResult],
    task: str,
    reference: Box,
    ruler: str,
) -> None:
    lines += [
        "",
        f"## Pareto (`{ruler}` ↑, params ↓)",
        "",
        "| box | mean | params |",
        "|---|---:|---:|",
    ]
    for point in pareto(results, task, ruler):
        lines.append(
            f"| {_box_label(point.box, reference)} | {_fmt(point.metric)} | "
            f"{point.params} |"
        )


def _gap_section(
    lines: list[str],
    results: Sequence[CellResult],
    task: str,
    reference: Box,
) -> None:
    missing = gap(results, task, reference)
    if not missing:
        lines += ["", "## The gap", "", "- no missing instrument found", ""]
        return
    lines += ["", "## The gap", "", *(f"- {item}" for item in missing)]


@dataclass(frozen=True, slots=True)
class TensorCell:
    """One effect-tensor cell: a primitive's effect at one task."""

    primitive: str
    task: str
    verdict: str
    effect: float | None
    n: int

    def to_dict(self) -> dict[str, object]:
        return {
            "primitive": self.primitive,
            "task": self.task,
            "verdict": self.verdict,
            "effect": self.effect,
            "n": self.n,
        }


def effect_tensor(
    results: Iterable[CellResult],
    tasks: Sequence[str],
    references: Mapping[str, Box],
    metric: str | None = None,
) -> tuple[TensorCell, ...]:
    """The effect tensor: one row per primitive, one column per task.

    A cell is a paired one-axis contrast against the task's own reference;
    a primitive absent from a task has no cell, never a zero. The tensor is
    read-only: every contrast comes from the store's existing rows.

    ``metric`` overrides every task's ruler; by default a task's cells are
    read on the ruler they name, so a store that mixes rulers is still one
    tensor and no cell is read on another task's scale.
    """
    rows = list(results)
    cells: list[TensorCell] = []
    for task in tasks:
        reference = references.get(task)
        if reference is None:
            continue
        ruler = ruler_for(rows, task, metric)
        for contrast in contrasts(rows, task, reference, ruler):
            primitive = contrast.label.partition("=")[2] or contrast.label
            cells.append(
                TensorCell(
                    primitive=primitive,
                    task=task,
                    verdict=contrast.verdict,
                    effect=contrast.effect,
                    n=contrast.n,
                )
            )
    return tuple(cells)


@dataclass(frozen=True, slots=True)
class Profile:
    """One primitive's effect across tasks: its mean, vector and cluster.

    ``mean_effect``, ``vector`` and ``loading`` are in units of each task's
    margin, so a primitive measured on ``val_acc`` and one on
    ``mean_reward`` are comparable and one number is one material effect.
    """

    primitive: str
    n: int
    mean_effect: float
    vector: tuple[float, ...]
    loading: float
    cluster: int

    def to_dict(self) -> dict[str, object]:
        return {
            "primitive": self.primitive,
            "n": self.n,
            "mean_effect": self.mean_effect,
            "vector": list(self.vector),
            "loading": self.loading,
            "cluster": self.cluster,
        }


def profiles(
    results: Iterable[CellResult],
    tasks: Sequence[str],
    references: Mapping[str, Box],
    metric: str | None = None,
) -> tuple[Profile, ...]:
    """Each primitive's effect profile: mean, SVD loading and cluster.

    The first right singular vector of the centred primitive-by-task matrix
    is the profile's loading; its sign is the cluster, because a primitive
    whose effect changes sign across tasks is task-dependent, not pooled.
    Missing cells are omitted, so a profile names only measured tasks.

    Each task's effect is divided by its own margin, so the profile's unit
    is one material effect: a ``mean_effect`` of +2 is two margins better
    than the reference, whatever ruler the task declares.
    """
    import numpy as np

    from computronium.lab.stats import margin_for

    tensor = effect_tensor(results, tasks, references, metric)
    by_primitive: dict[str, dict[str, float]] = {}
    for cell in tensor:
        if cell.effect is not None:
            by_primitive.setdefault(cell.primitive, {})[cell.task] = cell.effect
    if not by_primitive:
        return ()
    by_primitive = {
        primitive: {task: effect / margin_for(task) for task, effect in row.items()}
        for primitive, row in by_primitive.items()
    }
    columns = [
        task for task in tasks if any(task in row for row in by_primitive.values())
    ]
    matrix = np.array(
        [
            [row.get(task, math.nan) for task in columns]
            for row in by_primitive.values()
        ],
        dtype=float,
    )
    filled = np.nan_to_num(matrix, nan=0.0)
    if filled.shape[0] > 1 and filled.shape[1] > 1:
        _, _, right = np.linalg.svd(filled - filled.mean(axis=0), full_matrices=False)
        vector = right[0]
    else:
        vector = np.ones(filled.shape[1] if filled.shape[1] else 1)
    out: list[Profile] = []
    for index, (primitive, row) in enumerate(by_primitive.items()):
        values = [row[task] for task in columns if task in row]
        loading = float(np.dot(filled[index], vector)) if len(vector) else 0.0
        out.append(
            Profile(
                primitive=primitive,
                n=len(values),
                mean_effect=sum(values) / len(values),
                vector=tuple(row[task] for task in columns if task in row),
                loading=loading,
                cluster=0 if loading == 0 else (1 if loading > 0 else -1),
            )
        )
    return tuple(out)


def render_tensor(
    cells: Sequence[TensorCell],
    tasks: Sequence[str],
    *,
    format: Literal["markdown", "json", "csv"] = "markdown",
) -> str:
    """Render the effect tensor in one of the query's three formats."""
    import csv
    import io
    import json

    rows = list(cells)
    if format == "json":
        return json.dumps([cell.to_dict() for cell in rows], indent=2)
    if format == "csv":
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(["primitive", "task", "verdict", "effect", "n"])
        for cell in rows:
            writer.writerow([
                cell.primitive,
                cell.task,
                cell.verdict,
                cell.effect,
                cell.n,
            ])
        return stream.getvalue()
    lines = [
        "| primitive | " + " | ".join(tasks) + " |",
        "|---|" + "---|" * len(tasks),
    ]
    by_primitive: dict[str, dict[str, TensorCell]] = {}
    for cell in rows:
        by_primitive.setdefault(cell.primitive, {})[cell.task] = cell
    for primitive, columns in sorted(by_primitive.items()):
        rendered = [
            (
                "—"
                if task not in columns
                else f"{columns[task].verdict} {_fmt(columns[task].effect)}"
            )
            for task in tasks
        ]
        lines.append(f"| {primitive} | " + " | ".join(rendered) + " |")
    return "\n".join(lines)


def render_profiles(
    rows: Sequence[Profile],
    *,
    format: Literal["markdown", "json", "csv"] = "markdown",
) -> str:
    """Render each primitive's effect profile in the query's three formats."""
    import csv
    import io
    import json

    if format == "json":
        return json.dumps([row.to_dict() for row in rows], indent=2)
    if format == "csv":
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(["primitive", "n", "mean_effect", "loading", "cluster"])
        for row in rows:
            writer.writerow([
                row.primitive,
                row.n,
                row.mean_effect,
                row.loading,
                row.cluster,
            ])
        return stream.getvalue()
    lines = [
        "| primitive | n | mean effect (margins) | loading | cluster |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row.primitive} | {row.n} | {_fmt(row.mean_effect)} | "
            f"{_fmt(row.loading)} | {row.cluster:+d} |"
        )
    return "\n".join(lines)


def render(
    results: Iterable[CellResult],
    task: str,
    reference: Box,
    *,
    metric: str | None = None,
    top: int = 10,
    store: Store | None = None,
    rung: int | None = None,
) -> str:
    """The markdown report: every table names its ruler, its rung and its n."""
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    rows = list(results)
    ruler = metric or metric_for(task)
    bar = primary_pass_bar(get_task_registry().get(task))
    bar_text = f"{bar.value:.3f} ({bar.direction})" if bar else "no declared bar"
    rung_text = (
        "not declared (read-only query)"
        if rung is None
        else f"{rung} ({RUNG_NAMES[rung] if 0 <= rung < len(RUNG_NAMES) else 'unknown'})"
    )
    cost_s = sum(result.walltime_s for result in rows)
    lines = [
        f"# Lab report: {task}",
        "",
        f"- ruler: `{ruler}` (bar {bar_text})",
        f"- rung: {rung_text}",
        f"- reference box: `{reference.key()}`",
        f"- cells: {len(rows)}",
        f"- cost: {cost_s:.1f} s wall clock across {len(rows)} cells",
        "",
    ]
    _census_section(lines, rows)
    _ran_section(lines, rows)
    _findings_section(lines, rows, task, reference, ruler, store)
    _defects_section(lines, store, task, top, reference)
    _failures_section(lines, rows)
    _top_section(lines, rows, task, ruler, reference, top)
    _contrast_section(lines, rows, task, reference, ruler, top)
    _cluster_section(lines, rows, top)
    _extremes_section(lines, rows, task, reference, ruler)
    _pareto_section(lines, rows, task, reference, ruler)
    _gap_section(lines, rows, task, reference)
    return "\n".join(lines) + "\n"
