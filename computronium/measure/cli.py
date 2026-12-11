"""Commands: measure, report, fix, doctor — and the rounds still to come.

``measure`` is the only command that runs declared systems. ``report``
never writes results. ``fix`` runs the named test (its path and outcome
land in the new ExperimentBatch's header, pass or fail) plus the given
systems, and exits 0 only when both pass. ``doctor`` spends nothing.
"""

from __future__ import annotations

import argparse
import json
import subprocess  # ruff: ignore[suspicious-subprocess-import] - fix runs the named test
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import Coordinate, Schedule
from computronium.measure.batch import (
    CodeVersionError,
    ExperimentBatch,
    Result,
    current_code_version,
    scan_batches,
)
from computronium.measure.claims import freeze_confirm, fresh_seed_lists
from computronium.measure.loop import (
    SecondSupervisorError,
    doctor_failures,
    run_loop,
)
from computronium.measure.report import (
    build_report,
    dashboard_page,
    render_report_html,
    render_report_md,
)
from computronium.measure.runner import Job, execute_jobs

if TYPE_CHECKING:
    from collections.abc import Sequence
    from http.server import ThreadingHTTPServer

__all__ = ["main", "make_server"]

#: Commands whose round has not landed yet (TODO135 round 5).
_PENDING: dict[str, int] = {"node": 5}
_FALLBACK_TIMEOUT_S = 600.0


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
        return 2.0 * measured if measured else _FALLBACK_TIMEOUT_S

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
            tuning_results=[int(getattr(args, "tuning_results", 0))] * len(systems),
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


def _run_measure(args: argparse.Namespace) -> int:
    from computronium.measure.systems import (
        dedup,
        every_option_systems,
        one_axis_systems,
        reference_system,
    )

    _check_task(args.task)
    reference = reference_system(args.task, device=args.device)
    if args.three_points:
        from computronium.measure.systems import three_point_systems

        systems = three_point_systems(
            args.task, args.three_points, reference, device=args.device
        )
    elif args.systems is not None:
        loaded = _load_systems(args.systems)
        systems: list[Coordinate] = []
        for coordinate, task in loaded:
            if task is not None and task != args.task:
                msg = f"{args.systems} names task {task!r}, not {args.task!r}"
                raise ValueError(msg)
            systems.append(coordinate)
        if all(s.cell_key() != reference.cell_key() for s in systems):
            systems.insert(0, reference)
    elif args.one_axis:
        systems = one_axis_systems(
            args.task, reference, legal_only=True, device=args.device
        )
    elif args.every_option:
        systems = every_option_systems(args.task, reference, device=args.device)
    else:
        systems = [reference]
    systems = dedup(systems)
    confirm_lists: list[list[int]] | None = None
    if args.kind == "confirm":
        systems, confirm_lists = _confirm_ordering(args, systems, reference)
    paired = [(system, args.task) for system in systems]
    seeds, header = _seeds_and_header(
        args, args.kind, paired, confirm_seed_lists=confirm_lists
    )
    jobs = _jobs_for(args, paired, seeds)
    header["max_results"] = len(jobs)
    results_dir = Path(args.results_dir)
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
            self.wfile.write(body)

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


def _run_report(args: argparse.Namespace) -> int:
    if args.serve:
        return _serve_report(args)
    target = Path(args.batch) if args.batch else Path(args.results_dir)
    snapshots = scan_batches(target)
    tasks = _split_tasks(args.tasks)
    gate_mode = args.gate == "coverage"
    if gate_mode and tasks is None:
        from computronium.experiment.registry.task_registry import get_task_registry

        tasks = list(get_task_registry().task_ids())
    compare_pair_hashes: tuple[str, str] | None = None
    if args.compare:
        pair = [_load_systems(Path(p))[0][0].cell_key() for p in args.compare]
        compare_pair_hashes = (pair[0], pair[1])
    report = build_report(snapshots, tasks=tasks, compare=compare_pair_hashes)
    if args.format == "json":
        text = json.dumps(report, indent=2, sort_keys=True, default=str) + "\n"
    elif args.format == "html":
        text = render_report_html(report)
    else:
        text = render_report_md(report)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        print(text, end="" if text.endswith("\n") else "\n")
    if gate_mode:
        gate = report["coverage"]["gate"]  # type: ignore[index]
        return 0 if gate.get("passed") else 1  # type: ignore[attr-defined]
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
    print(f"{outcome.path}: {outcome.written} new row(s), spent {outcome.spent}")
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
        print(
            f"loop pass {passed.index} ({passed.stage}): {passed.batch_id} "
            f"written={passed.written} ok={passed.ok} "
            f"refused={passed.refused} spend={passed.spend}"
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


def _pending(name: str) -> int:
    print(f"{name}: lands in TODO135 round {_PENDING[name]}", file=sys.stderr)
    return 2


def _add_report_parser(sub: argparse._SubParsersAction) -> None:
    report = sub.add_parser(
        "report", help="the report over ExperimentBatch files; writes no results"
    )
    report.add_argument(
        "--batch", default=None, help="one ExperimentBatch file or a directory"
    )
    report.add_argument("--results-dir", default="results/exp")
    report.add_argument("--format", choices=["md", "json", "html"], default="md")
    report.add_argument("--out", default=None)
    report.add_argument(
        "--tasks", default=None, help="comma list; default: measured tasks"
    )
    report.add_argument("--gate", choices=["coverage"], default=None)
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
    search = sub.add_parser(
        "search", help="full-space search into a search ExperimentBatch"
    )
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
    loop = sub.add_parser("loop", help="the continuous loop, explore stages")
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
        p.add_argument("--batch-limit", type=int, default=0)
        p.add_argument("--batch-size", type=int, default=32)
        p.add_argument("--param-budget", type=int, default=50_000)
        p.add_argument("--workers", type=int, default=1)
        p.add_argument("--threads", type=int, default=1)
        p.add_argument("--timeout-s", type=float, default=None)
        p.add_argument("--results-dir", default="results/exp")
        p.add_argument("--question", default=None)
        p.add_argument("--proposed-by", default="measure")

    measure = sub.add_parser(
        "measure", help="run declared systems into an ExperimentBatch"
    )
    _common(measure, task_required=True)
    group = measure.add_mutually_exclusive_group()
    group.add_argument("--systems", type=Path, default=None)
    group.add_argument("--one-axis", action="store_true")
    group.add_argument("--every-option", action="store_true")
    group.add_argument("--three-points", metavar="AXIS", default=None)
    measure.add_argument("--kind", choices=["explore", "confirm"], default="explore")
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
        type=int,
        default=0,
        help="results each compared system was tuned with (0 = never tuned)",
    )
    measure.add_argument(
        "--batch", default=None, help="ExperimentBatch id (resumes if present)"
    )

    fix = sub.add_parser(
        "fix", help="run a test plus probe systems into a new ExperimentBatch"
    )
    _common(fix)
    fix.add_argument("--test", required=True)
    fix.add_argument("--systems", type=Path, required=True)
    fix.add_argument("--batch", default=None)

    _add_report_parser(sub)
    doctor = sub.add_parser(
        "doctor", help="spend nothing: environment, code version, writable store"
    )
    doctor.add_argument("--results-dir", default="results/exp")

    _add_search_parser(sub)
    _add_loop_parser(sub)
    node = sub.add_parser("node", help="jobs over HTTP (TODO135 round 5)")
    node.add_argument("action", nargs="?", default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for ``comp`` (round 6) and ``python -m computronium.measure``."""
    args = _parser().parse_args(argv)
    handlers = {
        "measure": _run_measure,
        "fix": _run_fix,
        "report": _run_report,
        "doctor": _run_doctor,
        "loop": _run_loop,
        "search": _run_search,
    }
    handler = handlers.get(args.command)
    if handler is None:
        return _pending(args.command) if args.command in _PENDING else 2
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
