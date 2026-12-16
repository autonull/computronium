"""The loop and its supervisor: coverage decides, the supervisor owns.

One supervisor owns a results directory while a loop (or any long job
under ``supervise``) runs; a second is refused while the first lives.
The child is killed at its deadline and on any normal exit its process
group is already gone. Each loop pass writes one ExperimentBatch and
the pass's report in all three formats, then the coverage table is
recomputed from the files — the order is stored nowhere.
"""

from __future__ import annotations

import contextlib
import importlib
import json
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - the supervised child is an argv
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Self, cast

from computronium.measure.batch import (
    ExperimentBatch,
    current_code_version,
    scan_batches,
)
from computronium.measure.claims import freeze_confirm
from computronium.measure.report import (
    build_report,
    coverage_entries,
    coverage_gate,
    order_entries,
    render_report_html,
    render_report_md,
)
from computronium.measure.runner import Job, execute_jobs

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from computronium.experiment.schema.coordinate import Coordinate, Schedule
    from computronium.measure.batch import BatchSnapshot, Result

__all__ = [
    "LoopOutcome",
    "LoopRefusedError",
    "PassOutcome",
    "SecondSupervisorError",
    "Supervisor",
    "doctor_failures",
    "run_loop",
]

#: The explore stages, cheapest deciding step first: a starts-up check
#: (one seed, two epochs so the curve can show movement), then a
#: two-seed short experiment.
# Each stage's seed pool and epochs. A pass spends only the seeds an entry
# lacks, so a thin entry costs one row, not a re-run of the seed it holds.
_STAGES: dict[str, tuple[tuple[int, ...], int]] = {
    "startup": ((0,), 2),
    "short": ((0, 1), 1),
    "confirm": ((), 3),
}
_FAILED_PARTS_LIMIT = 3


class SecondSupervisorError(RuntimeError):
    """A second supervisor was offered a directory the first still owns."""


class LoopRefusedError(ValueError):
    """The doctor preflight refused the loop before it spent a result."""


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class Supervisor:
    """The single owner of one results directory, by lockfile pid."""

    def __init__(self, results_dir: Path) -> None:
        self._dir = Path(results_dir)
        self._lock_path = self._dir / "supervisor.lock"
        self._token = ""
        self._held = False

    @property
    def lock_path(self) -> Path:
        """The lockfile naming the owning supervisor."""
        return self._lock_path

    def _read_pid(self) -> int | None:
        try:
            data = json.loads(self._lock_path.read_text(encoding="utf-8"))
            pid = data.get("pid")
            return int(pid) if isinstance(pid, int) else None
        except OSError, json.JSONDecodeError, TypeError, ValueError:
            return None

    def active_pid(self) -> int | None:
        """The owning pid when a live supervisor holds the directory."""
        pid = self._read_pid()
        return pid if pid is not None and _pid_alive(pid) else None

    def acquire(self) -> Self:
        """Take ownership; refuse while a live supervisor owns the directory."""
        if self._held:
            msg = f"this process already supervises {self._dir}"
            raise SecondSupervisorError(msg)
        self._dir.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self._lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                owner = self.active_pid()
                if owner is not None:
                    msg = (
                        f"a supervisor (pid {owner}) already owns {self._dir}; "
                        "a second supervisor is refused while the first lives"
                    )
                    raise SecondSupervisorError(msg)
                self._lock_path.unlink(missing_ok=True)
                continue
            self._token = json.dumps(
                {"pid": os.getpid(), "started": datetime.now(UTC).isoformat()},
                sort_keys=True,
            )
            os.write(fd, self._token.encode())
            os.close(fd)
            self._held = True
            return self
        msg = f"cannot take ownership of {self._dir}"
        raise SecondSupervisorError(msg)

    def release(self) -> None:
        """Give the directory back; only the owner's own token unlinks."""
        if not self._held:
            return
        self._held = False
        try:
            if self._lock_path.read_text(encoding="utf-8") == self._token:
                self._lock_path.unlink(missing_ok=True)
        except OSError:
            return

    def __enter__(self) -> Self:
        return self.acquire()

    def __exit__(self, *exc: object) -> None:
        self.release()

    def run_child(self, argv: Sequence[str], *, deadline_s: float | None = None) -> int:
        """Run one child to its deadline; kill its group when it overruns.

        Output is unbuffered and inherited. On any normal exit the child
        has exited — no orphan behaviour to clean up.
        """
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - argv list from the caller
            list(argv), env=env, start_new_session=True
        )
        try:
            return proc.wait(timeout=deadline_s)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError, PermissionError:
            return proc.wait()
        try:
            return proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
            return proc.wait()


def doctor_failures(results_dir: Path) -> list[str]:
    """The loop preflight: environment imports and a writable store."""
    failures: list[str] = []
    for name in ("optuna", "scipy", "torchvision", "pytest"):
        try:
            importlib.import_module(name)
        except ImportError as exc:
            failures.append(f"import {name}: {exc}")
    target = Path(results_dir)
    try:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / ".doctor-probe"
        probe.write_text("measure doctor\n", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError as exc:
        failures.append(f"{target} is not writable: {exc}")
    return failures


@dataclass(frozen=True, slots=True)
class PassOutcome:
    """One loop pass: the batch it wrote and what that pass spent."""

    index: int
    batch_id: str
    path: Path
    stage: str
    written: int
    ok: int
    refused: int
    spend: int
    #: ``sequential`` when the batch stopped at a decided look, else ``n_max``.
    stop_reason: str = "n_max"


@dataclass(frozen=True, slots=True)
class LoopOutcome:
    """A loop run: its passes, its spend, why it stopped, the gate."""

    passes: tuple[PassOutcome, ...]
    spent: int
    stopped: str
    gate: dict[str, object]
    reports: tuple[Path, ...]


def _stage_for(
    entry: Mapping[str, object], *, current_version: str | None = None
) -> str | None:
    if not entry.get("legal"):
        return None
    classification = entry.get("classification")
    if classification in {"not_measured", "refused"}:
        return "startup"
    if classification == "thin":
        return "short"
    if classification in {"blocked", "unattributed"}:
        latest = entry.get("latest_version")
        if current_version is None or latest != current_version:
            return "startup"
    return None


def _pending_entries(
    entries: Sequence[Mapping[str, object]], current_version: str
) -> list[tuple[Mapping[str, object], str]]:
    return [
        (entry, stage)
        for entry in entries
        if (stage := _stage_for(entry, current_version=current_version)) is not None
    ]


def _schedule_for(stage: str, task: str, seed: int, device: str) -> Schedule:
    from computronium.experiment.schema.coordinate import Schedule

    seeds, epochs = _STAGES[stage]
    _ = seeds
    return Schedule(
        fidelity="L1",
        seed=seed,
        n_seeds=1,
        epochs=epochs,
        batch_limit=0,
        budget_id="L1_measure",
        task_id=task,
        batch_size=32,
        param_budget=50_000,
        device=device,
    )


def run_loop(
    *,
    results_dir: Path,
    budget_results: int,
    tasks: Sequence[str] | None = None,
    up_to: str = "explore",
    workers: int = 1,
    device: str = "auto",
    timeout_for: Callable[[Job], float] | None = None,
    supervise: bool = True,
) -> LoopOutcome:
    """Run explore-stage passes until the result budget or the table ends.

    A refusal spends no measurement; only non-refused results spend
    budget. Three failed parts (a pass with no successful result) in a
    row stop the loop. Each pass archives a report in md, JSON and HTML.
    """
    failures = doctor_failures(Path(results_dir))
    if failures:
        raise LoopRefusedError("doctor preflight refused: " + "; ".join(failures))
    supervisor = Supervisor(Path(results_dir)) if supervise else None
    if supervisor is not None:
        supervisor.acquire()
    try:
        return _run_loop_body(
            results_dir=Path(results_dir),
            budget_results=budget_results,
            tasks=tasks,
            up_to=up_to,
            workers=workers,
            device=device,
            timeout_for=timeout_for,
        )
    finally:
        if supervisor is not None:
            supervisor.release()


def _missing_seeds(entry: Mapping[str, object], stage: str) -> tuple[int, ...]:
    """The stage's seeds this entry does not hold: what one pass may spend."""
    held = {int(seed) for seed in cast("Sequence[int]", entry.get("seeds", ()))}
    return tuple(seed for seed in _STAGES[stage][0] if seed not in held)


def _choose_pass(
    pending: Sequence[tuple[Mapping[str, object], str]], stage: str, remaining: int
) -> list[tuple[Mapping[str, object], tuple[int, ...]]]:
    """Top entries at one stage, truncated to the remaining result budget."""
    chosen: list[tuple[Mapping[str, object], tuple[int, ...]]] = []
    for entry, entry_stage in pending:
        if entry_stage != stage:
            continue
        seeds = _missing_seeds(entry, stage)
        if not seeds:
            continue
        if sum(len(s) for _, s in chosen) + len(seeds) > remaining:
            if not chosen and remaining > 0:
                chosen.append((entry, seeds[:remaining]))
            break
        chosen.append((entry, seeds))
    return chosen


def _pass_jobs(
    chosen: Sequence[tuple[Mapping[str, object], tuple[int, ...]]],
    stage: str,
    device: str,
) -> tuple[list[Job], list[str]]:
    """Jobs and entry tasks for one pass at one stage."""
    from computronium.experiment.schema.coordinate import Coordinate

    jobs: list[Job] = []
    tasks: list[str] = []
    for entry, seeds in chosen:
        coordinate = Coordinate.from_dict(dict(entry["system"]))  # type: ignore[arg-type]
        task = str(entry["task"])
        tasks.append(task)
        jobs.extend(
            Job(
                coordinate=coordinate,
                schedule=_schedule_for(stage, task, seed, device),
            )
            for seed in seeds
        )
    return jobs, tasks


def _execute_pass(
    results_dir: Path,
    index: int,
    stage: str,
    chosen: Sequence[tuple[Mapping[str, object], tuple[int, ...]]],
    jobs: Sequence[Job],
    job_tasks: Sequence[str],
    *,
    workers: int,
    timeout_for: Callable[[Job], float] | None,
) -> tuple[str, Path, list[Result]]:
    """Write one pass's ExperimentBatch and run its jobs into it."""
    header: dict[str, object] = {
        "question": f"loop pass {index} ({stage})",
        "proposed_by": "loop",
        "kind": "explore",
        "declared": {
            "systems": [dict(entry["system"]) for entry, _ in chosen]  # type: ignore[arg-type]
        },
        "tasks": sorted(set(job_tasks)),
        "seeds": sorted({seed for _, seeds in chosen for seed in seeds}),
        "epochs": _STAGES[stage][1],
        "fidelity": "L1",
        "max_results": len(jobs),
    }
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = results_dir / f"loop-pass-{index:04d}-{stamp}.sqlite3"
    counter = 2
    while path.exists():
        path = results_dir / f"loop-pass-{index:04d}-{stamp}-{counter}.sqlite3"
        counter += 1
    batch = ExperimentBatch.create(path, header)
    try:
        written = execute_jobs(
            batch, list(jobs), workers=workers, timeout_for=timeout_for
        )
    finally:
        batch.close()
    return batch.id, path, list(written)


def _search_pass(
    results_dir: Path,
    index: int,
    entries: Sequence[Mapping[str, object]],
    searched: set[str],
    remaining: int,
    *,
    workers: int,
    device: str,
    timeout_for: Callable[[Job], float] | None,
) -> PassOutcome | None:
    """One search pass on the cheapest unsearched task, or ``None``."""
    from computronium.measure.search import SearchSpec, run_search

    for entry in entries:
        task = str(entry.get("task"))
        if task in searched:
            continue
        searched.add(task)
        outcome = run_search(
            results_dir,
            SearchSpec(
                task=task,
                trials=max(1, min(remaining, 8)),
                workers=workers,
                device=device,
            ),
            timeout_for=timeout_for,
            supervise=False,
        )
        return PassOutcome(
            index=index,
            batch_id=outcome.batch_id,
            path=outcome.path,
            stage="search",
            written=outcome.written,
            ok=outcome.ok,
            refused=0,
            spend=outcome.written,
        )
    return None


def _run_search_stage(
    results_dir: Path,
    index: int,
    entries: Sequence[Mapping[str, object]],
    searched: set[str],
    remaining: int,
    *,
    up_to: str,
    workers: int,
    device: str,
    timeout_for: Callable[[Job], float] | None,
) -> tuple[PassOutcome | None, bool]:
    """The search stage for an exhausted explore table: pass and streak delta."""
    if up_to not in {"search", "confirm"}:
        return None, False
    passed = _search_pass(
        results_dir,
        index,
        entries,
        searched,
        remaining,
        workers=workers,
        device=device,
        timeout_for=timeout_for,
    )
    if passed is None:
        return None, False
    return passed, passed.ok == 0 and passed.spend > 0


def _confirm_candidate(
    snapshots: Sequence[BatchSnapshot], task: str, device: str
) -> tuple[Coordinate, Coordinate] | None:
    """(best measured treatment, reference) for one task's confirm pass."""
    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.measure.systems import reference_system

    reference = reference_system(task, device=device)
    best_row: Result | None = None
    best_score: float | None = None
    for snap in snapshots:
        for row in snap.results:
            if (
                row.task != task
                or row.system_hash == reference.cell_key()
                or row.status != "ok"
            ):
                continue
            score = row.score()
            if score is None:
                continue
            better = (
                best_score is None
                or (row.direction == "maximize" and score > best_score)
                or (row.direction != "maximize" and score < best_score)
            )
            if better:
                best_row, best_score = row, score
    if best_row is None:
        return None
    try:
        treatment = Coordinate.from_dict(dict(best_row.system))
    except Exception:  # ruff: ignore[blind-except] - an unreadable best cannot be confirmed
        return None
    return treatment, reference


def _already_confirmed(
    snapshots: Sequence[BatchSnapshot], task: str, pair: frozenset[str]
) -> bool:
    """Whether a confirm batch for this task already covers this pair."""
    for snap in snapshots:
        header = snap.header
        if header.get("kind") != "confirm":
            continue
        tasks = header.get("tasks")
        confirm = header.get("confirm")
        metas = confirm.get("systems") if isinstance(confirm, dict) else None
        if (
            not isinstance(tasks, list)
            or task not in tasks
            or not isinstance(metas, list)
        ):
            continue
        hashes = {
            str(m.get("system_hash"))
            for m in metas
            if isinstance(m, dict) and m.get("system_hash")
        }
        if pair <= hashes:
            return True
    return False


def _write_confirm_pass(  # ruff: ignore[too-many-arguments] - one confirm pass's write inputs
    results_dir: Path,
    index: int,
    task: str,
    treatment: Coordinate,
    reference: Coordinate,
    seed_lists: Sequence[Sequence[int]],
    tuning: Sequence[int],
    *,
    workers: int,
    device: str,
    timeout_for: Callable[[Job], float] | None,
) -> PassOutcome:
    """Write one confirm batch (frozen header first) and run its pairs.

    The header declares the whole schedule — the look count, the margin, the
    seed order — before the first job, and pairs run in that order: the first
    look whose boundary decides stops the batch, so a decisive effect pays the
    looks it needed instead of all `n_max` of them.
    """
    from computronium.measure.claims import sequential_step

    confirm = freeze_confirm(
        task, [treatment, reference], seed_lists, tuning_results=tuning
    )
    n_max = sum(len(one) for one in seed_lists)
    confirm["looks"] = n_max
    confirm["sequential"] = True
    header: dict[str, object] = {
        "question": f"loop confirm {task}",
        "proposed_by": "loop",
        "kind": "confirm",
        "declared": {"systems": [c.to_dict() for c in (treatment, reference)]},
        "tasks": [task],
        "epochs": _STAGES["confirm"][1],
        "fidelity": "L1",
        "max_results": 2 * n_max,
        "confirm": confirm,
    }
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = results_dir / f"loop-confirm-{index:04d}-{stamp}.sqlite3"
    batch = ExperimentBatch.create(path, header)
    written: list[Result] = []
    stop_reason = "n_max"
    hashes = (treatment.cell_key(), reference.cell_key())
    metric = str(confirm["metric"])
    alpha = float(confirm["alpha"])  # type: ignore[arg-type]
    margin = float(confirm["margin"])  # type: ignore[arg-type]
    try:
        for step in range(max(len(one) for one in seed_lists)):
            spent = [one[: step + 1] for one in seed_lists]
            jobs = [
                Job(
                    coordinate=coordinate,
                    schedule=_schedule_for("confirm", task, one[step], device),
                )
                for coordinate in (treatment, reference)
                for one in seed_lists
                if step < len(one)
            ]
            written.extend(
                execute_jobs(batch, jobs, workers=workers, timeout_for=timeout_for)
            )
            boundary = sequential_step(
                written,
                hashes,
                spent,
                task,
                metric=metric,
                alpha=alpha,
                margin=margin,
                looks=n_max,
            )
            if boundary is not None and boundary.stop_reason == "sequential":
                stop_reason = "sequential"
                break
    finally:
        batch.close()
    return PassOutcome(
        index=index,
        batch_id=batch.id,
        path=path,
        stage="confirm",
        written=len(written),
        ok=sum(1 for row in written if row.status == "ok"),
        refused=sum(1 for row in written if row.status == "refused"),
        spend=sum(1 for row in written if row.status != "refused"),
        stop_reason=stop_reason,
    )


def _confirm_pass(
    results_dir: Path,
    index: int,
    entries: Sequence[Mapping[str, object]],
    snapshots: Sequence[BatchSnapshot],
    remaining: int,
    *,
    workers: int,
    device: str,
    timeout_for: Callable[[Job], float] | None,
) -> tuple[PassOutcome | None, str]:
    """One confirm pass: fresh fixed-size lists, frozen header, full short length."""
    from computronium.measure.claims import fresh_seed_lists

    for entry in entries:
        task = str(entry.get("task"))
        candidate = _confirm_candidate(snapshots, task, device)
        if candidate is None:
            continue
        treatment, reference = candidate
        pair = frozenset({treatment.cell_key(), reference.cell_key()})
        if _already_confirmed(snapshots, task, pair):
            continue
        hashes = [treatment.cell_key(), reference.cell_key()]
        seed_lists = fresh_seed_lists(snapshots, hashes, task)
        needed = sum(len(one) for one in seed_lists) * 2
        if remaining < needed:
            return (
                None,
                f"confirm stage needs {needed} results for {task}; budget short",
            )
        tuning = [
            sum(
                1
                for snap in snapshots
                if snap.header.get("kind") == "search"
                for row in snap.results
                if row.task == task
                and row.system_hash == system_hash
                and row.status == "ok"
            )
            for system_hash in hashes
        ]
        return _write_confirm_pass(
            results_dir,
            index,
            task,
            treatment,
            reference,
            seed_lists,
            tuning,
            workers=workers,
            device=device,
            timeout_for=timeout_for,
        ), ""
    return None, "no entries left at the explore, search or confirm stages"


def _run_confirm_stage(
    results_dir: Path,
    index: int,
    entries: Sequence[Mapping[str, object]],
    snapshots: Sequence[BatchSnapshot],
    remaining: int,
    *,
    workers: int,
    device: str,
    timeout_for: Callable[[Job], float] | None,
) -> tuple[PassOutcome | None, bool, str]:
    """The confirm stage once explore and search are exhausted."""
    passed, reason = _confirm_pass(
        results_dir,
        index,
        entries,
        snapshots,
        remaining,
        workers=workers,
        device=device,
        timeout_for=timeout_for,
    )
    failed = passed is not None and passed.ok == 0 and passed.spend > 0
    return passed, failed, reason


def _exhausted_pass(  # ruff: ignore[too-many-arguments] - search+confirm dispatch needs the loop state
    results_dir: Path,
    index: int,
    entries: Sequence[Mapping[str, object]],
    snapshots: Sequence[BatchSnapshot],
    searched: set[str],
    remaining: int,
    *,
    up_to: str,
    workers: int,
    device: str,
    timeout_for: Callable[[Job], float] | None,
) -> tuple[PassOutcome | None, bool, str]:
    """Search, then confirm, once the explore table has no pending entries."""
    searched_pass, failed_delta = _run_search_stage(
        results_dir,
        index,
        entries,
        searched,
        remaining,
        up_to=up_to,
        workers=workers,
        device=device,
        timeout_for=timeout_for,
    )
    if searched_pass is not None:
        return searched_pass, failed_delta, ""
    if up_to == "confirm":
        return _run_confirm_stage(
            results_dir,
            index,
            entries,
            snapshots,
            remaining,
            workers=workers,
            device=device,
            timeout_for=timeout_for,
        )
    return None, False, "no entries left at the explore stages"


def _run_loop_body(  # ruff: ignore[too-many-locals, too-many-statements] - one loop: budget, passes, failure streak, gate
    *,
    results_dir: Path,
    budget_results: int,
    tasks: Sequence[str] | None,
    up_to: str,
    workers: int,
    device: str,
    timeout_for: Callable[[Job], float] | None,
) -> LoopOutcome:
    reports_dir = results_dir / "reports"
    current_version = current_code_version()
    passes: list[PassOutcome] = []
    report_paths: list[Path] = []
    spent = 0
    failed_parts = 0
    searched: set[str] = set()
    stopped = "budget spent"
    index = 0
    while spent < budget_results:
        snapshots = scan_batches(results_dir)
        entries = order_entries(coverage_entries(snapshots, tasks))
        pending = _pending_entries(entries, current_version)
        if not pending:
            stage_pass, failed_delta, exhausted = _exhausted_pass(
                results_dir,
                index,
                entries,
                snapshots,
                searched,
                budget_results - spent,
                up_to=up_to,
                workers=workers,
                device=device,
                timeout_for=timeout_for,
            )
            if stage_pass is None:
                stopped = exhausted
                break
            passes.append(stage_pass)
            spent += stage_pass.spend
            failed_parts = failed_parts + 1 if failed_delta else 0
            report_paths.extend(
                _write_pass_reports(results_dir, reports_dir, index, tasks)
            )
            index += 1
            if failed_parts >= _FAILED_PARTS_LIMIT:
                stopped = "three failed parts in a row"
                break
            continue
        stage = pending[0][1]
        chosen = _choose_pass(pending, stage, budget_results - spent)
        if not chosen:
            stopped = "budget spent"
            break
        jobs, job_tasks = _pass_jobs(chosen, stage, device)
        batch_id, path, written = _execute_pass(
            results_dir,
            index,
            stage,
            chosen,
            jobs,
            job_tasks,
            workers=workers,
            timeout_for=timeout_for,
        )
        ok = sum(1 for row in written if row.status == "ok")
        refused = sum(1 for row in written if row.status == "refused")
        spend = len(written) - refused
        spent += spend
        passes.append(
            PassOutcome(
                index=index,
                batch_id=batch_id,
                path=path,
                stage=stage,
                written=len(written),
                ok=ok,
                refused=refused,
                spend=spend,
            )
        )
        if written and spend > 0 and ok == 0:
            failed_parts += 1
        elif ok > 0 or refused > 0:
            failed_parts = 0
        report_paths.extend(_write_pass_reports(results_dir, reports_dir, index, tasks))
        index += 1
        if failed_parts >= _FAILED_PARTS_LIMIT:
            stopped = "three failed parts in a row"
            break
    snapshots = scan_batches(results_dir)
    final_entries = coverage_entries(snapshots, tasks)
    gate = coverage_gate(final_entries)
    return LoopOutcome(
        passes=tuple(passes),
        spent=spent,
        stopped=stopped,
        gate=gate,
        reports=tuple(report_paths),
    )


def _write_pass_reports(
    results_dir: Path,
    reports_dir: Path,
    index: int,
    tasks: Sequence[str] | None,
) -> list[Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    previous: dict[str, object] | None = None
    archived = sorted(reports_dir.glob("pass-*.json"))
    if archived:
        try:
            previous = json.loads(archived[-1].read_text(encoding="utf-8"))
        except OSError, json.JSONDecodeError:
            previous = None
    report = build_report(
        scan_batches(results_dir),
        tasks=list(tasks) if tasks is not None else None,
        previous=previous,
    )
    stem = reports_dir / f"pass-{index:04d}"
    paths = [Path(f"{stem}.md"), Path(f"{stem}.json"), Path(f"{stem}.html")]
    paths[0].write_text(render_report_md(report), encoding="utf-8")
    paths[1].write_text(
        json.dumps(report, indent=2, sort_keys=True, default=str), encoding="utf-8"
    )
    paths[2].write_text(render_report_html(report), encoding="utf-8")
    return paths
