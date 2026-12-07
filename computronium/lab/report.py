"""The lab's report: census, top boxes, star contrasts and the frontier.

Every number names its ruler, its box and its n. A contrast is a paired
difference against the reference box at the same seed; its verdict is
``claim``, ``coordinate`` or ``negative``, never a bare "best".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from computronium.lab.cell import CellResult
    from computronium.lab.space import Box
    from computronium.lab.stats import Contrast

__all__ = [
    "census",
    "contrasts",
    "direction_for",
    "metric_for",
    "pareto",
    "primary_objective",
    "render",
    "top_boxes",
]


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
    rows = list(results)
    census: dict[str, dict[str, int]] = {}
    for result in rows:
        counts = census.setdefault(result.spec.task, {})
        counts[result.status] = counts.get(result.status, 0) + 1
        counts["total"] = counts.get("total", 0) + 1
    return dict(sorted(census.items()))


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
        params = sorted(row.param_count for row in rows)[len(rows) // 2]
        out.append(
            BoxSummary(
                box=rows[0].spec.box,
                metric=_mean(clean),
                std=(sum((v - _mean(clean)) ** 2 for v in clean) / len(clean)) ** 0.5,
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
        for axis in (
            "substrate",
            "geometry",
            "dynamics",
            "plasticity",
            "credit",
            "update",
        )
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
            label = _contrast_label(difference)
            grouped.setdefault(label, []).append((float(value), float(control_value)))
    return grouped


def contrasts(
    results: Iterable[CellResult],
    task: str,
    reference: Box,
    metric: str,
) -> list[Contrast]:
    """Every one-axis move against the reference, paired by replicate seed."""
    from computronium.lab.stats import margin_for, paired_contrast

    grouped = _paired_by_move(_ok(results, task), reference, metric)
    margin = margin_for(task)
    return [
        paired_contrast(
            label,
            [pair[0] for pair in pairs],
            [pair[1] for pair in pairs],
            margin=margin,
        )
        for label, pairs in sorted(grouped.items())
    ]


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
        Frontier(box=s.box, metric=s.metric, params=s.params)
        for s in summaries(results, task, metric)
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
    difference = _difference(box, reference) if reference is not None else {}
    if reference is not None:
        if not difference:
            return "**reference**"
        label = ", ".join(f"{axis}={value}" for axis, value in difference.items())
    else:
        label = f"{box.geometry}/{box.credit}/{box.update}"
    params = box.params_dict()
    if params:
        knobs = ", ".join(f"{k}={v:g}" for k, v in sorted(params.items()))
        label = f"{label} ({knobs})"
    return label


def _failures(
    results: Sequence[CellResult],
) -> list[tuple[tuple[str, str], int]]:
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


def render(
    results: Iterable[CellResult],
    task: str,
    reference: Box,
    *,
    metric: str | None = None,
    top: int = 10,
) -> str:
    """The markdown report: every table names its ruler and its n."""
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    rows = list(results)
    ruler = metric or metric_for(task)
    bar = primary_pass_bar(get_task_registry().get(task))
    bar_text = f"{bar.value:.3f} ({bar.direction})" if bar else "no declared bar"
    lines = [
        f"# Lab report: {task}",
        "",
        f"- ruler: `{ruler}` (bar {bar_text})",
        f"- reference box: `{reference.key()}`",
        f"- cells: {len(rows)}",
        "",
        "## Census",
        "",
        "| task | total | ok | error | timeout | crash |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, counts in census(rows).items():
        lines.append(
            f"| {name} | {counts.get('total', 0)} | {counts.get('ok', 0)} | "
            f"{counts.get('error', 0)} | {counts.get('timeout', 0)} | "
            f"{counts.get('crash', 0)} |"
        )
    failures = _failures(rows)
    if failures:
        lines += [
            "",
            "## Failures",
            "",
            "| status | cells | cause |",
            "|---|---:|---|",
        ]
        for (status, error), count in failures:
            lines.append(f"| {status} | {count} | {error} |")
    lines += [
        "",
        f"## Top boxes (`{ruler}` ↑)",
        "",
        "| box | mean | std | seeds | params |",
        "|---|---:|---:|---:|---:|",
    ]
    for summary in top_boxes(rows, task, ruler, top):
        lines.append(
            f"| {_box_label(summary.box, reference)} | {_fmt(summary.metric)} | "
            f"{summary.std:.4f} | {summary.seeds} | {summary.params} |"
        )
    lines += [
        "",
        "## Star contrasts (treatment − reference, paired seeds)",
        "",
        "| move | n | effect | 95% CI | p | MDE | verdict |",
        "|---|---:|---:|---|---:|---:|---|",
    ]
    for contrast in contrasts(rows, task, reference, ruler):
        lines.append(
            f"| {contrast.label} | {contrast.n} | {_fmt(contrast.effect)} | "
            f"[{_fmt(contrast.lo)}, {_fmt(contrast.hi)}] | "
            f"{'—' if contrast.p_value is None else f'{contrast.p_value:.4f}'} | "
            f"{'—' if contrast.mde is None else f'{contrast.mde:.4f}'} | "
            f"{contrast.verdict} |"
        )
    lines += [
        "",
        f"## Pareto (`{ruler}` ↑, params ↓)",
        "",
        "| box | mean | params |",
        "|---|---:|---:|",
    ]
    for point in pareto(rows, task, ruler):
        lines.append(
            f"| {_box_label(point.box)} | {_fmt(point.metric)} | {point.params} |"
        )
    return "\n".join(lines) + "\n"
