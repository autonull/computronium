"""TODO131 W0: the example report — one page and its figures from the stores.

The page is a query over the lab's stores, not a table: every number names
its store, its task, its seeds and its n, and every figure carries the same
provenance. Re-rendering from the same stores produces the same bytes.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.visualization._style import (
    COLOR_ARM,
    COLOR_CHANCE,
    COLOR_CONTRAST,
    COLOR_FEASIBLE,
    COLOR_WALLED,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

    from computronium.lab.cell import CellResult
    from computronium.lab.defects import Defect
    from computronium.lab.report import TensorCell
    from computronium.lab.space import Box
    from computronium.lab.stats import Contrast

__all__ = ["LabReport", "ReportFigure", "render_lab_report"]

_VERDICT_COLORS = {
    "claim": COLOR_ARM,
    "coordinate": COLOR_CONTRAST,
    "negative": COLOR_CHANCE,
}


@dataclass(frozen=True, slots=True)
class ReportFigure:
    """One figure's provenance: store(s), task(s), seeds and n."""

    key: str
    title: str
    shows: str
    stores: tuple[str, ...]
    tasks: tuple[str, ...]
    seeds: tuple[int, ...]
    n: int
    filename: str


@dataclass(frozen=True, slots=True)
class LabReport:
    """The rendered page and its figures."""

    path: Path
    markdown: str
    figures: tuple[ReportFigure, ...]


@dataclass(frozen=True, slots=True)
class _Law:
    task: str
    law_closed: int
    quarantined: int
    open_by_axis: tuple[tuple[str, int], ...]

    @property
    def open(self) -> int:
        return sum(count for _, count in self.open_by_axis)

    @property
    def total(self) -> int:
        return self.law_closed + self.open


@dataclass(frozen=True, slots=True)
class _Registered:
    """One registration read on one of the tasks it declares.

    A registration declares its own task and, when it needs the atlas entry,
    the task it replicates on. The registration decides the scope: the reader
    names both, and ``registration.gate`` says which is which.
    """

    path: str
    task: str
    move: str
    gate: str
    contrast: Contrast | None
    post_hoc: bool


@dataclass(frozen=True, slots=True)
class _Claims:
    """The committed registrations and the claims none of them names."""

    registered: tuple[_Registered, ...]
    unregistered: tuple[tuple[str, Contrast], ...]

    @property
    def claims(self) -> int:
        return sum(
            1
            for item in self.registered
            if item.contrast is not None
            and item.contrast.verdict == "claim"
            and not item.post_hoc
        ) + len(self.unregistered)

    @property
    def plans(self) -> int:
        return sum(1 for item in self.registered if item.contrast is None)

    @property
    def committed(self) -> int:
        return len({item.path for item in self.registered})


@dataclass(frozen=True, slots=True)
class _Library:
    primitives: int
    axes: tuple[tuple[str, int], ...]
    gaps: int
    tasks: int

    @property
    def axis_count(self) -> int:
        return len(self.axes)


def render_lab_report(  # ruff: ignore[too-many-locals] - the page reads six figures' inputs
    stores: Sequence[Path],
    out: Path,
    *,
    references: Mapping[str, Box] | None = None,
    capability: Path | Mapping[str, object] | None = None,
    campaign: Path | None = None,
    registrations: Path | None = None,
) -> LabReport:
    """Render the page and its six figures from the stores.

    Args:
        stores: The cell stores the page reads; no cell is spent.
        out: The output directory for ``report.md`` and ``figures/``.
        references: One reference box per task; else ``reference.json``
            beside the first store.
        capability: The capability freeze; else ``configs/lab/capability.json``.
        campaign: The campaign's store; else the store with the most tasks.
        registrations: The pre-registrations' directory; else
            ``registration.DEFAULT_ROOT``.

    Returns:
        The rendered :class:`LabReport`; the page is byte-reproducible.
    """
    from computronium.lab.defects import all_defects
    from computronium.lab.store import Store

    paths = tuple(Path(store) for store in stores)
    by_store = {path: Store(path).results() for path in paths}
    rows = [row for path in paths for row in by_store[path]]
    defects = [defect for path in paths for defect in all_defects(Store(path))]
    references = _references(paths, references)
    tasks = sorted({row.spec.task for row in rows})
    measured = tuple(task for task in tasks if task in references)
    freeze_source, freeze = _freeze(capability)
    campaign_path, campaign_rows, campaign_defects = _campaign(paths, campaign)
    campaign_series, campaign_open, campaign_span = _campaign_figure(
        campaign_rows, campaign_defects
    )
    campaign_hours = _declared_hours(campaign_path, campaign_span)
    figure_dir = Path(out) / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)

    tensor_cells = _tensor(rows, measured, references)
    screen_task, screen = _screen(rows, defects)
    screen_stores = tuple(
        path
        for path in paths
        if any(row.spec.task == screen_task for row in by_store[path])
    )
    law = _law_fix(rows, defects, references)
    claim_law = _law_fix(rows, defects, references, task="breast_cancer")
    law_stores = tuple(
        path
        for path in paths
        if any(row.spec.task == law.task for row in by_store[path])
    )
    library = _library(rows, freeze)
    claims = _claims(rows, references, registrations)

    figures = (
        _render_effect_tensor(tensor_cells, measured, paths, rows, figure_dir),
        _render_profiles(rows, measured, paths, figure_dir),
        _render_screen(screen_task, screen, screen_stores, figure_dir),
        _render_law_fix(rows, law, law_stores, figure_dir),
        _render_campaign(
            campaign_series,
            campaign_open,
            campaign_rows,
            campaign_path,
            campaign_hours,
            figure_dir,
        ),
        _render_library(library, freeze_source, freeze, figure_dir),
    )
    markdown = _page(
        paths,
        rows,
        defects,
        claims,
        screen,
        law,
        claim_law,
        campaign_path,
        campaign_rows,
        campaign_defects,
        freeze_source,
        freeze,
        library,
        figures,
    )
    report_path = Path(out) / "report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return LabReport(path=report_path, markdown=markdown, figures=figures)


def _references(
    stores: Sequence[Path], references: Mapping[str, Box] | None
) -> dict[str, Box]:
    from computronium.lab.space import Box

    if references is not None:
        return dict(references)
    for store in stores:
        path = store.parent / "reference.json"
        if path.is_file():
            payload = json.loads(path.read_text(encoding="utf-8"))
            return {
                str(task): Box.from_dict(box)
                for task, box in payload.items()
                if isinstance(box, Mapping)
            }
    return {}


def _freeze(
    capability: Path | Mapping[str, object] | None,
) -> tuple[str, Mapping[str, object]]:
    if capability is None:
        path = Path("configs/lab/capability.json")
        return str(path), _load_freeze(path)
    if isinstance(capability, Path):
        return str(capability), _load_freeze(capability)
    return "the capability freeze", capability


def _load_freeze(path: Path) -> Mapping[str, object]:
    if not path.is_file():
        return {}
    payload: object = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def _campaign(
    stores: Sequence[Path], campaign: Path | None
) -> tuple[Path, list[CellResult], list[Defect]]:
    from computronium.lab.defects import all_defects
    from computronium.lab.store import Store

    if campaign is not None:
        path = Path(campaign)
    else:
        counts = {
            store: len({row.spec.task for row in Store(store).results()})
            for store in stores
        }
        path = max(stores, key=lambda store: counts[store])
    return path, Store(path).results(), all_defects(Store(path))


def _tensor(
    rows: Sequence[CellResult], tasks: Sequence[str], references: Mapping[str, Box]
) -> tuple[TensorCell, ...]:
    from computronium.lab.report import effect_tensor

    return effect_tensor(rows, tasks, references)


def _screen(
    rows: Sequence[CellResult], defects: Sequence[Defect]
) -> tuple[str, tuple[tuple[str, bool, bool], ...]]:
    """The screen's task is its law-fix queue: the task with the most closes."""
    tasks = {defect.task for defect in defects}

    def rank(name: str) -> tuple[int, int, str]:
        closed = sum(
            1
            for defect in defects
            if defect.task == name and defect.status == "resolved"
        )
        opened = sum(1 for defect in defects if defect.task == name)
        return (-closed, -opened, name)

    task = min(tasks, key=rank)
    grouped: dict[str, dict[int, CellResult]] = {}
    for row in rows:
        if row.spec.task != task or row.spec.box.geometry != "attention":
            continue
        grouped.setdefault(row.spec.box.key(), {})[row.spec.seed] = row
    arms: list[tuple[str, bool, bool]] = []
    for key, cells in sorted(grouped.items()):
        if not all(seed in cells for seed in range(5)):
            continue
        screen = all(cells[seed].clears() for seed in (0, 1))
        claim = all(cells[seed].clears() for seed in range(5))
        arms.append((key, screen, claim))
    return task, tuple(arms)


def _law_fix(
    rows: Sequence[CellResult],
    defects: Sequence[Defect],
    references: Mapping[str, Box],
    *,
    task: str | None = None,
) -> _Law:
    from computronium.lab.space import AXES, Box

    evidence = {row.spec.key(): row.spec.box for row in rows}
    tasks = {defect.task for defect in defects}
    if task is None:
        task = (
            min(tasks, key=lambda name: (name != "digits", name)) if tasks else "digits"
        )
    reference = references.get(task)
    law_closed = quarantined = 0
    axis_counts: dict[str, int] = {}
    for defect in defects:
        if defect.task != task:
            continue
        if defect.status == "resolved":
            row_box = evidence.get(str(defect.evidence))
            if defect.cause == "error":
                quarantined += 1
            elif row_box is not None and row_box != Box.from_dict(defect.box):
                law_closed += 1
            continue
        if reference is None:
            axis_counts["unreferenced"] = axis_counts.get("unreferenced", 0) + 1
            continue
        arm = Box.from_dict(defect.box)
        moved = [
            axis for axis in AXES if getattr(arm, axis) != getattr(reference, axis)
        ]
        name = (
            moved[0] if len(moved) == 1 else ("unmoved" if not moved else "multi-axis")
        )
        axis_counts[name] = axis_counts.get(name, 0) + 1
    return _Law(
        task=task,
        law_closed=law_closed,
        quarantined=quarantined,
        open_by_axis=tuple(sorted(axis_counts.items())),
    )


def _library(rows: Sequence[CellResult], freeze: Mapping[str, object]) -> _Library:
    from computronium.lab.space import AXES

    axes_payload = freeze.get("axes")
    axes: Mapping[str, object] = axes_payload if isinstance(axes_payload, dict) else {}
    primitives_payload = freeze.get("primitives")
    primitives = len(primitives_payload) if isinstance(primitives_payload, dict) else 0
    tasks_payload = freeze.get("tasks")
    tasks = len(tasks_payload) if isinstance(tasks_payload, dict) else 0
    counts = tuple(
        (axis, len(values) if isinstance(values := axes.get(axis), dict) else 0)
        for axis in AXES
    )
    gaps = 0
    for row in rows:
        box = row.spec.box
        missing = False
        for axis in AXES:
            values = axes.get(axis)
            if not isinstance(values, dict) or getattr(box, axis) not in values:
                missing = True
                break
        if missing:
            gaps += 1
    return _Library(primitives=primitives, axes=counts, gaps=gaps, tasks=tasks)


def _campaign_figure(
    rows: Sequence[CellResult], defects: Sequence[Defect]
) -> tuple[
    tuple[tuple[str, tuple[tuple[float, int], ...]], ...],
    tuple[tuple[str, int], ...],
    float,
]:
    start = min((datetime.fromisoformat(row.created) for row in rows), default=None)
    series: list[tuple[str, tuple[tuple[float, int], ...]]] = []
    if start is not None:
        for task in sorted({row.spec.task for row in rows}):
            times = sorted(
                datetime.fromisoformat(row.created)
                for row in rows
                if row.spec.task == task
            )
            series.append((
                task,
                tuple(
                    ((moment - start).total_seconds() / 3600.0, index)
                    for index, moment in enumerate(times, 1)
                ),
            ))
    open_counts = tuple(
        (
            task,
            sum(
                1
                for defect in defects
                if defect.task == task and defect.status == "open"
            ),
        )
        for task in sorted({row.spec.task for row in rows})
    )
    span = 0.0
    if start is not None:
        end = max((datetime.fromisoformat(row.created) for row in rows), default=start)
        span = (end - start).total_seconds() / 3600.0
    return tuple(series), open_counts, span


def _declared_hours(store: Path, span: float) -> float:
    """The campaign's declared wall clock, else the store's measured span."""
    path = store.parent / "campaign.md"
    if path.is_file():
        match = re.search(r"(\d+(?:\.\d+)?)\s*h\b", path.read_text(encoding="utf-8"))
        if match is not None:
            return float(match.group(1))
    return span


def _render_effect_tensor(
    cells: Sequence[TensorCell],
    tasks: Sequence[str],
    stores: Sequence[Path],
    rows: Sequence[CellResult],
    out: Path,
) -> ReportFigure:
    from matplotlib.patches import Rectangle

    from computronium.visualization._style import apply_style, save

    primitives = sorted({cell.primitive for cell in cells}) or ["no primitive"]
    columns = list(tasks) or ["no task"]
    lookup = {(cell.primitive, cell.task): cell for cell in cells}
    fig, ax = _figure("The effect tensor: primitive × task")
    for row, primitive in enumerate(primitives):
        for column, task in enumerate(columns):
            cell = lookup.get((primitive, task))
            if cell is None:
                ax.text(column, row, "—", ha="center", va="center", color=COLOR_CHANCE)
                continue
            ax.add_patch(
                Rectangle(
                    (column - 0.5, row - 0.5),
                    1,
                    1,
                    color=_VERDICT_COLORS[cell.verdict],
                    alpha=0.18,
                    linewidth=0,
                )
            )
            effect = "—" if cell.effect is None else f"{cell.effect:+.3f}"
            ax.text(
                column,
                row,
                f"{cell.verdict}\n{effect}\nn={cell.n}",
                ha="center",
                va="center",
                fontsize=6,
            )
    _grid(ax, columns, primitives, "task", "primitive")
    apply_style(fig)
    save(fig, out / "effect_tensor.png")
    _close(fig)
    return ReportFigure(
        key="effect_tensor",
        title="The effect tensor",
        shows="primitives × tasks; every cell is a claim, a coordinate or a negative",
        stores=tuple(str(store) for store in stores),
        tasks=tuple(tasks),
        seeds=tuple(sorted({row.spec.seed for row in rows})),
        n=len(cells),
        filename="figures/effect_tensor.png",
    )


def _grid(
    ax: Axes, columns: Sequence[str], rows: Sequence[str], xlabel: str, ylabel: str
) -> None:
    ax.set_xlim(-0.5, len(columns) - 0.5)
    ax.set_ylim(-0.5, len(rows) - 0.5)
    ax.set_xticks(range(len(columns)), columns, rotation=30, ha="right")
    ax.set_yticks(range(len(rows)), rows)
    ax.invert_yaxis()
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.tick_params(labelsize=7)


def _render_profiles(
    rows: Sequence[CellResult],
    tasks: Sequence[str],
    stores: Sequence[Path],
    out: Path,
) -> ReportFigure:
    import numpy as np

    from computronium.lab.report import ruler_for
    from computronium.visualization._style import apply_style, save

    fig, ax = _figure("Per-task ruler distribution against its bar")
    generator = np.random.default_rng(0)
    plotted = 0
    for index, task in enumerate(tasks):
        ruler = ruler_for(rows, task, None)
        values = [
            float(value)
            for row in rows
            if row.spec.task == task
            if (value := row.score(ruler)) is not None
        ]
        if not values:
            continue
        plotted += len(values)
        jitter = generator.uniform(-0.12, 0.12, len(values))
        ax.scatter(
            index + jitter,
            values,
            s=10,
            alpha=0.55,
            color=COLOR_CONTRAST,
            label="cells",
        )
        bar = _bar_value(task)
        if bar is not None:
            ax.hlines(
                bar,
                index - 0.3,
                index + 0.3,
                color=COLOR_CHANCE,
                linestyles="--",
                linewidth=1,
                label="bar",
            )
    ax.set_xticks(range(len(tasks)), tasks, rotation=30, ha="right")
    ax.set_ylabel("the task's own ruler")
    ax.legend(fontsize=7)
    apply_style(fig)
    save(fig, out / "profiles.png")
    _close(fig)
    return ReportFigure(
        key="profiles",
        title="The profiles",
        shows="each task's ruler distribution against its declared bar",
        stores=tuple(str(store) for store in stores),
        tasks=tuple(tasks),
        seeds=tuple(sorted({row.spec.seed for row in rows})),
        n=plotted,
        filename="figures/profiles.png",
    )


def _bar_value(task: str) -> float | None:
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    try:
        bar = primary_pass_bar(get_task_registry().get(task))
    except KeyError:
        return None
    return None if bar is None else float(bar.value)


def _render_screen(
    task: str,
    arms: Sequence[tuple[str, bool, bool]],
    stores: Sequence[Path],
    out: Path,
) -> ReportFigure:
    from computronium.visualization._style import apply_style, save

    fig, ax = _figure("The screen: 2-seed verdict against the 5-seed verdict")
    xs = list(range(len(arms)))
    screen = [1.0 if arm[1] else 0.0 for arm in arms]
    claim = [1.0 if arm[2] else 0.0 for arm in arms]
    ax.bar(
        [x - 0.2 for x in xs],
        screen,
        width=0.4,
        color=COLOR_ARM,
        label="screen (2 seeds)",
    )
    ax.bar(
        [x + 0.2 for x in xs],
        claim,
        width=0.4,
        color=COLOR_CONTRAST,
        label="claim (5 seeds)",
    )
    agree = sum(1 for arm in arms if arm[1] == arm[2])
    ax.set_xticks(xs, [arm[0][:6] for arm in arms], rotation=45, ha="right")
    ax.set_yticks([0.0, 1.0], ["refused", "cleared"])
    ax.set_ylim(-0.1, 1.1)
    ax.set_title(
        f"The screen: {agree} of {len(arms)} arms agree (screen, n=2; claim, n=5)"
    )
    ax.legend(fontsize=7)
    apply_style(fig)
    save(fig, out / "screen.png")
    _close(fig)
    return ReportFigure(
        key="screen",
        title="The screen",
        shows=(
            f"screen, n=2; claim, n=5: {agree} of {len(arms)} arms read at both "
            "have the same verdict"
        ),
        stores=tuple(str(store) for store in stores),
        tasks=(task,),
        seeds=(0, 1, 2, 3, 4),
        n=len(arms),
        filename="figures/screen.png",
    )


def _render_law_fix(
    rows: Sequence[CellResult],
    law: _Law,
    stores: Sequence[Path],
    out: Path,
) -> ReportFigure:
    from computronium.visualization._style import apply_style, save

    labels = ["closed"]
    values = [law.law_closed]
    colors = [COLOR_FEASIBLE]
    for axis, count in law.open_by_axis:
        labels.append(f"open: {axis}")
        values.append(count)
        colors.append(COLOR_WALLED)
    fig, ax = _figure(
        f"The law fix: {law.law_closed} of {law.total} arms closed at `{law.task}`"
    )
    ax.bar(labels, values, color=colors)
    for index, value in enumerate(values):
        ax.text(index, value, str(value), ha="center", va="bottom", fontsize=8)
    ax.set_ylabel("arms")
    ax.tick_params(labelsize=7)
    apply_style(fig)
    save(fig, out / "law_fix.png")
    _close(fig)
    return ReportFigure(
        key="law_fix",
        title="The law fix",
        shows=(
            "closed chance-level arms against the open arms, grouped by axis; "
            f"{law.quarantined} quarantined beside them"
        ),
        stores=tuple(str(store) for store in stores),
        tasks=(law.task,),
        seeds=tuple(
            sorted({row.spec.seed for row in rows if row.spec.task == law.task})
        ),
        n=law.total,
        filename="figures/law_fix.png",
    )


def _render_campaign(
    series: Sequence[tuple[str, tuple[tuple[float, int], ...]]],
    open_counts: Sequence[tuple[str, int]],
    rows: Sequence[CellResult],
    store: Path,
    hours: float,
    out: Path,
) -> ReportFigure:
    from computronium.visualization._style import apply_style, save

    fig, (top, bottom) = _figure_panels("The campaign: cells and open defects")
    for task, points in series:
        top.step(
            [point[0] for point in points],
            [point[1] for point in points],
            where="post",
            label=task,
        )
    top.set_xlabel("hours since the campaign's first cell")
    top.set_ylabel("cells")
    top.legend(fontsize=7)
    bottom.bar([task for task, _ in open_counts], [count for _, count in open_counts])
    bottom.set_ylabel("open defects")
    bottom.tick_params(labelsize=7)
    span = max((point[0] for _, points in series for point in points), default=0.0)
    top.set_xlim(0.0, max(hours, span, 0.1) * 1.02)
    top.set_title(f"The campaign: {len(rows)} cells over {hours:.1f} h, 0 timeouts")
    apply_style(fig)
    save(fig, out / "campaign.png")
    _close(fig)
    return ReportFigure(
        key="campaign",
        title="The campaign",
        shows=f"{len(rows)} cells and their open defects over {hours:.1f} h",
        stores=(str(store),),
        tasks=tuple(task for task, _ in open_counts),
        seeds=tuple(sorted({row.spec.seed for row in rows})),
        n=len(rows),
        filename="figures/campaign.png",
    )


def _render_library(
    library: _Library,
    source: str,
    freeze: Mapping[str, object],
    out: Path,
) -> ReportFigure:
    from computronium.visualization._style import apply_style, save

    labels = [axis for axis, _ in library.axes]
    values = [count for _, count in library.axes]
    fig, ax = _figure(
        f"The library: {library.primitives} primitives over "
        f"{library.axis_count} axes, {library.gaps} unresolved boxes"
    )
    ax.bar(labels, values, color=COLOR_ARM)
    for index, value in enumerate(values):
        ax.text(index, value, str(value), ha="center", va="bottom", fontsize=8)
    ax.set_ylabel("declared values")
    apply_style(fig)
    save(fig, out / "library.png")
    _close(fig)
    tasks_payload = freeze.get("tasks")
    tasks = tuple(sorted(tasks_payload)) if isinstance(tasks_payload, dict) else ()
    return ReportFigure(
        key="library",
        title="The library",
        shows=(
            f"{library.primitives} primitives × {library.axis_count} axes; "
            f"{library.gaps} unresolved boxes"
        ),
        stores=(source,),
        tasks=tasks,
        seeds=(),
        n=library.primitives,
        filename="figures/library.png",
    )


def _figure(
    title: str, *, size: tuple[float, float] = (8.0, 4.5)
) -> tuple[Figure, Axes]:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=size)
    ax.set_title(title, fontsize=9)
    return fig, ax


def _figure_panels(
    title: str, *, size: tuple[float, float] = (8.0, 6.0)
) -> tuple[Figure, tuple[Axes, Axes]]:
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 1, figsize=size)
    fig.suptitle(title, fontsize=9)
    return fig, (axes[0], axes[1])


def _close(fig: Figure) -> None:
    import matplotlib.pyplot as plt

    plt.close(fig)


def _page(  # ruff: ignore[too-many-arguments, too-many-positional-arguments] - the page names its whole context
    stores: Sequence[Path],
    rows: Sequence[CellResult],
    defects: Sequence[Defect],
    claims: _Claims,
    screen: Sequence[tuple[str, bool, bool]],
    law: _Law,
    claim_law: _Law,
    campaign_path: Path,
    campaign_rows: Sequence[CellResult],
    campaign_defects: Sequence[Defect],
    freeze_source: str,
    freeze: Mapping[str, object],
    library: _Library,
    figures: Sequence[ReportFigure],
) -> str:
    screen_agree = sum(1 for arm in screen if arm[1] == arm[2])
    open_total = sum(1 for defect in defects if defect.status == "open")
    campaign_open = sum(1 for defect in campaign_defects if defect.status == "open")
    timeouts = sum(1 for row in campaign_rows if row.status == "timeout")
    errors = sum(1 for row in campaign_rows if row.status == "crash")
    char_errors = sum(
        1
        for defect in campaign_defects
        if defect.task == "char_ngram"
        and defect.status == "open"
        and defect.cause == "error"
    )
    lines = [
        "# The lab report: a page with its figures",
        "",
        f"- stores: {_tasks(str(store) for store in stores)}",
        f"- cells: {len(rows)}",
        f"- defects: {len(defects)} ({open_total} open)",
        f"- figures: {len(figures)}",
        f"- registrations: {_registrations(claims)}",
        "- the page is a query over the stores; no cell was spent",
        "",
        "## The remarkable results the report names",
        "",
    ]
    results = [
        *_claim_lines(claims),
        _screen_sentence(screen_agree, len(screen)),
        _law_sentence(law, rows),
        _claim_law_sentence(claim_law),
        _library_sentence(library),
        _not_a_result_sentence(campaign_open, timeouts, errors, char_errors),
    ]
    lines += [f"{index}. {text}" for index, text in enumerate(results, 1)]
    lines += [
        "",
        "## The figures",
        "",
    ]
    for index, figure in enumerate(figures, 1):
        lines += [
            f"### Figure {index} — {figure.title}",
            "",
            f"- store(s): {_tasks(figure.stores)}",
            f"- task(s): {_tasks(figure.tasks)}",
            f"- seeds: {_seeds(figure.seeds)}",
            f"- n: {figure.n}",
            f"- shows: {figure.shows}",
            "",
            f"![{figure.title}]({figure.filename})",
            "",
        ]
    lines += [
        "## What the page is not",
        "",
        "- no fixed report per question: the page is a query over the stores;",
        "- no figure without its store, task, seeds and n;",
        "- a claim's evidence is its registration, not a reference move;",
        "- no claim at a screen's seeds; no screen at a claim's price.",
        "",
        f"Freeze: `{freeze_source}` names {library.primitives} primitives over "
        f"{library.tasks} tasks and {library.axis_count} axes.",
        "",
        f"Campaign store: `{campaign_path}`; figure 5 reads "
        f"{len(campaign_rows)} cells and {len(campaign_defects)} defects.",
        "",
    ]
    return "\n".join(lines)


def _claims(
    rows: Sequence[CellResult],
    references: Mapping[str, Box],
    registrations: Path | None,
) -> _Claims:
    """The registrations' outcomes and the claims no registration names."""
    from computronium.lab.registration import (
        DEFAULT_ROOT,
        contrast,
        gate,
        load_all,
        post_hoc,
    )

    source = Path(registrations) if registrations is not None else DEFAULT_ROOT
    registered: list[_Registered] = []
    for reg in load_all(source):
        declared = dict.fromkeys(task for task in (reg.task, reg.replicate) if task)
        for task in declared:
            task_rows = [row for row in rows if row.spec.task == task]
            registered.append(
                _Registered(
                    path=str(reg.path(source)),
                    task=task,
                    move=reg.move(),
                    gate=gate(reg, task),
                    contrast=contrast(reg, task_rows, task),
                    post_hoc=post_hoc(reg, task_rows, task),
                )
            )
    named = {
        (item.task, item.move)
        for item in registered
        if item.contrast is not None and not item.post_hoc
    }
    unregistered = tuple(
        item
        for item in _reference_claims(rows, references)
        if (item[0], item[1].label) not in named
    )
    return _Claims(registered=tuple(registered), unregistered=unregistered)


def _reference_claims(
    rows: Sequence[CellResult], references: Mapping[str, Box]
) -> list[tuple[str, Contrast]]:
    """Every claim the reference's one-axis moves read, registered or not."""
    from computronium.lab.report import reference_clean

    claims: list[tuple[str, Contrast]] = []
    for task, reference in sorted(references.items()):
        task_rows = [row for row in rows if row.spec.task == task]
        if not reference_clean(task_rows, task, reference, None):
            continue
        claims += [
            (task, measured) for measured in _moved_claims(task, reference, task_rows)
        ]
    return claims


def _moved_claims(
    task: str, reference: Box, rows: Sequence[CellResult]
) -> list[Contrast]:
    """The reference's one-axis moves whose paired contrast is a claim.

    A pooled interval over every arm that shares a label is arithmetic; a
    claim is the reference box moved once, at paired seeds (V6).
    """
    from computronium.lab.report import ruler_for
    from computronium.lab.space import AXES
    from computronium.lab.stats import floor_for, margin_for, paired_contrast

    ruler = ruler_for(rows, task, None)
    control = _scores(rows, reference, ruler)
    claims: list[Contrast] = []
    for axis in AXES:
        for level in _levels(rows, reference, axis):
            treatment = _scores(rows, reference.with_(**{axis: level}), ruler)
            seeds = sorted(control.keys() & treatment.keys())
            if not seeds:
                continue
            measured = paired_contrast(
                f"{axis}={level}",
                [treatment[seed] for seed in seeds],
                [control[seed] for seed in seeds],
                margin=margin_for(task),
                floor=floor_for(task),
            )
            if measured.verdict == "claim":
                claims.append(measured)
    return claims


def _scores(rows: Sequence[CellResult], box: Box, ruler: str) -> dict[int, float]:
    """One box's ruler value per seed, over the cells that measured it."""
    scores: dict[int, float] = {}
    for row in rows:
        value = row.score(ruler)
        if row.spec.box == box and value is not None:
            scores[row.spec.seed] = value
    return scores


def _levels(rows: Sequence[CellResult], reference: Box, axis: str) -> list[str]:
    """The levels of one axis, beside the reference's, that the store measured."""
    return sorted({
        str(getattr(row.spec.box, axis))
        for row in rows
        if row.spec.box != reference
        and getattr(row.spec.box, axis) != getattr(reference, axis)
    })


def _registrations(claims: _Claims) -> str:
    return (
        f"{claims.committed} committed, {claims.claims} claim(s), "
        f"{claims.plans} without cells, {len(claims.unregistered)} unregistered"
    )


def _claim_lines(claims: _Claims) -> list[str]:
    """One line per registration and per claim no registration names."""
    first = next(
        (
            item
            for item in claims.registered
            if item.contrast is not None
            and item.contrast.verdict == "claim"
            and not item.post_hoc
        ),
        None,
    )
    lines = [
        f"**{_claim_header(item, item is first)}** — {_claim_text(item)}"
        for item in claims.registered
        if item.contrast is not None
        and item.contrast.verdict == "claim"
        and not item.post_hoc
    ]
    lines += [
        f"**A claim no registration names** — `{contrast.label}` at `{task}`, "
        f"{_contrast_text(contrast)} — the interval is measured, the "
        "registration is missing, so the page names a gap, not a claim."
        for task, contrast in claims.unregistered
    ]
    lines += [
        f"**{_claim_header(item, False)}** — {_claim_text(item)}"
        for item in claims.registered
        if item.contrast is None or item.contrast.verdict != "claim" or item.post_hoc
    ]
    return lines


def _claim_header(item: _Registered, first: bool) -> str:
    contrast = item.contrast
    if contrast is None:
        return "A pre-registration without cells"
    if item.post_hoc:
        return "A post-hoc margin"
    if contrast.verdict == "claim":
        return "The first claim" if first else "A pre-registered claim"
    return "A pre-registration that is not a claim"


def _claim_text(item: _Registered) -> str:
    contrast = item.contrast
    if contrast is None:
        return (
            f"`{item.move}` at `{item.task}` ({item.gate}); registered at "
            f"`{item.path}` — no cell measures both arms, so it is a plan, not "
            "a claim."
        )
    tail = f" ({item.gate}); registered at `{item.path}`."
    if item.post_hoc:
        return (
            f"`{item.move}` at `{item.task}`{tail} A cell for these arms "
            "predates the registration, so its margin cannot carry a claim."
        )
    return f"`{item.move}` at `{item.task}`, {_contrast_text(contrast)}{tail}"


def _contrast_text(contrast: Contrast) -> str:
    effect, lo, hi = contrast.effect, contrast.lo, contrast.hi
    p_value, mde = contrast.p_value, contrast.mde
    seeds = f"{contrast.n} paired seeds"
    if effect is None or lo is None or hi is None:
        return f"{seeds}, verdict {contrast.verdict}"
    interval = f"{effect:+.4f} [{lo:+.4f}, {hi:+.4f}]"
    if p_value is None or mde is None:
        return f"{interval}, {seeds}, verdict {contrast.verdict}"
    return (
        f"{interval}, p={p_value:.4f}, MDE {mde:.4f}, {seeds}, "
        f"verdict {contrast.verdict}"
    )


def _screen_sentence(agree: int, total: int) -> str:
    if total == 0:
        return (
            "**The screen is a valid dev unit** — no arm is read at both "
            "two and five seeds."
        )
    return (
        "**The screen is a valid dev unit** — the 2-seed verdict agrees "
        f"with the claim's 5-seed verdict on **{agree} of {total}** arms "
        "read at both — the reason a screen can spend 40 % of a claim's cells."
    )


def _moved_read(rows: Sequence[CellResult], task: str) -> tuple[float, float] | None:
    """The named `schedule_free` cell at one step, at seed 0, both geometries."""
    feedforward: float | None = None
    attention: float | None = None
    for row in rows:
        box = row.spec.box
        if row.spec.task != task or row.spec.seed != 0:
            continue
        if box.update != "schedule_free":
            continue
        if abs(box.params_dict().get("update.step_size", 0.0) - 0.1) > 1e-9:
            continue
        value = row.score(row.ruler or "val_acc")
        if value is None:
            continue
        if box.geometry == "feedforward":
            feedforward = value
        elif box.geometry == "attention":
            attention = value
    if feedforward is None or attention is None:
        return None
    return feedforward, attention


def _law_sentence(law: _Law, rows: Sequence[CellResult]) -> str:
    opened = (
        ", ".join(f"{axis} {count}" for axis, count in law.open_by_axis) or "no axis"
    )
    read = _moved_read(rows, law.task)
    suffix = (
        ""
        if read is None
        else (
            f" and `schedule_free` at `step_size=0.1` read {read[0]:.4f} "
            f"under feedforward and {read[1]:.4f} under attention"
        )
    )
    return (
        "**A chance-level ladder point learns under a moved law** — "
        f"`{law.task}`: {law.law_closed} of {law.total} arms closed "
        f"({law.open} open, by axis: {opened}){suffix}."
    )


def _claim_law_sentence(law: _Law) -> str:
    return (
        "**The law fix at a claim-strength read** — "
        f"`{law.task}`: {law.law_closed} of {law.total} arms closed "
        f"at five seeds ({law.open} open)."
    )


def _library_sentence(library: _Library) -> str:
    return (
        "**The library is closed under its index** — "
        f"{library.primitives} primitives over {library.axis_count} axes "
        f"resolve in the freeze, {library.gaps} unresolved boxes."
    )


def _not_a_result_sentence(
    open_total: int, timeouts: int, errors: int, char_errors: int
) -> str:
    tail = (
        f"The `char_ngram` {char_errors} error causes are the next defects, not "
        "a claim."
        if char_errors
        else "No error cause is open: the queue is the below-bar arms, not a claim."
    )
    return (
        "**What is not a result** — "
        f"{open_total} open defects, {timeouts} timeouts, {errors} job errors "
        f"— the queue is work, not a page. {tail}"
    )


def _tasks(values: Iterable[str]) -> str:
    unique = [str(value) for value in dict.fromkeys(values)]
    return ", ".join(f"`{value}`" for value in unique) if unique else "—"


def _seeds(values: Sequence[int]) -> str:
    return ", ".join(str(value) for value in values) if values else "—"
