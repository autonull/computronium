"""The round: one batch declared before it spends, closed with one page.

A round is the lab's unit of work, planned before it spends and closed with
one page: the cells it measured, the verdicts that moved, the defects it
closed, the row each number cites, and exactly one next batch. A plan is a
declaration written to ``round.md`` before the first cell, so a stopped
round still names what it intended; the store's keys make a run resumable,
so a re-read measures only the missing cells.

A plan refuses without a baseline (a floor older than the batch it
verifies), without a priced pilot for every box in the batch (a price
belongs to the box that paid it), and without a job whose done-when it can
name. A budget stops the lane between jobs, never the round: the close
names the rest as the next batch.
"""

from __future__ import annotations

import json
import subprocess  # ruff: ignore[suspicious-subprocess-import] - the fix lane runs its declared lock
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from computronium.lab.defects import Defect
    from computronium.lab.health import Health
    from computronium.lab.pilot import Price
    from computronium.lab.queue import Work
    from computronium.lab.space import Box
    from computronium.lab.store import Store

__all__ = [
    "FIX_CLASSES",
    "Job",
    "RoundPlan",
    "RoundRefusalError",
    "RunOutcome",
    "close_page",
    "declare",
    "describe",
    "ledger_work",
    "measure_boxes",
    "next_batch",
    "plan",
    "read_outcome",
    "read_plan",
    "render_closed",
    "render_plan",
    "run",
    "write_outcome",
]

#: The defect classes a fix batch may name: one class per batch, in the
#: priority order the plan declares (I changes a number or kills a worker,
#: II cannot be audited, III/IV/V are the instrument queue's own rows).
FIX_CLASSES = ("I", "II", "III", "IV", "V")

#: The most fix jobs one batch closes: a bigger batch is two rounds.
MAX_FIX_JOBS = 3


class RoundRefusalError(ValueError):
    """A round refused before it spends: no declaration is written."""


@dataclass(frozen=True, slots=True)
class Job:
    """One unit of a batch: a task walked, or one primitive's lock."""

    kind: str
    task: str = ""
    axis: str = ""
    primitive: str = ""
    cells: int = 0
    minutes: float = 0.0
    box_keys: tuple[str, ...] = ()
    probe: str = ""
    test: str = ""
    done_when: str = ""
    fix_class: str | None = None

    @property
    def label(self) -> str:
        """The name the page and the outcome carry for this job."""
        return self.primitive or self.task

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "task": self.task,
            "axis": self.axis,
            "primitive": self.primitive,
            "cells": self.cells,
            "minutes": self.minutes,
            "box_keys": list(self.box_keys),
            "probe": self.probe,
            "test": self.test,
            "done_when": self.done_when,
            "fix_class": self.fix_class,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> Job:
        return cls(
            kind=str(data["kind"]),
            task=str(data.get("task", "")),
            axis=str(data.get("axis", "")),
            primitive=str(data.get("primitive", "")),
            cells=int(data.get("cells", 0)),  # type: ignore[arg-type]
            minutes=float(data.get("minutes", 0.0)),  # type: ignore[arg-type]
            box_keys=tuple(str(key) for key in data.get("box_keys", ())),  # type: ignore[union-attr]
            probe=str(data.get("probe", "")),
            test=str(data.get("test", "")),
            done_when=str(data.get("done_when", "")),
            fix_class=None if data.get("fix_class") is None else str(data["fix_class"]),
        )


def _str_map(value: object) -> dict[str, str]:
    """A stored mapping read strictly: anything else is no snapshot."""
    if not isinstance(value, Mapping):
        return {}
    return {str(key): str(item) for key, item in value.items()}


@dataclass(frozen=True, slots=True)
class RoundPlan:
    """The declared batch: jobs, budgets, and the state it was planned from."""

    lane: str
    tasks: tuple[str, ...]
    axes: tuple[str, ...]
    seeds: tuple[int, ...]
    jobs: tuple[Job, ...]
    store: str
    budget_minutes: float | None = None
    budget_cells: int | None = None
    fix_class: str | None = None
    snapshot: dict[str, str] = field(default_factory=dict)
    open_defects: tuple[str, ...] = ()
    created: str = ""

    @property
    def cells(self) -> int:
        """The declared cells: the batch's price in measurements."""
        return sum(job.cells for job in self.jobs)

    @property
    def minutes(self) -> float:
        """The declared estimate, in elapsed minutes at the plan's workers."""
        return sum(job.minutes for job in self.jobs)

    def to_dict(self) -> dict[str, object]:
        return {
            "lane": self.lane,
            "tasks": list(self.tasks),
            "axes": list(self.axes),
            "seeds": list(self.seeds),
            "jobs": [job.to_dict() for job in self.jobs],
            "store": self.store,
            "budget_minutes": self.budget_minutes,
            "budget_cells": self.budget_cells,
            "fix_class": self.fix_class,
            "snapshot": dict(self.snapshot),
            "open_defects": list(self.open_defects),
            "created": self.created,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> RoundPlan:
        return cls(
            lane=str(data["lane"]),
            tasks=tuple(str(task) for task in data.get("tasks", ())),  # type: ignore[union-attr]
            axes=tuple(str(axis) for axis in data.get("axes", ())),  # type: ignore[union-attr]
            seeds=tuple(int(seed) for seed in data.get("seeds", ())),  # type: ignore[union-attr]
            jobs=tuple(Job.from_dict(job) for job in data.get("jobs", ())),  # type: ignore[union-attr]
            store=str(data["store"]),
            budget_minutes=(
                None
                if data.get("budget_minutes") is None
                else float(data["budget_minutes"])  # type: ignore[arg-type]
            ),
            budget_cells=(
                None if data.get("budget_cells") is None else int(data["budget_cells"])  # type: ignore[arg-type]
            ),
            fix_class=None if data.get("fix_class") is None else str(data["fix_class"]),
            snapshot=_str_map(data.get("snapshot", {})),
            open_defects=tuple(str(key) for key in data.get("open_defects", ())),  # type: ignore[union-attr]
            created=str(data.get("created", "")),
        )


@dataclass(frozen=True, slots=True)
class RunOutcome:
    """What a run measured: new keys, jobs done and left, fix verdicts."""

    measured_keys: tuple[str, ...] = ()
    jobs_done: tuple[str, ...] = ()
    jobs_remaining: tuple[str, ...] = ()
    fix_results: tuple[tuple[str, bool, str], ...] = ()
    elapsed_s: float = 0.0
    stopped_reason: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "measured_keys": list(self.measured_keys),
            "jobs_done": list(self.jobs_done),
            "jobs_remaining": list(self.jobs_remaining),
            "fix_results": [list(row) for row in self.fix_results],
            "elapsed_s": self.elapsed_s,
            "stopped_reason": self.stopped_reason,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> RunOutcome:
        return cls(
            measured_keys=tuple(str(k) for k in data.get("measured_keys", ())),  # type: ignore[union-attr]
            jobs_done=tuple(str(k) for k in data.get("jobs_done", ())),  # type: ignore[union-attr]
            jobs_remaining=tuple(str(k) for k in data.get("jobs_remaining", ())),  # type: ignore[union-attr]
            fix_results=tuple(
                (str(row[0]), bool(row[1]), str(row[2]))
                for row in data.get("fix_results", ())  # type: ignore[union-attr]
            ),
            elapsed_s=float(data.get("elapsed_s", 0.0)),  # type: ignore[arg-type]
            stopped_reason=(
                None
                if data.get("stopped_reason") is None
                else str(data["stopped_reason"])
            ),
        )


def measure_boxes(
    reference: Box, levels: Mapping[str, Sequence[str]], axes: Sequence[str]
) -> tuple[Box, ...]:
    """The boxes a measure job declares: the reference and one move per axis."""
    from computronium.lab.space import star

    sliced = {axis: levels[axis] for axis in axes if axis in levels}
    return tuple(star(reference, sliced))


def _measure_job(
    task: str,
    boxes: Sequence[Box],
    seeds: Sequence[int],
    *,
    epochs: int,
    fidelity: str,
    prices: Mapping[tuple[str, str, int, str], Price],
    illegal: frozenset[tuple[str, str]],
    workers: int,
) -> Job:
    # An illegal box needs no price: its cell is refused at compose in
    # milliseconds, and a pilot for it can never complete (a failed pilot
    # is not a price). Every legal box in the batch must be priced.
    unpriced = [
        box.key()
        for box in boxes
        if (task, fidelity, epochs, box.key()) not in prices
        and (task, box.key()) not in illegal
    ]
    if unpriced:
        msg = (
            f"no priced pilot for {task} at {epochs} epochs: boxes "
            f"{unpriced}; price the batch first (`comp star --task {task} "
            "--limit 1 --seeds 1` pilots the boxes it walks, and any row a "
            "box already paid prices it too)"
        )
        raise RoundRefusalError(msg)
    cells = len(boxes) * len(seeds)
    solo_s = sum(
        prices[task, fidelity, epochs, box.key()].walltime_for(epochs)
        for box in boxes
        if (task, fidelity, epochs, box.key()) in prices
    ) * len(seeds)
    return Job(
        kind="measure",
        task=task,
        cells=cells,
        minutes=solo_s / max(1, workers) / 60.0,
        box_keys=tuple(box.key() for box in boxes),
        done_when=(
            f"all {cells} declared cells for {task} present in the store "
            "(the sweep resumes from the store, so a re-run measures only "
            "the missing)"
            if cells
            else ""
        ),
    )


def _fix_jobs(
    work: Sequence[Work], primitives: Sequence[str], top: int
) -> tuple[Job, ...]:
    chosen = (
        [item for item in work if item.primitive in primitives]
        if primitives
        else list(work[:top])
    )
    if len(chosen) > MAX_FIX_JOBS:
        msg = (
            f"{len(chosen)} fix jobs; one class per batch and at most "
            f"{MAX_FIX_JOBS} defects a round — name primitives with "
            "--primitive or shrink --top"
        )
        raise RoundRefusalError(msg)
    return tuple(
        Job(
            kind="fix",
            task=item.tasks[0] if item.tasks else "",
            axis=item.axis,
            primitive=item.primitive,
            probe=item.probe,
            test=item.test,
            done_when=f"lock passes: {item.test}" if item.test else "",
            box_keys=(item.defect,) if item.defect else (),
        )
        for item in chosen
    )


def ledger_work(defects: Sequence[Defect]) -> list[Work]:
    """The ledger's open defects as the fix lane's first jobs.

    A named defect outranks a health row: it already carries its mechanism,
    its probe and its lock, and its key is the retest's own handle. The
    ledger is the judge's, so the plan is the query the plan promised. An
    illegal box's lock is the rule's, not the row's: a row recorded before
    the composer named its rule carries a generated path no test answers,
    so the plan reads the registry's rule and its one lock (V11).
    """
    from computronium.lab.queue import Work
    from computronium.lab.triage import QUARANTINE_LOCK, rule_for_box

    return [
        Work(
            axis=str(defect.box.get("axis", "")),
            primitive=defect.mechanism,
            tasks=(defect.task,),
            kinds=("defect",),
            leverage=0,
            mechanism=defect.mechanism,
            probe=defect.probe,
            test=(
                QUARANTINE_LOCK
                if rule_for_box(defect.box, defect.task)
                else defect.test
            ),
            defect=defect.key,
        )
        for defect in defects
    ]


def plan(  # ruff: ignore[too-many-arguments] - one declaration per fact the batch spends on
    *,
    lane: str,
    tasks: Sequence[str],
    axes: Sequence[str],
    seeds: Sequence[int],
    budget_minutes: float | None,
    budget_cells: int | None,
    fix_class: str | None,
    store: Path,
    boxes_by_task: Mapping[str, Sequence[Box]],
    epochs_by_task: Mapping[str, int],
    fidelity: str,
    prices: Mapping[tuple[str, str, int, str], Price],
    workers: int,
    baseline_rows: Sequence[Health],
    illegal: frozenset[tuple[str, str]] = frozenset(),
    baseline_path: Path,
    snapshot: Mapping[str, str],
    already_open: Sequence[str],
    work: Sequence[Work] = (),
    primitives: Sequence[str] = (),
    top: int = MAX_FIX_JOBS,
    created: str | None = None,
) -> RoundPlan:
    """Declare a batch, or refuse before it spends a cell.

    A box the ontology refuses at compose (named in ``illegal``) needs no
    pilot price: its cell is a refusal row, and a pilot for it can never
    complete. Every legal box in the batch must be priced.

    Raises:
        RoundRefusalError: No baseline floor, no priced pilot for a legal
            declared box, a fix batch with no class or too many defects, or
            a job whose done-when cannot be named.
    """
    if not baseline_rows:
        msg = (
            f"no baseline at {baseline_path}: a batch measured against no "
            "floor cannot name a regression; write one alone with "
            "`comp health --write-baseline` and commit it by itself"
        )
        raise RoundRefusalError(msg)
    if lane not in {"measure", "fix"}:
        msg = f"unknown lane {lane!r}; a round is a measure or a fix lane"
        raise RoundRefusalError(msg)
    if lane == "fix" and fix_class not in FIX_CLASSES:
        msg = (
            f"a fix batch names its one class (one of {FIX_CLASSES}), got {fix_class!r}"
        )
        raise RoundRefusalError(msg)
    if lane == "measure":
        jobs = tuple(
            _measure_job(
                task,
                boxes_by_task.get(task, ()),
                seeds,
                epochs=epochs_by_task.get(task, 1),
                fidelity=fidelity,
                prices=prices,
                illegal=illegal,
                workers=workers,
            )
            for task in tasks
        )
    else:
        jobs = _fix_jobs(work, primitives, top)
    unnamed = [job.label for job in jobs if not job.done_when]
    if unnamed:
        msg = f"no done-when can be named for job(s) {unnamed}; a round that cannot name its page is not a round"
        raise RoundRefusalError(msg)
    if not jobs:
        msg = "the batch has no job whose done-when it can name: nothing declared, nothing spent"
        raise RoundRefusalError(msg)
    return RoundPlan(
        lane=lane,
        tasks=tuple(tasks),
        axes=tuple(axes),
        seeds=tuple(seeds),
        jobs=jobs,
        store=str(store),
        budget_minutes=budget_minutes,
        budget_cells=budget_cells,
        fix_class=fix_class if lane == "fix" else None,
        snapshot=dict(snapshot),
        open_defects=tuple(already_open),
        created=created or datetime.now(UTC).isoformat(),
    )


def describe(plan: RoundPlan) -> str:
    """The declaration as a human reads it: jobs, cells, prices, budgets."""
    lane = (
        plan.lane if plan.fix_class is None else f"{plan.lane} (class {plan.fix_class})"
    )
    lines = [
        f"# Round — declared {plan.created}",
        "",
        f"- lane: {lane}",
        f"- tasks: {', '.join(plan.tasks) or '—'}",
        f"- axes: {', '.join(plan.axes) or '—'}",
        f"- seeds: {len(plan.seeds)} ({', '.join(str(s) for s in plan.seeds)})",
        f"- declared: {plan.cells} cells, ~{plan.minutes:.1f} minutes at the plan's "
        "workers (the ladder's own cells are priced by the run)",
        f"- budget: {plan.budget_minutes if plan.budget_minutes is not None else 'unbounded'} minutes / "
        f"{plan.budget_cells if plan.budget_cells is not None else 'unbounded'} cells "
        "(stops the lane between jobs, never the round)",
        f"- store: `{plan.store}`",
        "",
        "| job | cells | est. min | done when |",
        "|---|---|---:|---|",
    ]
    for job in plan.jobs:
        subject = (
            job.task
            if job.kind == "measure"
            else f"{job.axis}={job.primitive}"
            if job.axis
            else job.primitive
        )
        lines.append(
            f"| {job.kind} {subject} | {job.cells} | {job.minutes:.1f} | {job.done_when} |"
        )
    return "\n".join(lines) + "\n"


def _block(payload: Mapping[str, object]) -> str:
    return f"```json\n{json.dumps(payload, indent=2, sort_keys=True)}\n```\n"


def render_plan(plan: RoundPlan) -> str:
    """The declaration file: the human page and its machine block."""
    return describe(plan) + "\n" + _block({"round_plan": plan.to_dict()})


def declare(plan: RoundPlan, path: Path) -> Path:
    """Write the declaration before the first cell spends."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_plan(plan), encoding="utf-8")
    return path


def _blocks(text: str) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for chunk in text.split("```json\n")[1:]:
        body = chunk.split("\n```", 1)[0]
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            found.append(data)
    return found


def read_plan(path: Path) -> RoundPlan:
    """The declared batch in ``round.md``, or a refusal naming the remedy.

    Raises:
        RoundRefusalError: No declaration at ``path``; run the plan first.
    """
    if not path.exists():
        msg = f"no declared round at {path}; declare one with `comp round --plan` before it spends"
        raise RoundRefusalError(msg)
    for block in _blocks(path.read_text(encoding="utf-8")):
        if "round_plan" in block:
            return RoundPlan.from_dict(block["round_plan"])  # type: ignore[arg-type]
    msg = f"{path} declares no round (no round_plan block); declare one with `comp round --plan`"
    raise RoundRefusalError(msg)


def read_outcome(path: Path) -> RunOutcome | None:
    """The run recorded beside the declaration, if the lane ran."""
    if not path.exists():
        return None
    for block in _blocks(path.read_text(encoding="utf-8")):
        if "round_outcome" in block:
            return RunOutcome.from_dict(block["round_outcome"])  # type: ignore[arg-type]
    return None


def write_outcome(path: Path, plan: RoundPlan, outcome: RunOutcome) -> None:
    """Record the run beside its declaration, so a close reads both."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = render_plan(plan) + "\n" + _block({"round_outcome": outcome.to_dict()})
    path.write_text(text, encoding="utf-8")


def render_closed(plan: RoundPlan, outcome: RunOutcome | None, page: str) -> str:
    """The closed file: declaration, run record, and the one page."""
    text = render_plan(plan)
    if outcome is not None:
        text += "\n" + _block({"round_outcome": outcome.to_dict()})
    return text + "\n" + page


def _pytest(test: str) -> tuple[bool, str]:
    """Run one job's lock; the tail is the evidence the page cites."""
    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv list, the declared lock node
        [sys.executable, "-m", "pytest", test, "-q"],
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    tail = (result.stdout + result.stderr).strip().splitlines()
    return result.returncode == 0, "\n".join(tail[-5:])


def _misdeclared(job: Job, sweep_task: Callable[[str], None] | None) -> str | None:
    """Why this job cannot run as declared, named before the try block."""
    if job.kind == "measure" and sweep_task is None:
        return "a measure lane names its sweep"
    if job.kind not in {"measure", "fix"}:
        return f"unknown job kind {job.kind!r}"
    return None


def run(  # ruff: ignore[too-many-arguments] - the lane's two executors and its clock
    plan: RoundPlan,
    store: Store,
    *,
    sweep_task: Callable[[str], None] | None = None,
    fix_runner: Callable[[str], tuple[bool, str]] | None = None,
    retest_runner: Callable[[Job], tuple[bool, str]] | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> RunOutcome:
    """Run the declared batch, measuring only what the store lacks.

    The measure lane walks each job's task through the sweep (which resumes
    from the store's keys and is never refreshed here); the fix lane runs
    each job's lock, then its retest. A fix closes only when both pass:
    a passing lock without a green retest is a claim about the fix, not
    evidence. A budget is checked between jobs: a job that crosses it
    finishes, and the rest are named, never silently dropped.
    """
    started = clock()
    before = store.keys()
    done: list[str] = []
    remaining: list[str] = []
    fixes: list[tuple[str, bool, str]] = []
    stopped: str | None = None
    measured = 0
    for index, job in enumerate(plan.jobs):
        over_minutes = (
            plan.budget_minutes is not None
            and (clock() - started) / 60.0 >= plan.budget_minutes
        )
        over_cells = plan.budget_cells is not None and measured >= plan.budget_cells
        if index and (over_minutes or over_cells):
            stopped = (
                f"budget reached before {job.label}: "
                f"{(clock() - started) / 60.0:.1f} min, {measured} cells"
            )
            remaining = [item.label for item in plan.jobs[index:]]
            break
        known = store.keys()
        misdeclared = _misdeclared(job, sweep_task)
        if misdeclared is not None:
            stopped = f"{job.label}: {misdeclared}"
            remaining = [item.label for item in plan.jobs[index:]]
            break
        try:
            if job.kind == "measure":
                sweep_task(job.task)  # type: ignore[union-attr]
                done.append(job.label)
            else:
                ok, detail = (fix_runner or _pytest)(job.test)
                if ok and retest_runner is not None:
                    ok, detail = retest_runner(job)
                elif ok:
                    ok, detail = False, "lock passed; no retest was declared"
                fixes.append((job.label, ok, detail))
                if ok:
                    done.append(job.label)
        except Exception as exc:  # ruff: ignore[blind-except] - a failed job stops the lane and is named, not raised over the batch
            stopped = f"{job.label}: {exc}"
            remaining = [item.label for item in plan.jobs[index:]]
            break
        after = store.keys()
        measured += len(after - known)
    return RunOutcome(
        measured_keys=tuple(sorted(store.keys() - before)),
        jobs_done=tuple(done),
        jobs_remaining=tuple(remaining),
        fix_results=tuple(fixes),
        elapsed_s=clock() - started,
        stopped_reason=stopped,
    )


def _probe_for(row: Health, work: Sequence[Work]) -> tuple[str, str]:
    for item in work:
        if (item.axis, item.primitive) == (row.axis, row.primitive):
            return item.probe, item.test
    return (
        f"uv run comp health --axis {row.axis} --tasks {row.task} "
        f"--primitive {row.primitive} --refresh --seeds 5",
        f"tests/unit/lab/test_health.py::test_{row.primitive}_clears_its_bar",
    )


def next_batch(
    plan: RoundPlan,
    outcome: RunOutcome | None,
    rows: Sequence[Health],
    work: Sequence[Work],
) -> Job:
    """The one batch after this page, in the plan's own priority order.

    What this round left undone first, then a failed lock, then a crashed
    worker (Class I), then the queue's top item as a measure batch, then
    the floor itself: a page in hand is published by proving it still
    holds. Exactly one batch is ever named.
    """
    if outcome is not None and outcome.jobs_remaining:
        label = outcome.jobs_remaining[0]
        return next(job for job in plan.jobs if job.label == label)
    if outcome is not None:
        failed = [label for label, ok, _ in outcome.fix_results if not ok]
        if failed:
            return next(job for job in plan.jobs if job.label == failed[0])
    crashed = [row for row in rows if row.kind == "crash"]
    if crashed:
        row = crashed[0]
        probe, test = _probe_for(row, work)
        return Job(
            kind="fix",
            task=row.task,
            axis=row.axis,
            primitive=row.primitive,
            probe=probe,
            test=test,
            fix_class="I",
            done_when=(
                f"no crash row for {row.axis}={row.primitive} on {row.task} "
                f"after its probe (`{probe}`), and its lock passes: {test}"
            ),
        )
    if work:
        item = work[0]
        task = item.tasks[0] if item.tasks else (plan.tasks[0] if plan.tasks else "")
        return Job(
            kind="measure",
            task=task,
            axis=item.axis,
            primitive=item.primitive,
            probe=item.probe,
            test=item.test,
            done_when=(
                f"a health row for {item.axis}={item.primitive} on {task} "
                f"present in the store (probe: `{item.probe}`)"
            ),
        )
    return Job(
        kind="publish",
        task=plan.tasks[0] if plan.tasks else "",
        done_when="`uv run comp health --check` passes against the committed baseline",
    )


def _job_command(job: Job, plan: RoundPlan) -> str:
    if job in plan.jobs:
        return "uv run comp round --run  # resumes the declared batch"
    if job.kind == "measure":
        return (
            f"uv run comp round --plan --lane measure --tasks {job.task} "
            f"--budget-minutes {plan.budget_minutes or 90:g}"
        )
    if job.kind == "fix":
        klass = job.fix_class or plan.fix_class or "I"
        primitive = f" --primitive {job.primitive}" if job.primitive else ""
        return (
            f"uv run comp round --lane fix --class {klass}{primitive} "
            "--budget-minutes 45"
        )
    return "uv run comp health --check"


def _moved(plan: RoundPlan, rows: Sequence[Health]) -> list[str]:
    lines = []
    for row in rows:
        key = f"{row.task}|{row.axis}|{row.primitive}"
        before = plan.snapshot.get(key, "not measured")
        if before != row.kind:
            value = "—" if row.value is None else f"{row.value:.4f}"
            lines.append(
                f"| {row.task} | {row.axis} | {row.primitive} | {before} | "
                f"{row.kind} | {value} | `{row.box}` |"
            )
    return lines


def close_page(
    plan: RoundPlan,
    outcome: RunOutcome | None,
    rows: Sequence[Health],
    work: Sequence[Work],
    *,
    open_now: Sequence[str] = (),
) -> str:
    """The round's page: measured cells, moved verdicts, one next batch.

    Raises:
        RoundRefusalError: The rows hold no verdict (``instrument : verdict``
            with an empty right side): every row is the machine failing, so
            there is nothing to close on (TODO128 R0b).
    """
    from computronium.lab.health import instrument_ratio

    instrument, verdict = instrument_ratio(rows)
    if not verdict:
        msg = (
            f"no verdict row to close on: instrument : verdict = "
            f"{instrument}:{verdict} in {plan.store}; every row is the "
            "instrument failing, not a primitive measured"
        )
        raise RoundRefusalError(msg)
    remaining = (
        tuple(job.label for job in plan.jobs)
        if outcome is None
        else outcome.jobs_remaining
    )
    measured = () if outcome is None else outcome.measured_keys
    closed = [key for key in plan.open_defects if key not in set(open_now)]
    lines = [
        "## Page",
        "",
        f"- lane: {plan.lane}"
        + (f" (class {plan.fix_class})" if plan.fix_class else ""),
        f"- measured: {len(measured)} new cell(s) in {plan.store}",
        f"- jobs done: {', '.join(outcome.jobs_done) if outcome else '—'}",
        f"- jobs remaining: {', '.join(remaining) or 'none'}",
        f"- defects closed: {', '.join(closed) or 'none'}",
        f"- instrument : verdict: {instrument}:{verdict}",
    ]
    if outcome is not None and outcome.stopped_reason:
        lines.append(f"- stopped: {outcome.stopped_reason}")
    for label, ok, detail in () if outcome is None else outcome.fix_results:
        verdict = "passes" if ok else "FAILS"
        lines.append(
            f"- lock {label}: {verdict} ({detail.splitlines()[-1] if detail else 'no output'})"
        )
    if measured:
        shown = ", ".join(f"`{key}`" for key in measured[:10])
        more = f" … (+{len(measured) - 10} more)" if len(measured) > 10 else ""
        lines.append(f"- measured keys: {shown}{more}")
    lines += [
        "",
        "### Verdicts that moved (each cites its row)",
        "",
        "| task | axis | primitive | was | now | value | box |",
        "|---|---|---|---|---|---:|---|",
    ]
    lines += _moved(plan, rows) or ["| — | — | — | — | — | — | — |"]
    nxt = next_batch(plan, outcome, rows, work)
    lines += [
        "",
        "## Next batch",
        "",
        f"- {nxt.kind} {nxt.axis + '=' if nxt.axis else ''}{nxt.primitive or nxt.task}: "
        f"{nxt.done_when}",
        f"- command: `{_job_command(nxt, plan)}`",
        "",
    ]
    return "\n".join(lines)
