"""Commands: measure, search, loop, report, fix, doctor, node.

``measure`` is the only command that runs declared systems. ``report``
never writes results. ``fix`` runs the named test (its path and outcome
land in the new ExperimentBatch's header, pass or fail) plus the given
systems, and exits 0 only when both pass. ``doctor`` spends nothing.
``node`` serves the same commands as jobs over HTTP, one at a time,
each job a child process writing ExperimentBatch files into the node's
results directory; its artifacts are those files plus loop reports.
``node call update`` pushes the committed tree (``git archive HEAD`` of
the code and dependency files); the node extracts it over its serve
root and restarts into it.
"""

from __future__ import annotations

import argparse
import contextlib
import gzip
import http.client
import io
import ipaddress
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess  # ruff: ignore[suspicious-subprocess-import] - fix runs the named test; node jobs are children
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
import zlib
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, cast
from urllib.parse import unquote, urlsplit

from computronium.experiment.schema.coordinate import Coordinate, Schedule
from computronium.measure.batch import (
    BatchSnapshot,
    CodeVersionError,
    ExperimentBatch,
    Result,
    current_code_version,
    scan_batches,
    stored_ok_keys,
)
from computronium.measure.capabilities import capabilities, render_capabilities
from computronium.measure.claims import freeze_confirm, fresh_seed_lists
from computronium.measure.loop import (
    SecondSupervisorError,
    doctor_failures,
    run_loop,
)
from computronium.measure.report import (
    build_report,
    dashboard_page,
    gate_report,
    render_gate_md,
    render_report_html,
    render_report_md,
)
from computronium.measure.runner import Job, execute_jobs

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

__all__ = ["COMMANDS", "COMMAND_HELP", "main", "make_node_server", "make_server"]

_FALLBACK_TIMEOUT_S = 600.0
#: Commands a node job may run (``report``/``doctor`` spend nothing and
#: need no job; ``node`` itself never nests).
_NODE_COMMANDS = frozenset({"measure", "search", "loop", "fix"})

#: Largest update archive a node accepts (the committed tree gzips to ~2 MB).
_UPDATE_MAX_BYTES = 64 * 1024 * 1024
#: The only non-package paths an update may land.
_UPDATE_FILES = frozenset({"pyproject.toml", "uv.lock"})

#: The one command table: parser help and the docs' CLI table read it.
COMMAND_HELP: dict[str, str] = {
    "measure": "run declared systems into an ExperimentBatch",
    "search": "full-space search into a search ExperimentBatch",
    "loop": "the continuous loop: explore, search and confirm stages",
    "report": "the report over ExperimentBatch files; writes no results",
    "capabilities": "the capability inventory: axes, evidence, kernel rungs",
    "fix": "run a test plus probe systems into a new ExperimentBatch",
    "doctor": "spend nothing: environment, code version, writable store",
    "node": "declared jobs over HTTP, one at a time",
}
COMMANDS = tuple(COMMAND_HELP)


def _stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S")


def _load_systems(path: Path) -> list[tuple[Coordinate, str | None]]:
    """Declared systems from a JSON file: bare systems, or system/task pairs."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"cannot read systems file {path}: {exc}"
        raise ValueError(msg) from exc
    if isinstance(data, dict) and isinstance(data.get("systems"), list):
        entries = data["systems"]
    elif isinstance(data, dict) and "substrate" in data:
        entries = [data]
    elif isinstance(data, list):
        entries = data
    else:
        msg = f"{path} must hold a system, a list of systems, or {{systems: [...]}}"
        raise ValueError(msg)
    loaded: list[tuple[Coordinate, str | None]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            msg = f"{path}: each system must be a JSON object"
            raise TypeError(msg)
        if isinstance(entry.get("system"), dict):
            task = entry.get("task")
            loaded.append((
                Coordinate.from_dict(entry["system"]),
                None if task is None else str(task),
            ))
        else:
            loaded.append((
                Coordinate.from_dict(entry),
                entry.get("task") and str(entry["task"]),
            ))  # type: ignore[arg-type]
    return loaded


def _check_task(task: str) -> None:
    from computronium.experiment.registry.task_registry import get_task_registry

    registry = get_task_registry()
    if task not in registry:
        msg = f"unknown task {task!r}; registered: {list(registry.task_ids())}"
        raise ValueError(msg)


def _schedule(args: argparse.Namespace, task: str, seed: int) -> Schedule:
    return Schedule(
        fidelity=args.fidelity,
        seed=seed,
        n_seeds=1,
        epochs=args.epochs,
        batch_limit=args.batch_limit,
        budget_id=f"{args.fidelity}_measure",
        task_id=task,
        batch_size=args.batch_size,
        param_budget=args.param_budget,
        device=args.device,
        backend=getattr(args, "backend", "auto"),
        continual_tasks=args.continual_tasks,
    )


def _jobs_for(
    args: argparse.Namespace,
    systems: Sequence[tuple[Coordinate, str]],
    seeds: Sequence[int],
) -> list[Job]:
    return [
        Job(
            coordinate=system,
            schedule=_schedule(args, task, seed),
            threads=args.threads,
        )
        for system, task in systems
        for seed in seeds
    ]


#: The watchdog never goes below this, however fast the measured cell was:
#: a sub-second budget (2x a 0.3 s xor cell) times out cold workers on
#: first-job lazy initialisation and manufactures timeout rows.
_MIN_TIMEOUT_S = 30.0


def _timeout_for(args: argparse.Namespace, results_dir: Path):
    """Twice the measured time from a first timed result; fallback 600 s."""
    snapshots = scan_batches(results_dir)
    prices: dict[str, float] = {}
    for snap in snapshots:
        for row in snap.results:
            if row.status == "ok" and row.walltime_s > 0:
                prices[row.key] = row.walltime_s

    def _price(job: Job) -> float:
        if args.timeout_s is not None:
            return float(args.timeout_s)
        measured = prices.get(job.key)
        return max(2.0 * measured, _MIN_TIMEOUT_S) if measured else _FALLBACK_TIMEOUT_S

    return _price


def _open_or_create(path: Path, header: dict[str, object]) -> ExperimentBatch:
    """Resume a matching batch, create a new one, or refuse by name."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        return ExperimentBatch.create(path, header)
    batch = ExperimentBatch.open(path)
    for field in (
        "kind",
        "tasks",
        "seeds",
        "confirm",
        "epochs",
        "fidelity",
        "declared",
    ):
        if batch.header.get(field) != header.get(field):
            msg = (
                f"{path.name} declares a different {field}; start a new ExperimentBatch"
            )
            raise CodeVersionError(msg)
    return batch


def _new_batch_path(results_dir: Path, stem: str) -> Path:
    path = results_dir / f"{stem}.sqlite3"
    counter = 2
    while path.exists():
        path = results_dir / f"{stem}-{counter}.sqlite3"
        counter += 1
    return path


def _summary(batch: ExperimentBatch) -> str:
    rows = batch.results()
    by_status: dict[str, int] = {}
    for row in rows:
        by_status[row.status] = by_status.get(row.status, 0) + 1
    spread = ", ".join(f"{k}={v}" for k, v in sorted(by_status.items())) or "no rows"
    return f"{batch.path}: {len(rows)} row(s) ({spread}); code {batch.version[:12]}"


def _run_pipeline(
    args: argparse.Namespace,
    batch: ExperimentBatch,
    jobs: list[Job],
) -> list[Result]:
    return execute_jobs(
        batch,
        jobs,
        workers=args.workers,
        timeout_for=_timeout_for(args, Path(args.results_dir)),
    )


def _parse_confirm_seeds(raw: str) -> list[list[int]]:
    """``1,2,3;10,11,12`` → two frozen seed lists."""
    lists: list[list[int]] = []
    for part in raw.split(";"):
        seeds = [int(s) for s in part.split(",") if s.strip()]
        if not seeds:
            msg = f"bad --confirm-seeds {raw!r}: empty seed list"
            raise ValueError(msg)
        lists.append(seeds)
    if len(lists) < 2:
        msg = "--confirm-seeds needs at least two ';'-separated lists"
        raise ValueError(msg)
    return lists


def _tuning_amounts(raw: str | int | None, count: int) -> list[int]:
    """One tuning budget per compared system: ``8`` broadcasts, ``8,0`` pairs."""
    amounts = [int(part) for part in str(raw or 0).split(",") if part.strip()]
    if not amounts:
        amounts = [0]
    if len(amounts) == 1:
        return amounts * count
    if len(amounts) != count:
        msg = f"--tuning-results {raw!r} names {len(amounts)} amounts, not {count}"
        raise ValueError(msg)
    return amounts


def _seeds_and_header(
    args: argparse.Namespace,
    kind: str,
    systems: Sequence[tuple[Coordinate, str]],
    *,
    confirm_seed_lists: Sequence[Sequence[int]] | None = None,
) -> tuple[list[int], dict[str, object]]:
    declared = {"systems": [system.to_dict() for system, _ in systems]}
    tasks = sorted({task for _, task in systems})
    header: dict[str, object] = {
        "question": args.question or f"{kind} {','.join(tasks)}",
        "proposed_by": args.proposed_by,
        "kind": kind,
        "declared": declared,
        "tasks": tasks,
        "epochs": args.epochs,
        "fidelity": args.fidelity,
        "max_results": 0,  # filled by the caller once jobs are counted
    }
    if kind == "confirm":
        lists = confirm_seed_lists or []
        header["confirm"] = freeze_confirm(
            tasks[0],
            [system for system, _ in systems],
            lists,
            margin=getattr(args, "margin", None),
            alpha=float(getattr(args, "alpha", 0.05)),
            tuning_factor=float(getattr(args, "tuning_factor", 1.0)),
            tuning_results=_tuning_amounts(
                getattr(args, "tuning_results", 0), len(systems)
            ),
        )
        return [seed for one in lists for seed in one], header
    seeds = list(range(args.seeds))
    header["seeds"] = seeds
    return seeds, header


def _confirm_ordering(
    args: argparse.Namespace, systems: list[Coordinate], reference: Coordinate
) -> tuple[list[Coordinate], list[list[int]]]:
    """Treatments first, reference last, with the frozen seed lists."""
    treatments = [s for s in systems if s.cell_key() != reference.cell_key()]
    if not treatments:
        msg = "confirm needs a treatment system besides the reference (--systems)"
        raise ValueError(msg)
    ordered = [*treatments, reference]
    if args.confirm_seeds:
        return ordered, _parse_confirm_seeds(args.confirm_seeds)
    hashes = [s.cell_key() for s in ordered]
    lists = fresh_seed_lists(
        scan_batches(Path(args.results_dir)), hashes, args.task, per_list=args.seeds
    )
    return ordered, lists


def _declared_systems(
    args: argparse.Namespace, reference: Coordinate
) -> list[Coordinate]:
    """The systems this measure invocation names, before the reference rule."""
    from computronium.measure.systems import (
        every_option_systems,
        one_axis_systems,
        three_point_systems,
    )

    if args.three_points:
        return three_point_systems(
            args.task, args.three_points, reference, device=args.device
        )
    if args.systems is not None:
        systems: list[Coordinate] = []
        for coordinate, task in _load_systems(args.systems):
            if task is not None and task != args.task:
                msg = f"{args.systems} names task {task!r}, not {args.task!r}"
                raise ValueError(msg)
            systems.append(coordinate)
        if all(s.cell_key() != reference.cell_key() for s in systems) and not (
            getattr(args, "no_reference", False)
        ):
            systems.insert(0, reference)
        return systems
    if args.one_axis:
        return one_axis_systems(
            args.task, reference, legal_only=True, device=args.device
        )
    if args.every_option:
        return every_option_systems(args.task, reference, device=args.device)
    return [reference]


def _new_jobs(
    results_dir: Path, jobs: list[Job], *, remeasure: bool = False
) -> list[Job]:
    """The jobs not already measured ``ok`` at this code version, reported."""
    if remeasure or not results_dir.is_dir():
        return jobs
    stored = stored_ok_keys(scan_batches(results_dir), current_code_version())
    fresh = [job for job in jobs if job.key not in stored]
    if len(fresh) < len(jobs):
        print(f"measure: {len(jobs) - len(fresh)} stored row(s) reused, not re-run")
    return fresh


def _run_measure(args: argparse.Namespace) -> int:
    from computronium.measure.systems import dedup, reference_system

    _check_task(args.task)
    reference = reference_system(args.task, device=args.device)
    systems = dedup(_declared_systems(args, reference))
    confirm_lists: list[list[int]] | None = None
    if args.kind == "confirm":
        systems, confirm_lists = _confirm_ordering(args, systems, reference)
    paired = [(system, args.task) for system in systems]
    seeds, header = _seeds_and_header(
        args, args.kind, paired, confirm_seed_lists=confirm_lists
    )
    results_dir = Path(args.results_dir)
    jobs = _new_jobs(
        results_dir,
        _jobs_for(args, paired, seeds),
        remeasure=bool(getattr(args, "remeasure", False)),
    )
    if not jobs:
        print("measure: every declared row is already stored; nothing to run")
        return 0
    header["max_results"] = len(jobs)
    if args.batch:
        path = results_dir / f"{args.batch}.sqlite3"
        batch = _open_or_create(path, header)
    else:
        path = _new_batch_path(results_dir, f"{args.task}-{args.kind}-{_stamp()}")
        batch = ExperimentBatch.create(path, header)
    try:
        _run_pipeline(args, batch, jobs)
        print(_summary(batch))
    finally:
        batch.close()
    return 0


def _run_fix(args: argparse.Namespace) -> int:
    if args.task:
        _check_task(args.task)
    try:
        result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv list, the named test
            [sys.executable, "-m", "pytest", args.test, "-q"],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        passed = result.returncode == 0
        tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-5:])
    except (OSError, subprocess.TimeoutExpired) as exc:
        passed, tail = False, f"the test did not run: {exc}"
    loaded = _load_systems(args.systems)
    paired: list[tuple[Coordinate, str]] = []
    for coordinate, task in loaded:
        chosen = task or args.task
        if chosen is None:
            msg = "fix needs --task for a systems file that names no task"
            raise ValueError(msg)
        paired.append((coordinate, chosen))
    for task in sorted({t for _, t in paired}):
        _check_task(task)
    seeds, header = _seeds_and_header(args, "explore", paired)
    header["test"] = {"path": args.test, "passed": passed}
    jobs = _jobs_for(args, paired, seeds)
    header["max_results"] = len(jobs)
    results_dir = Path(args.results_dir)
    stem = args.batch or f"fix-{Path(args.test).stem}-{_stamp()}"
    batch = ExperimentBatch.create(_new_batch_path(results_dir, stem), header)
    measured_ok = False
    try:
        _run_pipeline(args, batch, jobs)
        print(_summary(batch))
        ok_keys = batch.ok_keys()
        measured_ok = all(job.key in ok_keys for job in jobs)
    finally:
        batch.close()
    if tail:
        print(tail)
    print(
        f"fix: test {'passed' if passed else 'failed'}; experiments {'ok' if measured_ok else 'not ok'}"
    )
    return 0 if passed and measured_ok else 1


def _split_tasks(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    return [part.strip() for part in raw.split(",") if part.strip()]


def make_server(
    results_dir: Path, host: str = "127.0.0.1", port: int = 8000
) -> ThreadingHTTPServer:
    """The dashboard server: every request rescans the ExperimentBatch files."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import parse_qs, urlsplit

    root = Path(results_dir)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlsplit(self.path)
            view = parsed.path.strip("/") or "overview"
            query = {k: values[0] for k, values in parse_qs(parsed.query).items()}
            page = dashboard_page(
                scan_batches(root), view, query, reports_dir=root / "reports"
            )
            body = page.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
                self.wfile.flush()
            except BrokenPipeError, ConnectionResetError:
                pass  # client gone; nothing left to deliver

        def log_message(self, format: str, *args: object) -> None:
            _ = (format, args)

    return ThreadingHTTPServer((host, port), Handler)


def _serve_report(args: argparse.Namespace) -> int:
    server = make_server(Path(args.results_dir), args.host, args.port)
    print(
        f"report: serving {args.results_dir} at "
        f"http://{args.host}:{server.server_address[1]}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


class _JobActiveError(RuntimeError):
    """A node job was posted while another is still running."""


#: Status-poll caches: a poll must stay cheap while a job runs. The uncached
#: rescan plus a fresh ``git status`` per poll wedged the ovh node during the
#: 2026-12-12 campaign (handler threads piled up past client timeouts).
_SCAN_TTL_S = 2.0
_VERSION_TTL_S = 10.0


class _NodeJobs:
    """One job at a time: child process, persisted record, artifact list."""

    def __init__(self, results_dir: Path) -> None:
        self.results_dir = Path(results_dir)
        self.jobs_dir = self.results_dir / "node-jobs"
        self._lock = threading.Lock()
        self._records: dict[str, dict[str, object]] = {}
        self._procs: dict[str, subprocess.Popen[bytes]] = {}
        self._active_id: str | None = None
        self._counter = 0
        self._scan_sig: tuple[tuple[str, int, int], ...] | None = None
        self._scan_counts: tuple[int, int] = (0, 0)
        self._scan_at = 0.0
        self._version = ""
        self._version_at = 0.0

    def _counts(self) -> tuple[int, int]:
        """Batch/result counts, rescanned at most every ``_SCAN_TTL_S`` seconds."""
        now = time.monotonic()
        if now - self._scan_at < _SCAN_TTL_S:
            return self._scan_counts
        try:
            sig = tuple(
                sorted(
                    (p.name, p.stat().st_mtime_ns, p.stat().st_size)
                    for p in self.results_dir.glob("*.sqlite3*")
                )
            )
        except OSError:
            sig = ()
        if sig == self._scan_sig:
            self._scan_at = now
            return self._scan_counts
        snapshots = scan_batches(self.results_dir)
        self._scan_sig = sig
        self._scan_counts = (
            len(snapshots),
            sum(len(s.results) for s in snapshots),
        )
        self._scan_at = now
        return self._scan_counts

    def _current_version(self) -> str:
        """The code version, recomputed at most every ``_VERSION_TTL_S`` seconds."""
        now = time.monotonic()
        if not self._version or now - self._version_at >= _VERSION_TTL_S:
            self._version = current_code_version()
            self._version_at = now
        return self._version

    def _snapshot(self) -> dict[str, float]:
        found: dict[str, float] = {}
        for pattern in ("*.sqlite3", "reports/*"):
            for path in self.results_dir.glob(pattern):
                if path.is_file():
                    found[path.relative_to(self.results_dir).as_posix()] = (
                        path.stat().st_mtime
                    )
        return found

    def _artifacts(self, before: Mapping[str, float]) -> list[str]:
        after = self._snapshot()
        return sorted(
            name
            for name, mtime in after.items()
            if name not in before or mtime > before[name]
        )

    def _write(self, record: dict[str, object]) -> None:
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        path = self.jobs_dir / f"{record['id']}.json"
        path.write_text(
            json.dumps(self._public(record), indent=2, sort_keys=True), encoding="utf-8"
        )

    def start(
        self, command: str, argv: Sequence[str], timeout_s: float | None
    ) -> dict[str, object]:
        """Start one job child; refuse while another runs."""
        if command not in _NODE_COMMANDS:
            msg = f"node jobs run {sorted(_NODE_COMMANDS)}, not {command!r}"
            raise ValueError(msg)
        full_argv = list(argv)
        if "--results-dir" not in full_argv:
            full_argv.extend(["--results-dir", str(self.results_dir)])
        with self._lock:
            if self._active_id is not None:
                msg = f"job {self._active_id} is already running"
                raise _JobActiveError(msg)
            self._counter += 1
            job_id = f"job-{_stamp()}-{self._counter}"
            before = self._snapshot()
            record: dict[str, object] = {
                "id": job_id,
                "command": command,
                "argv": full_argv,
                "status": "running",
                "returncode": None,
                "started_at": datetime.now(UTC).isoformat(),
                "finished_at": None,
                "artifacts": [],
                "log": f"node-jobs/{job_id}.log",
            }
            self._records[job_id] = record
            self._active_id = job_id
            self._write(record)
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        log_path = self.jobs_dir / f"{job_id}.log"
        with log_path.open("wb") as log:
            proc = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - argv built from the allowlisted command
                [sys.executable, "-m", "computronium.measure", command, *full_argv],
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                env=env,
                start_new_session=True,
            )
        with self._lock:
            self._procs[job_id] = proc
        cancelled = threading.Event()
        threading.Thread(
            target=self._watch,
            args=(record, proc, before, timeout_s, cancelled),
            daemon=True,
        ).start()
        record["_cancelled"] = cancelled  # type: ignore[assignment]
        return self._public(record)

    def _watch(
        self,
        record: dict[str, object],
        proc: subprocess.Popen[bytes],
        before: dict[str, float],
        timeout_s: float | None,
        cancelled: threading.Event,
    ) -> None:
        deadline = time.monotonic() + timeout_s if timeout_s else None
        timed_out = False
        while proc.poll() is None:
            if deadline is not None and time.monotonic() > deadline:
                timed_out = True
                self._kill(proc)
                break
            if cancelled.is_set():
                break
            time.sleep(0.1)
        returncode = proc.wait()
        with self._lock:
            if cancelled.is_set():
                record["status"] = "cancelled"
            elif returncode == 0:
                record["status"] = "done"
            else:
                record["status"] = "failed"
            record["returncode"] = returncode
            record["timed_out"] = timed_out
            record["finished_at"] = datetime.now(UTC).isoformat()
            record["artifacts"] = self._artifacts(before)
            self._active_id = None
            self._write(record)

    @staticmethod
    def _kill(proc: subprocess.Popen[bytes]) -> None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError, PermissionError:
            return
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)

    def cancel(self, job_id: str) -> dict[str, object] | None:
        """Kill one running job's process group; ``None`` if unknown."""
        with self._lock:
            record = self._records.get(job_id)
            proc = self._procs.get(job_id)
            event = record.get("_cancelled") if record else None
        if record is None:
            return None
        if isinstance(event, threading.Event):
            event.set()
        if proc is not None and proc.poll() is None:
            self._kill(proc)
            proc.wait(timeout=10.0)
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            with self._lock:
                if record.get("status") != "running":
                    return self._public(record)
            time.sleep(0.05)
        with self._lock:
            return self._public(record)

    def get(self, job_id: str) -> dict[str, object] | None:
        """One job's public record, if it exists."""
        with self._lock:
            record = self._records.get(job_id)
            return self._public(record) if record is not None else None

    def status(self) -> dict[str, object]:
        """Health plus every job record, newest first."""
        batches, results = self._counts()
        with self._lock:
            jobs = [self._public(r) for r in reversed(self._records.values())]
            active = self._active_id
        return {
            "status": "ok",
            "code_version": self._current_version(),
            "batches": batches,
            "results": results,
            "active_job": active,
            "jobs": jobs,
        }

    def active(self) -> str | None:
        """The running job's id, or None — an update refuses while one runs."""
        with self._lock:
            return self._active_id

    def shutdown(self) -> None:
        """Kill the active job, if any (server going down)."""
        with self._lock:
            active, proc = (
                self._active_id,
                (self._procs.get(self._active_id) if self._active_id else None),
            )
        if active and proc is not None and proc.poll() is None:
            self.cancel(active)

    @staticmethod
    def _public(record: dict[str, object]) -> dict[str, object]:
        return {k: v for k, v in record.items() if not k.startswith("_")}


def _node_token(args: argparse.Namespace) -> str | None:
    """The serve-side token: read the file, creating it when absent."""
    raw = getattr(args, "token_file", None)
    if not raw:
        return None
    path = Path(raw)
    if path.exists():
        return path.read_text(encoding="utf-8").strip() or None
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(16)
    path.write_text(token + "\n", encoding="utf-8")
    return token


def _allow_networks(
    entries: Sequence[str],
) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    """Resolve ``--allow-from`` entries to networks, or refuse to serve.

    An entry is an IP, a CIDR range, or a hostname resolved now (a server
    restart re-resolves it); an entry that resolves to nothing fails
    closed — the node does not start accepting everyone by mistake.
    """
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for raw in entries:
        entry = raw.strip()
        if not entry:
            continue
        candidates: list[str] = []
        try:
            if "/" in entry:
                networks.append(ipaddress.ip_network(entry, strict=False))
                continue
            candidates = [str(ipaddress.ip_address(entry))]
        except ValueError:
            try:
                candidates = sorted({
                    str(info[4][0])
                    for info in socket.getaddrinfo(entry, None)
                    if info[4]
                })
            except OSError:
                candidates = []
            if not candidates:
                msg = f"--allow-from {entry!r} is not an IP, CIDR range or resolvable hostname"
                raise ValueError(msg) from None
        for candidate in candidates:
            address = ipaddress.ip_address(candidate)
            prefix = 32 if address.version == 4 else 128
            networks.append(ipaddress.ip_network(f"{candidate}/{prefix}"))
    return tuple(dict.fromkeys(networks))


def _client_allowed(
    networks: Sequence[ipaddress.IPv4Network | ipaddress.IPv6Network],
    client_ip: str,
) -> bool:
    """Whether ``client_ip`` is inside any allow-from network (empty = any)."""
    if not networks:
        return True
    try:
        address = ipaddress.ip_address(client_ip)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return any(
        address.version == network.version and address in network
        for network in networks
    )


class _NodeServer(ThreadingHTTPServer):
    """The node server: refused peers are closed before any handler runs."""

    allow_networks: ClassVar[
        tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]
    ] = ()

    def process_request(
        self, request: socket.socket, client_address: tuple[str, int]
    ) -> None:
        client_ip = str(client_address[0])
        if not _client_allowed(self.allow_networks, client_ip):
            print(
                f"node: refused connection from {client_ip} (not in --allow-from)",
                file=sys.stderr,
                flush=True,
            )
            with contextlib.suppress(OSError):
                request.shutdown(socket.SHUT_RDWR)
            request.close()
            return
        super().process_request(request, client_address)


def _exec_restart() -> None:
    """Replace this process with a fresh node serve (post-update)."""
    os.execv(  # ruff: ignore[start-process-with-no-shell] - exec replaces the serve process in-place
        sys.executable,
        [sys.executable, "-m", "computronium.measure", *sys.argv[1:]],
    )


def _member_refused(member: tarfile.TarInfo) -> bool:
    """An update member is refused unless it is a plain in-tree file or dir."""
    path = Path(member.name)
    allowed = member.name in _UPDATE_FILES or path.parts[:1] == ("computronium",)
    plain = member.isfile() or member.isdir()
    traversal = path.is_absolute() or ".." in path.parts
    return not (allowed and plain) or member.issym() or member.islnk() or traversal


def _apply_code_archive(body: bytes, root: Path) -> int:
    """Extract a client tree archive over ``root``; return files written.

    Every member is validated before anything is written: only
    ``computronium/`` and the dependency files may land, never a link,
    never an absolute or parent-traversing name.
    """
    resolved = root.resolve()
    with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
        members = archive.getmembers()
        for member in members:
            if _member_refused(member):
                msg = f"refused update member {member.name!r}"
                raise ValueError(msg)
        written = 0
        for member in members:
            if not member.isfile():
                continue
            target = (resolved / member.name).resolve()
            if not target.is_relative_to(resolved):
                msg = f"refused update member {member.name!r}"
                raise ValueError(msg)
            source = archive.extractfile(member)
            if source is None:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read())
            written += 1
        return written


class _NodeHandler(BaseHTTPRequestHandler):
    """Node HTTP endpoints for one bound _NodeJobs instance."""

    jobs: ClassVar[_NodeJobs]
    root: Path
    code_root: Path
    restart: Callable[[], None]
    token: str | None
    allow_from: ClassVar[tuple[str, ...]] = ()

    def _send(self, code: int, payload: dict[str, object]) -> None:
        body = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
            self.wfile.flush()
        except BrokenPipeError, ConnectionResetError:
            pass  # client gone (poll timeout); nothing left to deliver

    def _authorized(self) -> bool:
        return self.token is None or self.headers.get("X-Node-Token") == self.token

    def _guard(self) -> bool:
        if not self._authorized():
            self._send(401, {"error": "a valid X-Node-Token is required"})
            return False
        return True

    def do_GET(self) -> None:
        if self._guard():
            self._get()

    def _get(self) -> None:
        path = urlsplit(self.path).path
        if path in {"/v1/health", "/v1/status"}:
            self._send(200, {**self.jobs.status(), "allow_from": list(self.allow_from)})
        elif path.startswith("/v1/jobs/"):
            self._one_job(path.removeprefix("/v1/jobs/"))
        elif path.startswith("/v1/artifacts/"):
            self._artifact(unquote(path.removeprefix("/v1/artifacts/")))
        else:
            self._send(404, {"error": "unknown path"})

    def _one_job(self, job_id: str) -> None:
        record = self.jobs.get(job_id)
        if record is None:
            self._send(404, {"error": "unknown job"})
        else:
            self._send(200, record)

    def _artifact(self, name: str) -> None:
        target = (self.root / name).resolve()
        if not target.is_relative_to(self.root.resolve()) or not target.is_file():
            self._send(404, {"error": "unknown artifact"})
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
            self.wfile.flush()
        except BrokenPipeError, ConnectionResetError:
            pass  # client gone (poll timeout); nothing left to deliver

    def do_POST(self) -> None:
        if not self._guard():
            return
        path = urlsplit(self.path).path
        if path == "/v1/jobs":
            self._post_job()
        elif path == "/v1/update":
            self._update()
        elif path.startswith("/v1/jobs/") and path.endswith("/cancel"):
            job_id = path.removeprefix("/v1/jobs/").removesuffix("/cancel")
            record = self.jobs.cancel(job_id)
            if record is None:
                self._send(404, {"error": "unknown job"})
            else:
                self._send(200, record)
        else:
            self._send(404, {"error": "unknown path"})

    def _post_job(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
            command = str(payload["command"])
            argv = [str(a) for a in payload.get("argv", [])]
            timeout_s = payload.get("timeout_s")
            record = self.jobs.start(
                command, argv, float(timeout_s) if timeout_s else None
            )
        except _JobActiveError as exc:
            self._send(409, {"error": str(exc)})
        except (KeyError, TypeError, ValueError) as exc:
            self._send(400, {"error": str(exc)})
        else:
            self._send(202, record)

    def _update(self) -> None:
        active = self.jobs.active()
        if active is not None:
            self._send(409, {"error": f"job {active} is running; update refused"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 < length <= _UPDATE_MAX_BYTES:
            self._send(413, {"error": "update archive empty or over the size cap"})
            return
        body = self.rfile.read(length)
        try:
            written = _apply_code_archive(body, self.code_root)
        except (OSError, EOFError, tarfile.TarError, ValueError, zlib.error) as exc:
            self._send(400, {"error": str(exc)})
            return
        self._send(
            200,
            {
                "updated": True,
                "files": written,
                "code_version": current_code_version(self.code_root),
                "restarting": True,
            },
        )
        self.restart()

    def log_message(self, format: str, *args: object) -> None:
        _ = (format, args)


def make_node_server(
    results_dir: Path,
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    token: str | None = None,
    allow_from: Sequence[str] = (),
    code_root: Path | None = None,
    restart: Callable[[], None] | None = None,
) -> ThreadingHTTPServer:
    """The node HTTP server: health/status, jobs, cancel, artifacts.

    ``allow_from`` entries (IPs, CIDR ranges, hostnames) restrict which
    clients may connect at all — checked at accept time, before the token
    — so a tokenless node can still refuse every unlisted peer.
    """
    root = Path(results_dir)
    jobs = _NodeJobs(root)
    allowed = tuple(allow_from)
    handler = type(
        "BoundNodeHandler",
        (_NodeHandler,),
        {
            "jobs": jobs,
            "root": root,
            "code_root": Path(code_root) if code_root is not None else Path.cwd(),
            "restart": staticmethod(restart or _exec_restart),
            "token": token,
            "allow_from": allowed,
        },
    )
    server_class = type(
        "BoundNodeServer", (_NodeServer,), {"allow_networks": _allow_networks(allowed)}
    )
    server = server_class((host, port), handler)
    server.node_jobs = jobs  # type: ignore[attr-defined]
    return server


def _serve_node(args: argparse.Namespace) -> int:
    allowed = tuple(getattr(args, "allow_from", None) or ())
    server = make_node_server(
        Path(args.results_dir),
        args.host,
        args.port,
        token=_node_token(args),
        allow_from=allowed,
    )
    restriction = f" (allow-from: {', '.join(allowed)})" if allowed else ""
    print(
        f"node: serving {args.results_dir} at "
        f"http://{args.host}:{server.server_address[1]}{restriction}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.node_jobs.shutdown()  # type: ignore[attr-defined]
        server.server_close()
    return 0


def _node_request(
    base: str,
    token: str | None,
    method: str,
    path: str,
    payload: dict[str, object] | None = None,
    raw: bytes | None = None,
) -> tuple[int, dict[str, object]]:
    """One HTTP call to a node; returns (status, JSON body)."""
    data = (
        raw
        if raw is not None
        else (json.dumps(payload).encode() if payload is not None else None)
    )
    request = urllib.request.Request(base.rstrip("/") + path, data=data, method=method)  # ruff: ignore[suspicious-url-open-usage] - base is the operator's node
    request.add_header(
        "Content-Type", "application/gzip" if raw is not None else "application/json"
    )
    if token:
        request.add_header("X-Node-Token", token)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # ruff: ignore[suspicious-url-open-usage] - blocking call to the operator's node
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read() or b"{}")
        return exc.code, body if isinstance(body, dict) else {"error": str(body)}
    except (
        urllib.error.URLError,
        http.client.RemoteDisconnected,
        ConnectionError,
    ) as exc:
        return 0, {"error": f"node unreachable at {base}: {exc}"}


def _committed_tree_archive() -> bytes:
    """The committed tree an update carries: code plus dependency files."""
    git = shutil.which("git")
    if git is None:
        msg = "git archive failed: git not on PATH"
        raise RuntimeError(msg)
    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv, operator's own tree
        [
            git,
            "archive",
            "HEAD",
            "computronium",
            "pyproject.toml",
            "uv.lock",
        ],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.decode(errors="replace").strip()
        msg = f"git archive failed: {detail}"
        raise RuntimeError(msg)
    return gzip.compress(result.stdout)


def _run_node_update(base: str, token_value: str | None) -> int:
    """Push the committed tree; wait for the restarted node to answer."""
    _, before = _node_request(base, token_value, "GET", "/v1/status")
    try:
        body = _committed_tree_archive()
    except RuntimeError as exc:
        print(f"node call update: {exc}", file=sys.stderr)
        return 2
    code, payload = _node_request(base, token_value, "POST", "/v1/update", raw=body)
    print(json.dumps(payload, indent=2, sort_keys=True))
    if code != 200:
        return 2
    print(
        f"node call update: code version "
        f"{str(before.get('code_version', '?'))[:16]} -> "
        f"{str(payload.get('code_version', '?'))[:16]}; waiting for restart",
        file=sys.stderr,
    )
    deadline = time.monotonic() + 120.0
    status: dict[str, object] = {}
    while time.monotonic() < deadline:
        code, status = _node_request(base, token_value, "GET", "/v1/status")
        if code == 200:
            break
        time.sleep(1.0)
    print(json.dumps(status, indent=2, sort_keys=True))
    return 0 if code == 200 else 1


def _run_node_jobs(
    bases: list[str],
    token_value: str | None,
    command: str | None,
    argv: list[str],
    wait_timeout: float,
) -> tuple[int, list[dict[str, object]]]:
    """Post one job per node and poll them all to a finish.

    Returns (exit code, one record per node, annotated with its node):
    2 when a node refuses the submission, 0 when every job is done
    with returncode 0, else 1.
    """
    # Keyed by node, not job id: two nodes mint job ids from a stamp
    # plus a counter, so ids collide across nodes within one second.
    pending: dict[str, str] = {}
    records: dict[str, dict[str, object]] = {}
    refused = False
    for base in bases:
        code, record = _node_request(
            base, token_value, "POST", "/v1/jobs", {"command": command, "argv": argv}
        )
        if code != 202:
            refused = True
            records[base] = {
                "node": base,
                "status": "refused",
                "error": record.get("error", code),
            }
            continue
        pending[base] = str(record["id"])
    deadline = time.monotonic() + wait_timeout
    while pending and time.monotonic() < deadline:
        for base, job_id in list(pending.items()):
            code, record = _node_request(base, token_value, "GET", f"/v1/jobs/{job_id}")
            if code == 200 and record.get("status") != "running":
                records[base] = {"node": base, **record}
                del pending[base]
        if pending:
            time.sleep(0.5)
    for base, job_id in pending.items():
        records[base] = {"node": base, "id": job_id, "status": "running"}
    ordered = [records[base] for base in bases]
    if refused:
        return 2, ordered
    done = all(
        record.get("status") == "done" and record.get("returncode") == 0
        for record in ordered
    )
    return (0 if done else 1), ordered


def _run_node_call(args: argparse.Namespace) -> int:
    bases = [f"http://{args.host}:{args.port}"] + [
        f"http://{host}:{port}" for host, port in args.also or []
    ]
    token_value = (
        Path(args.token_file).read_text(encoding="utf-8").strip()
        if args.token_file and Path(args.token_file).exists()
        else None
    )
    if args.request == "status":
        results = []
        all_ok = True
        for base in bases:
            code, payload = _node_request(base, token_value, "GET", "/v1/status")
            all_ok = all_ok and code == 200
            results.append({"node": base, **payload} if len(bases) > 1 else payload)
        print(
            json.dumps(
                results[0] if len(bases) == 1 else results, indent=2, sort_keys=True
            )
        )
        return 0 if all_ok else 1
    if args.request == "update":
        codes = [_run_node_update(base, token_value) for base in bases]
        return 0 if all(code == 0 for code in codes) else 2 if 2 in codes else 1
    code, records = _run_node_jobs(
        bases,
        token_value,
        args.job_command,
        list(args.job_argv),
        float(args.wait_timeout),
    )
    if len(bases) == 1 and code == 2:
        print(f"node call: {records[0].get('error', code)}", file=sys.stderr)
        return 2
    print(
        json.dumps(records[0] if len(bases) == 1 else records, indent=2, sort_keys=True)
    )
    return code


def _run_node(args: argparse.Namespace) -> int:
    if args.node_action == "serve":
        return _serve_node(args)
    return _run_node_call(args)


def _emit_report(text: str, out: str | None) -> None:
    """Write the rendered report to a file, or to stdout."""
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8")
        return
    print(text, end="" if text.endswith("\n") else "\n")


def _report_text(
    args: argparse.Namespace, report: dict[str, object], *, gate_mode: bool
) -> str:
    """The report in the requested format."""
    if args.format == "json":
        return json.dumps(report, indent=2, sort_keys=True, default=str) + "\n"
    if args.format == "html":
        return render_report_html(report)
    return render_gate_md(report) if gate_mode else render_report_md(report)


def _run_gate_report(
    args: argparse.Namespace, snapshots: list[BatchSnapshot], tasks: list[str]
) -> int:
    """The fast gate path: gate blocks only, exit code from the named gate."""
    if args.gate == "digital" and not args.version:
        print("report: --gate digital needs --version", file=sys.stderr)
        return 2
    plan = _load_plan(Path(args.plan)) if args.gate == "plan" else None
    report = gate_report(
        snapshots,
        tasks=tasks,
        version=args.version,
        plan=plan,
        coverage=args.gate == "coverage",
    )
    _emit_report(_report_text(args, report, gate_mode=True), args.out)
    if args.gate == "plan":
        block = cast("dict[str, object]", report["plan"])
        return 0 if block.get("passed") else 1
    if args.gate == "coverage":
        coverage = cast("dict[str, object]", report["coverage"])
        gate = cast("dict[str, object]", coverage["gate"])
        return 0 if gate.get("passed") else 1
    digital = cast("dict[str, object]", report["digital"])
    return 0 if digital.get("passed") else 1


def _load_plan(path: Path) -> dict[str, object]:
    """A declared cell plan from its JSON file."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"cannot read cell plan {path}: {exc}"
        raise ValueError(msg) from exc
    if not isinstance(data, dict):
        msg = f"{path} must hold a JSON object with a cells list"
        raise TypeError(msg)
    return data


def _run_capabilities(args: argparse.Namespace) -> int:
    data = capabilities(Path(args.results_dir), tasks=_split_tasks(args.tasks))
    text = (
        json.dumps(data, indent=2, sort_keys=True, default=str) + "\n"
        if args.format == "json"
        else render_capabilities(data)
    )
    _emit_report(text, args.out)
    return 0


def _run_report(args: argparse.Namespace) -> int:
    if args.serve:
        return _serve_report(args)
    target = Path(args.batch) if args.batch else Path(args.results_dir)
    snapshots = scan_batches(target)
    tasks = _split_tasks(args.tasks)
    if tasks is None and args.gate in {"coverage", "digital", "plan"}:
        from computronium.experiment.registry.task_registry import get_task_registry

        tasks = list(get_task_registry().task_ids())
    if args.gate in {"coverage", "digital", "plan"}:
        return _run_gate_report(args, snapshots, tasks or [])
    compare_pair_hashes: tuple[str, str] | None = None
    if args.compare:
        pair = [_load_systems(Path(p))[0][0].cell_key() for p in args.compare]
        compare_pair_hashes = (pair[0], pair[1])
    report = build_report(
        snapshots,
        tasks=tasks,
        compare=compare_pair_hashes,
        version=args.version,
    )
    _emit_report(_report_text(args, report, gate_mode=False), args.out)
    if args.gate == "decision":
        claims = cast("list[dict[str, object]]", report["claims"])
        return 0 if any(bool(claim.get("decided")) for claim in claims) else 1
    return 0


def _run_search(args: argparse.Namespace) -> int:
    from computronium.measure.search import SearchSpec, run_search

    _check_task(args.task)
    results_dir = Path(args.results_dir)
    spec = SearchSpec(
        task=args.task,
        trials=args.trials,
        choices=args.choices,
        numeric_settings=args.numeric_settings,
        eta=args.eta,
        epochs=args.epochs,
        fidelity=args.fidelity,
        batch_limit=args.batch_limit,
        batch_size=args.batch_size,
        param_budget=args.param_budget,
        workers=args.workers,
        device=args.device,
        seed=args.seed,
        question=args.question,
        batch_id=args.batch,
    )
    outcome = run_search(results_dir, spec, timeout_for=_timeout_for(args, results_dir))
    print(
        f"{outcome.path}: {outcome.written} new row(s), spent {outcome.spent}; "
        f"draws {outcome.draws}, refused {outcome.refused_draws}"
    )
    for reason, count in sorted(
        outcome.refusal_reasons.items(), key=lambda item: -item[1]
    )[:3]:
        print(f"search: refused {count}× {reason}")
    if outcome.best is not None:
        print(
            f"search: best {outcome.best['metric']}={outcome.best['value']} "
            f"(trial {outcome.best['trial']})"
        )
    print(f"search: stopped: {outcome.stopped}")
    return 0


def _run_loop(args: argparse.Namespace) -> int:
    results_dir = Path(args.results_dir)
    outcome = run_loop(
        results_dir=results_dir,
        budget_results=args.results or 24,
        tasks=_split_tasks(args.tasks),
        up_to=args.up_to,
        workers=args.workers,
        device=args.device,
        timeout_for=_timeout_for(args, results_dir),
    )
    for passed in outcome.passes:
        stop = f" stop={passed.stop_reason}" if passed.stage == "confirm" else ""
        print(
            f"loop pass {passed.index} ({passed.stage}): {passed.batch_id} "
            f"written={passed.written} ok={passed.ok} "
            f"refused={passed.refused} spend={passed.spend}{stop}"
        )
    print(f"loop: spent {outcome.spent}; stopped: {outcome.stopped}")
    print(f"loop: reports in {results_dir / 'reports'}")
    passed_gate = bool(outcome.gate.get("passed"))
    print(f"loop: coverage gate {'PASS' if passed_gate else 'FAIL'}")
    if args.gate == "coverage" and not passed_gate:
        return 1
    return 0


def _run_doctor(args: argparse.Namespace) -> int:
    results_dir = Path(args.results_dir)
    failures = doctor_failures(results_dir)
    from computronium.measure.batch import code_version_details

    version = code_version_details()
    print(
        f"doctor: code version {str(version['version'])[:16]} (commit {version['commit']})"
    )
    print(f"doctor: device {version['device']}; libraries {version['libraries']}")
    print(f"doctor: current code version {current_code_version()[:16]}")
    for failure in failures:
        print(f"doctor: REFUSED: {failure}", file=sys.stderr)
    if failures:
        return 1
    print("doctor: ready")
    return 0


def _host_port(spec: str) -> tuple[str, int]:
    host, sep, port = spec.rpartition(":")
    if not sep or not host or not port.isdigit():
        msg = f"expected HOST:PORT, got {spec!r}"
        raise argparse.ArgumentTypeError(msg)
    return host, int(port)


def _add_node_parser(sub: argparse._SubParsersAction) -> None:
    node = sub.add_parser("node", help=COMMAND_HELP["node"])
    actions = node.add_subparsers(dest="node_action", required=True)
    serve = actions.add_parser("serve", help="serve jobs on this machine")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--results-dir", default="results/exp")
    serve.add_argument("--token-file", default=None)
    serve.add_argument(
        "--allow-from",
        "--auth-host",
        dest="allow_from",
        action="append",
        default=None,
        metavar="CLIENT",
        help="only accept connections from CLIENT (IP, CIDR range or hostname; "
        "repeatable; default: any). Checked before the token, so it "
        "restricts a tokenless node too. --auth-host is an alias",
    )
    call = actions.add_parser("call", help="direct a node")
    call.add_argument("--host", default="127.0.0.1")
    call.add_argument("--port", type=int, default=8000)
    call.add_argument(
        "--also",
        action="append",
        type=_host_port,
        default=None,
        metavar="HOST:PORT",
        help="also direct this request at the node on HOST:PORT "
        "(repeatable); a run posts one job per node and polls them all",
    )
    call.add_argument("--token-file", default=None)
    call.add_argument("--wait-timeout", type=float, default=3600.0)
    call.add_argument("request", choices=["status", "run", "update"])
    call.add_argument("job_command", nargs="?", default=None)
    call.add_argument("job_argv", nargs=argparse.REMAINDER)


def _add_report_parser(sub: argparse._SubParsersAction) -> None:
    report = sub.add_parser("report", help=COMMAND_HELP["report"])
    report.add_argument(
        "--batch", default=None, help="one ExperimentBatch file or a directory"
    )
    report.add_argument("--results-dir", default="results/exp")
    report.add_argument("--format", choices=["md", "json", "html"], default="md")
    report.add_argument("--out", default=None)
    report.add_argument(
        "--tasks", default=None, help="comma list; default: measured tasks"
    )
    report.add_argument(
        "--gate",
        choices=["coverage", "digital", "plan", "decision"],
        default=None,
        help="coverage: does the census cover the grid; digital: does every "
        "active digital primitive have legal evidence at --version; plan: does "
        "every declared cell carry one legal ok seed; decision: "
        "is the confirm batch's interval decided (exit 0 when it is, 1 while not)",
    )
    report.add_argument(
        "--plan",
        default="results/plan/todo158_cell_plan.json",
        help="cell plan JSON the plan gate asks about",
    )
    report.add_argument(
        "--version",
        default=None,
        help="frozen code version the digital gate asks about",
    )
    report.add_argument(
        "--compare",
        nargs=2,
        metavar=("SYSTEM_A", "SYSTEM_B"),
        default=None,
        help="two system JSON files; descriptive comparison in Progress",
    )
    report.add_argument("--serve", action="store_true", help="serve the dashboard live")
    report.add_argument("--host", default="127.0.0.1")
    report.add_argument("--port", type=int, default=8000)


def _add_search_parser(sub: argparse._SubParsersAction) -> None:
    search = sub.add_parser("search", help=COMMAND_HELP["search"])
    search.add_argument("--task", required=True)
    search.add_argument("--trials", type=int, default=32, help="results budget")
    search.add_argument(
        "--choices", default=None, help="all, or comma list of axes to vary"
    )
    search.add_argument(
        "--numeric-settings", default=None, help="all, or comma list of setting names"
    )
    search.add_argument("--eta", type=int, default=2)
    search.add_argument("--epochs", type=int, default=1)
    search.add_argument("--fidelity", default="L1", choices=["L0", "L1", "L2"])
    search.add_argument("--batch-limit", type=int, default=0)
    search.add_argument("--batch-size", type=int, default=32)
    search.add_argument("--param-budget", type=int, default=50_000)
    search.add_argument("--workers", type=int, default=1)
    search.add_argument("--device", default="auto")
    search.add_argument("--seed", type=int, default=0)
    search.add_argument("--timeout-s", type=float, default=None)
    search.add_argument("--results-dir", default="results/exp")
    search.add_argument("--question", default=None)
    search.add_argument(
        "--batch", default=None, help="search ExperimentBatch id (resumes)"
    )


def _add_loop_parser(sub: argparse._SubParsersAction) -> None:
    loop = sub.add_parser("loop", help=COMMAND_HELP["loop"])
    loop.add_argument(
        "--results", type=int, default=None, help="result budget for this run"
    )
    loop.add_argument(
        "--up-to", choices=["explore", "search", "confirm"], default="explore"
    )
    loop.add_argument("--gate", choices=["coverage"], default=None)
    loop.add_argument(
        "--tasks", default=None, help="comma list; default: every registered task"
    )
    loop.add_argument("--workers", type=int, default=1)
    loop.add_argument("--device", default="auto")
    loop.add_argument("--timeout-s", type=float, default=None)
    loop.add_argument("--results-dir", default="results/exp")


def _add_capabilities_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("capabilities", help=COMMAND_HELP["capabilities"])
    parser.add_argument("--results-dir", default="results/exp")
    parser.add_argument(
        "--tasks", default=None, help="comma list; default: every registered task"
    )
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--out", default=None)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="comp", description="measure: ExperimentBatches of experiments"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def _common(p: argparse.ArgumentParser, *, task_required: bool = False) -> None:
        p.add_argument("--task", default=None, required=task_required)
        p.add_argument("--seeds", type=int, default=1)
        p.add_argument("--epochs", type=int, default=1)
        p.add_argument("--fidelity", default="L1", choices=["L0", "L1", "L2"])
        p.add_argument("--device", default="auto")
        p.add_argument(
            "--backend",
            default="auto",
            choices=["auto", "reference", "kernel", "triton"],
            help="execution rung: auto (parity-gated promoted kernel), "
            "reference (never attach), kernel/triton (name the rung)",
        )
        p.add_argument("--batch-limit", type=int, default=0)
        p.add_argument("--batch-size", type=int, default=32)
        p.add_argument("--param-budget", type=int, default=50_000)
        p.add_argument("--workers", type=int, default=1)
        p.add_argument("--threads", type=int, default=1)
        p.add_argument("--timeout-s", type=float, default=None)
        p.add_argument("--results-dir", default="results/exp")
        p.add_argument("--question", default=None)
        p.add_argument("--proposed-by", default="measure")
        p.add_argument(
            "--continual-tasks",
            type=int,
            default=0,
            help="Number of continual tasks for segmented training (Schedule.continual_tasks)",
        )

    measure = sub.add_parser("measure", help=COMMAND_HELP["measure"])
    _common(measure, task_required=True)
    group = measure.add_mutually_exclusive_group()
    group.add_argument("--systems", type=Path, default=None)
    group.add_argument("--one-axis", action="store_true")
    group.add_argument("--every-option", action="store_true")
    group.add_argument("--three-points", metavar="AXIS", default=None)
    measure.add_argument("--kind", choices=["explore", "confirm"], default="explore")
    measure.add_argument(
        "--no-reference",
        action="store_true",
        help="measure exactly the listed systems; do not insert the task reference",
    )
    measure.add_argument(
        "--remeasure",
        action="store_true",
        help="run even when an ok row for the same cell is already stored",
    )
    measure.add_argument(
        "--confirm-seeds",
        default=None,
        help="'1,2,3;10,11,12'; default: two fresh lists scanned from earlier batches",
    )
    measure.add_argument("--margin", type=float, default=None)
    measure.add_argument("--alpha", type=float, default=0.05)
    measure.add_argument("--tuning-factor", type=float, default=1.0)
    measure.add_argument(
        "--tuning-results",
        default="0",
        help="results each compared system was tuned with: one number, or a"
        " comma list per system (0 = never tuned)",
    )
    measure.add_argument(
        "--batch", default=None, help="ExperimentBatch id (resumes if present)"
    )

    fix = sub.add_parser("fix", help=COMMAND_HELP["fix"])
    _common(fix)
    fix.add_argument("--test", required=True)
    fix.add_argument("--systems", type=Path, required=True)
    fix.add_argument("--batch", default=None)

    _add_report_parser(sub)
    _add_capabilities_parser(sub)
    doctor = sub.add_parser("doctor", help=COMMAND_HELP["doctor"])
    doctor.add_argument("--results-dir", default="results/exp")

    _add_search_parser(sub)
    _add_loop_parser(sub)
    _add_node_parser(sub)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for ``comp`` (round 6) and ``python -m computronium.measure``."""
    args = _parser().parse_args(argv)
    handlers = {
        "measure": _run_measure,
        "fix": _run_fix,
        "report": _run_report,
        "capabilities": _run_capabilities,
        "doctor": _run_doctor,
        "loop": _run_loop,
        "search": _run_search,
        "node": _run_node,
    }
    handler = handlers.get(args.command)
    if handler is None:
        return 2
    try:
        return handler(args)
    except (
        CodeVersionError,
        FileExistsError,
        FileNotFoundError,
        SecondSupervisorError,
        TypeError,
        ValueError,
    ) as exc:
        print(f"{args.command}: {exc}", file=sys.stderr)
        return 2
