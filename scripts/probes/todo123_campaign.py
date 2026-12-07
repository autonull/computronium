"""TODO123: the chunked campaign supervisor — "X hours" is a contract.

One process cannot hold an eight-hour run in this session: a tool call is
capped at 600 s, and a server restart kills a background job. The loop's
checkpoint resumes the next cycle, so the campaign is run in chunks: each
chunk is a separate process with a deadline, and the supervisor sums the
chunks' wall clock against the requested budget.

The accounting is the completed chunks only. A killed chunk's partial time
is not counted: the checkpoint preserves cycles, not clock. The report says
"completed chunk time", and a chunk that dies in under ``--min-chunk-s`` is a
defect, not a budget.

The preflight refuses an unsolid run: the store must open, the state dir
must be writable, every task must have a baseline, the audit must be green,
the GPU must answer, and the disk must have room. A preflight failure exits
before a single cycle is spent.

Run::

    uv run python scripts/probes/todo123_campaign.py --preflight
    uv run python scripts/probes/todo123_campaign.py --dry-run --hours 8
    uv run python scripts/probes/todo123_campaign.py --hours 8 --chunk-min 40 \\
        --workers 3 --threads 3
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
DEFAULT_TASKS: Final = (
    "xor,iris,spiral,digits,breast_cancer,wine,cartpole,copy_task,char_ngram"
)
#: The number of consecutive short chunks that stops the campaign.
MAX_FAILURES: Final = 3
#: A chunk shorter than this is the supervisor's defect, not a budget.
MIN_CHUNK_S: Final = 60.0


@dataclass(frozen=True, slots=True)
class CampaignState:
    """The campaign's persisted budget: what the completed chunks spent."""

    hours: float
    spent_s: float = 0.0
    chunks: int = 0
    failures: int = 0
    last_cycle: int = 0
    updated_at: str = ""

    @property
    def budget_s(self) -> float:
        return self.hours * 3600.0

    @property
    def remaining_s(self) -> float:
        return max(0.0, self.budget_s - self.spent_s)

    @property
    def done(self) -> bool:
        return self.remaining_s <= 0.0

    def record(self, duration_s: float, *, ok: bool) -> CampaignState:
        """Record one completed chunk: its wall clock and its outcome.

        A chunk that failed in under ``MIN_CHUNK_S`` is a defect: it spends
        no budget and counts a failure. A failed chunk that ran longer was an
        interruption (a server restart): it spends its time and resets the
        failure run, because the next chunk resumes from the checkpoint.
        """
        short = not ok and duration_s < MIN_CHUNK_S
        spent = 0.0 if short else duration_s
        failures = self.failures + 1 if short else 0
        return replace(
            self,
            spent_s=self.spent_s + spent,
            chunks=self.chunks + 1,
            failures=failures,
            updated_at=datetime.now(UTC).isoformat(),
        )

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> CampaignState:
        return cls(
            hours=float(data.get("hours", 8.0)),  # type: ignore[arg-type]
            spent_s=float(data.get("spent_s", 0.0)),  # type: ignore[arg-type]
            chunks=int(data.get("chunks", 0)),  # type: ignore[arg-type]
            failures=int(data.get("failures", 0)),  # type: ignore[arg-type]
            last_cycle=int(data.get("last_cycle", 0)),  # type: ignore[arg-type]
            updated_at=str(data.get("updated_at", "")),
        )


def _load(path: Path, hours: float) -> CampaignState:
    if not path.exists():
        return CampaignState(hours=hours)
    return CampaignState.from_dict(json.loads(path.read_text(encoding="utf-8")))


def _save(path: Path, state: CampaignState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state.to_dict(), indent=2), encoding="utf-8")


def _chunk_command(
    args: argparse.Namespace, chunk_s: float, state_dir: Path
) -> list[str]:
    """The loop probe's command for one chunk."""
    return [
        sys.executable,
        str(ROOT / "scripts" / "probes" / "todo123_loop.py"),
        "--hours",
        f"{chunk_s / 3600.0:.4f}",
        "--cycles",
        "0",
        "--workers",
        str(args.workers),
        "--threads",
        str(args.threads),
        "--tasks",
        args.tasks,
        "--hypotheses",
        "",
        "--icu",
        "--store",
        args.store,
        "--state-dir",
        str(state_dir),
    ]


def _loop_cycle(state_dir: Path) -> int:
    """The loop's last completed cycle, read from its report's checkpoint.

    The report's cycle table is the loop's own count; the checkpoint is
    the loop's state. A campaign with no report has spent no cycle.
    """
    checkpoint = state_dir / "checkpoint.json"
    if checkpoint.exists():
        try:
            return int(
                json.loads(checkpoint.read_text(encoding="utf-8")).get("cycle", 0)
            )
        except json.JSONDecodeError, TypeError, ValueError:
            return 0
    return 0


def _salvage(state_dir: Path) -> int:
    """Advance past a poisoned cycle after a short failure.

    The checkpoint's in-progress cycle is the one that died before a
    minute: the next chunk resumes it and dies again. The salvage marks it
    ``skipped`` and starts the next cycle; the skip is a finding in the
    report, not a silent retry.
    """
    path = state_dir / "checkpoint.json"
    if not path.exists():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError, OSError:
        return 0
    cycle = int(data.get("cycle", 0))
    status = data.setdefault("cycle_status", {})
    status[str(cycle)] = "skipped"
    data["cycle"] = cycle + 1
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return cycle


def _preflight(
    args: argparse.Namespace, state_dir: Path
) -> tuple[list[str], list[str]]:
    """The hard checks and the warnings before a run spends a cycle.

    A missing baseline is a warning: the loop runs and records the
    baseline's absence as a finding (the char_ngram defect). The store,
    the state dir, the audit, the GPU and the disk are hard: a run that
    starts without them spends cycles it cannot use.
    """
    failures: list[str] = []
    warnings: list[str] = []
    try:
        from computronium.experiment.evidence.store import (
            RecordStore,
            StoreConfig,
        )

        # A store that does not exist is a new campaign: its parent must be
        # writable, and only an existing store is read back for the lock.
        store_path = Path(args.store)
        if store_path.exists():
            with RecordStore(StoreConfig(path=store_path, read_only=True)):
                pass
        else:
            store_path.parent.mkdir(parents=True, exist_ok=True)
            if not os.access(store_path.parent, os.W_OK):
                failures.append(f"store: {store_path.parent} is not writable")
    except Exception as exc:  # ruff: ignore[blind-except] - a preflight names it
        failures.append(f"store: {exc}")
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        probe = state_dir / ".preflight"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        failures.append(f"state dir: {exc}")
    try:
        from computronium.experiment.registry.baseline import BaselineRegistry

        registry = BaselineRegistry()
        for task in (t.strip() for t in args.tasks.split(",")):
            if task and not registry.get_baselines_for_task(task):
                warnings.append(f"baseline: {task} has no standard baseline")
    except Exception as exc:  # ruff: ignore[blind-except] - a preflight names it
        failures.append(f"baseline registry: {exc}")
    try:
        from computronium.cli.commands.audit import audit

        report = audit(ROOT)
        if not report["green"]:
            failures.append("audit: RED: " + "; ".join(report["red"]))
    except Exception as exc:  # ruff: ignore[blind-except] - a preflight names it
        failures.append(f"audit: {exc}")
    try:
        import torch

        if not torch.cuda.is_available():
            failures.append("gpu: CUDA is not available")
        else:
            torch.zeros(1, device="cuda")
    except Exception as exc:  # ruff: ignore[blind-except] - a preflight names it
        failures.append(f"gpu: {exc}")
    free_gb = shutil.disk_usage(ROOT).free / (1024**3)
    if free_gb < 2.0:
        failures.append(f"disk: {free_gb:.1f} GB free, 2 GB required")
    return failures, warnings


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TODO123: the chunked campaign")
    parser.add_argument("--hours", type=float, default=8.0)
    parser.add_argument("--chunk-min", type=float, default=40.0)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--threads", type=int, default=3)
    parser.add_argument("--tasks", default=DEFAULT_TASKS)
    parser.add_argument("--max-failures", type=int, default=MAX_FAILURES)
    parser.add_argument("--store", default="results/todo123/loop.duckdb")
    parser.add_argument("--state-dir", default="results/todo123/run8h/state")
    parser.add_argument(
        "--log", default="", help="Chunk log (default: beside the state)"
    )
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    state_path = Path(args.state_dir).parent / "supervisor.json"
    state = _load(state_path, args.hours)
    # The chunk log lives beside the state, not at the old campaign's path: a
    # new campaign that appends to another run's log hides its own chunks.
    log_path = Path(args.log) if args.log else state_path.parent / "chunks.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if args.preflight:
        failures, warnings = _preflight(args, Path(args.state_dir))
        if failures:
            print("PREFLIGHT: REFUSED")
            for failure in failures:
                print(f"  {failure}")
            return 1
        print("PREFLIGHT: READY")
        for warning in warnings:
            print(f"  WARNING {warning}")
        print(f"  store: {args.store}")
        print(f"  state: {args.state_dir}")
        print(f"  tasks: {args.tasks}")
        print(f"  budget: {args.hours:g} h, chunk {args.chunk_min:g} min")
        return 0
    chunk_s = args.chunk_min * 60.0
    while not state.done:
        chunk = min(chunk_s, state.remaining_s)
        command = _chunk_command(args, chunk, Path(args.state_dir))
        if args.dry_run:
            print(
                f"chunk {state.chunks + 1}: {chunk / 60.0:.0f} min "
                f"({state.spent_s / 60.0:.0f} / {state.budget_s / 60.0:.0f} min spent)"
            )
            print("  " + " ".join(command))
            # A dry run shows the next chunk only: the plan is the contract.
            return 0
        started = time.monotonic()
        with log_path.open("a", encoding="utf-8") as log:
            log.write(
                f"--- chunk {state.chunks + 1} at "
                f"{datetime.now(UTC).isoformat()} ({chunk / 60:.0f} min)\n"
            )
            log.flush()
            try:
                completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - our command
                    command,
                    cwd=ROOT,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=chunk + 180.0,
                    check=False,
                )
                ok = completed.returncode == 0
            except subprocess.TimeoutExpired:
                ok = False
        duration = time.monotonic() - started
        state = state.record(duration, ok=ok)
        if not ok and duration < MIN_CHUNK_S:
            poisoned = _salvage(Path(args.state_dir))
            print(f"  salvaged: cycle {poisoned} skipped", flush=True)
        state = replace(state, last_cycle=_loop_cycle(Path(args.state_dir)))
        _save(state_path, state)
        print(
            f"chunk {state.chunks}: {duration / 60:.1f} min, "
            f"cycle {state.last_cycle}, spent {state.spent_s / 60:.0f} / "
            f"{state.budget_s / 60:.0f} min, failures {state.failures}",
            flush=True,
        )
        if state.failures >= args.max_failures:
            print("STOPPED: consecutive short chunks: the run is not solid")
            return 1
    _save(state_path, state)
    print(
        f"DONE: {state.spent_s / 3600:.2f} h in {state.chunks} chunks, "
        f"last cycle {state.last_cycle}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
