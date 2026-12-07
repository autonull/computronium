"""TODO123: the chunked campaign CLI — preflight, then the supervisor.

The supervisor is the library's (``experiment/registry/campaign.py``): it owns
the state, the lock and the child, and it sums the completed chunks. This
probe adds only the campaign's own decisions: the loop's command, the task
schedule (from the atlas when asked) and the preflight.

Run::

    uv run python scripts/probes/todo123_campaign.py --preflight
    uv run python scripts/probes/todo123_campaign.py --dry-run --hours 8
    uv run python scripts/probes/todo123_campaign.py --hours 1 --chunk-min 10 \\
        --atlas results/coverage/atlas.json --domains vision,tabular,rl
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Final

from computronium.experiment.registry.campaign import (
    MIN_CHUNK_S,
    CampaignBusyError,
    CampaignConfig,
    CampaignState,
    run_campaign,
)

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
DEFAULT_TASKS: Final = (
    "xor,iris,spiral,digits,breast_cancer,wine,cartpole,copy_task,char_ngram"
)
#: Cost classes the atlas schedule may spend a cycle on, cheapest first.
_COST_RANK: Final = {"cheap": 0, "medium": 1, "expensive": 2}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TODO123: the chunked campaign")
    parser.add_argument("--hours", type=float, default=8.0)
    parser.add_argument("--chunk-min", type=float, default=40.0)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--threads", type=int, default=3)
    parser.add_argument("--tasks", default="")
    parser.add_argument("--atlas", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--max-cost", choices=tuple(_COST_RANK), default="medium")
    parser.add_argument("--domains", default="")
    parser.add_argument("--store", default="results/todo123/loop.duckdb")
    parser.add_argument("--state-dir", default="results/todo123/run8h/state")
    parser.add_argument(
        "--log", default="", help="Chunk log (default: beside the state)"
    )
    parser.add_argument("--min-chunk-s", type=float, default=MIN_CHUNK_S)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def _schedule(args: argparse.Namespace) -> tuple[str, ...]:
    """The campaign's task schedule: the caller's list or the atlas's order."""
    if args.atlas is None:
        return tuple(t.strip() for t in args.tasks.split(",") if t.strip())
    from computronium.experiment.registry.schedule import coverage_schedule
    from computronium.experiment.registry.task_registry import TaskRegistry

    ceiling = _COST_RANK[args.max_cost]
    domains = {name.strip() for name in args.domains.split(",") if name.strip()}
    allowed = {
        spec.name
        for spec in TaskRegistry()
        if _COST_RANK[spec.cost_class.value] <= ceiling
        and (not domains or spec.domain.value in domains)
    }
    rows = coverage_schedule(
        json.loads(args.atlas.read_text(encoding="utf-8")),
        available=allowed,
        limit=args.limit,
    )
    return tuple(task for task, _ in rows)


def _chunk(args: argparse.Namespace, state: CampaignState):
    def _command(chunk_s: float, state_dir: Path) -> list[str]:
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
            ",".join(state.tasks),
            "--hypotheses",
            "",
            "--icu",
            "--store",
            args.store,
            "--state-dir",
            str(state_dir),
        ]

    return _command


def _preflight(
    args: argparse.Namespace, state_dir: Path
) -> tuple[list[str], list[str]]:
    """The hard checks and the warnings before a run spends a cycle.

    A missing baseline is a warning: the loop runs and records the absence as
    a finding. The store, the state dir, the audit, the GPU and the disk are
    hard: a run that starts without them spends cycles it cannot use.
    """
    failures: list[str] = []
    warnings: list[str] = []
    try:
        from computronium.experiment.evidence.store import RecordStore, StoreConfig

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
        for task in _schedule(args):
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


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    state_dir = Path(args.state_dir)
    tasks = _schedule(args)
    if not tasks:
        print("no tasks: the campaign needs at least one")
        return 2
    if args.preflight:
        failures, warnings = _preflight(args, state_dir)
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
        print(f"  tasks: {', '.join(tasks)}")
        print(f"  budget: {args.hours:g} h, chunk {args.chunk_min:g} min")
        return 0
    if args.dry_run:
        print(f"chunks: {args.hours:g} h at {args.chunk_min:g} min")
        print(f"tasks: {', '.join(tasks)}")
        print(f"workers: {args.workers} x {args.threads} threads; store: {args.store}")
        print(f"log: {args.log or state_dir.parent / 'chunks.log'}")
        return 0

    def _report(state: CampaignState, duration: float, ok: bool) -> None:
        print(
            f"chunk {state.chunks}: {duration / 60.0:.1f} min, "
            f"cycle {state.last_cycle}, spent {state.spent_s / 60.0:.0f} / "
            f"{state.budget_s / 60.0:.0f} min, failures {state.failures}",
            flush=True,
        )

    try:
        state = run_campaign(
            CampaignConfig(
                state_dir=state_dir,
                hours=args.hours,
                chunk_s=args.chunk_min * 60.0,
                tasks=tasks,
                log_path=Path(args.log) if args.log else None,
                cwd=ROOT,
                min_chunk_s=args.min_chunk_s,
            ),
            _chunk(args, CampaignState(hours=args.hours)),
            on_chunk=_report,
        )
    except CampaignBusyError as exc:
        print(f"REFUSED: {exc}")
        return 1
    print(
        f"campaign done: {state.chunks} chunks, "
        f"{state.spent_s / 60.0:.0f} / {state.budget_s / 60.0:.0f} min, "
        f"last cycle {state.last_cycle}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
