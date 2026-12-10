"""TODO123 W1: the discovery loop with the campaign's task schedule.

The loop's default ``DEFAULT_TASK_SCHEDULE`` has no language task
(``registry/loop.py:90``), so the campaign passes its own schedule here
instead of adding a ``--tasks`` option to the CLI. The loop's own report is
``<state-dir>/report.md``; the store is the campaign's evidence.

The campaign's measured prices (TODO123): a claim is 67.5-134.6 s at L0;
the loop's default is 8 h with 0.5 h explore + 0.5 h exploit per cycle.
The pilot ran ``--hours 0.4 --cycles 4`` with three workers, not the 8 h
plan: the plan's first turn is this dry run, and the 8 h run follows it.

Run::

    uv run python scripts/probes/todo123_loop.py --dry-run
    uv run python scripts/probes/todo123_loop.py --hours 0.4 --cycles 4 \\
        --tasks char_ngram,digits,copy_task,delayed_cue --workers 3 \\
        --store results/todo123/loop.duckdb --state-dir results/todo123/state
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Final

from computronium.experiment.execution.limits import ExecutionLimits
from computronium.experiment.registry.loop import LoopConfig, LoopDriver
from computronium.experiment.surface._cli._profiles import RUN_PROFILES

__all__ = ["main"]

#: The campaign's cheap, digital, LLM-relevant schedule: char_ngram is the
#: language screen; copy_task/delayed_cue are the memory tasks; digits is the
#: vision floor. The loop cycles one task per cycle.
DEFAULT_TASKS: Final = "char_ngram,digits,copy_task,delayed_cue"

#: Cost classes the atlas schedule may spend a cycle on, cheapest first.
_COST_RANK: Final = {"cheap": 0, "medium": 1, "expensive": 2}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TODO123 W1: the discovery loop")
    parser.add_argument("--hours", type=float, default=0.4)
    parser.add_argument("--cycles", type=int, default=4)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--threads", type=int, default=3)
    parser.add_argument("--explore-hours", type=float, default=0.05)
    parser.add_argument("--exploit-hours", type=float, default=0.05)
    parser.add_argument("--explore-steps", type=int, default=30)
    parser.add_argument("--exploit-steps", type=int, default=15)
    parser.add_argument("--n-seeds", type=int, default=2)
    parser.add_argument("--profile", default="smart-survey")
    parser.add_argument("--tasks", default=DEFAULT_TASKS)
    parser.add_argument(
        "--atlas",
        type=Path,
        default=None,
        help="Rank the tasks by this coverage atlas instead of --tasks",
    )
    parser.add_argument(
        "--limit", type=int, default=None, help="Keep at most this many tasks"
    )
    parser.add_argument(
        "--max-cost",
        choices=tuple(_COST_RANK),
        default="medium",
        help="The costliest class the atlas schedule may spend a cycle on",
    )
    parser.add_argument(
        "--domains",
        default="",
        help="Only these task domains (comma separated); empty runs every one",
    )
    parser.add_argument("--device", default="auto")
    parser.add_argument(
        "--substrate", default="digital", help="The one substrate axis the loop walks"
    )
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--gpu-fraction", type=float, default=0.4)
    parser.add_argument(
        "--hypotheses",
        default="H1_credit_efficiency,H4_plasticity_catastrophic_forgetting",
    )
    parser.add_argument("--icu", action="store_true", help="I(C,U) guided search")
    parser.add_argument("--no-ceec", action="store_true", help="Skip the CEEC export")
    parser.add_argument("--store", default="results/todo123/loop.duckdb")
    parser.add_argument("--state-dir", default="results/todo123/state")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    profile = RUN_PROFILES[args.profile]
    scheduled: tuple[tuple[str, str], ...] = ()
    if args.atlas is not None:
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
        scheduled = coverage_schedule(
            json.loads(args.atlas.read_text(encoding="utf-8")),
            available=allowed,
            limit=args.limit,
        )
        tasks = tuple(task for task, _ in scheduled)
    else:
        tasks = tuple(t.strip() for t in args.tasks.split(",") if t.strip())
    if not tasks:
        print("no tasks: the campaign needs at least one")
        return 2
    limits = ExecutionLimits.from_cli(
        cell_workers=args.workers,
        cpu_threads_per_cell=args.threads,
        gpu_memory_fraction=args.gpu_fraction,
        queue_max_concurrent=args.workers,
        queue_max_cpus=args.workers * args.threads,
    )
    config = LoopConfig(
        store_path=Path(args.store),
        state_dir=Path(args.state_dir),
        stages=tuple(profile.stages),
        param_budget=profile.param_budget,
        policy=profile.policy,
        hyperparameters=dict(profile.hyperparameters),
        checkpoint_every_n=profile.checkpoint_every_n,
        device=args.device,
        substrate=args.substrate,
        master_seed=args.seed,
        hours=args.hours,
        cycles=args.cycles,
        n_seeds=args.n_seeds,
        explore_fidelity="L0",
        exploit_fidelity="L1",
        explore_hours=args.explore_hours,
        exploit_hours=args.exploit_hours,
        explore_sweep_steps=args.explore_steps,
        exploit_sweep_steps=args.exploit_steps,
        cell_workers=args.workers,
        task_schedule=tasks,
        hypothesis_ids=tuple(
            h.strip() for h in args.hypotheses.split(",") if h.strip()
        ),
        use_icu_guided=args.icu,
        export_to_ceec=not args.no_ceec,
        limits=limits,
    )
    if args.dry_run:
        print(f"profile: {profile.name}")
        if scheduled:
            print(
                "the atlas's schedule: "
                + ", ".join(f"{task} ({reason})" for task, reason in scheduled)
            )
        print(f"tasks: {', '.join(tasks)}; substrate: {args.substrate}")
        print(
            f"hours: {args.hours}; cycles: {args.cycles}; "
            f"workers: {args.workers} x {args.threads} threads"
        )
        print(
            f"steps: explore {args.explore_steps}, exploit {args.exploit_steps}; "
            f"n_seeds: {args.n_seeds}"
        )
    return LoopDriver(config).run(dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
