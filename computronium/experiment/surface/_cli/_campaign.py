"""The surface CLI's campaign, loop, baseline, and coverage commands."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.core.logging import get_logger
from computronium.experiment.evidence.store import RecordStore, StoreConfig
from computronium.experiment.execution.limits import ExecutionLimits

from ._profiles import RUN_PROFILES

if TYPE_CHECKING:
    import argparse

logger = get_logger()


def _cmd_campaign(args: argparse.Namespace) -> int:  # ruff: ignore[complex-structure, too-many-branches, too-many-statements]
    """Execute a declarative multi-run campaign from YAML."""

    from computronium.experiment.execution.campaign import load_campaign, run_campaign

    campaign_path = Path(args.campaign_file)
    if not campaign_path.exists():
        logger.error(f"Campaign file not found: {campaign_path}")
        return 1

    try:
        spec = load_campaign(campaign_path)
    except Exception as e:
        logger.error(f"Failed to load campaign: {e}")  # ruff: ignore[error-instead-of-exception]
        return 1

    if args.dry_run:
        # Print execution plan
        if args.format == "json":
            plan = {
                "command": "campaign",
                "campaign": spec.name,
                "store": spec.store,
                "parallel": args.parallel or spec.parallel,
                "device": args.device or "auto",
                "webhook_url": args.webhook_url or spec.webhook_url,
                "runs": [
                    {
                        "index": i,
                        "name": run.name,
                        "profile": run.profile,
                        "spec_file": run.spec_file,
                        "depends_on": run.depends_on,
                        "overrides": run.overrides,
                    }
                    for i, run in enumerate(spec.runs)
                ],
            }
            output = json.dumps(plan, indent=2)
            if args.output:
                Path(args.output).write_text(output, encoding="utf-8")
                logger.info(f"Dry run plan written to {args.output}")
            else:
                print(output)
        else:
            print(f"Campaign: {spec.name}")
            print(f"Store: {spec.store}")
            print(f"Parallel: {args.parallel or spec.parallel}")
            print(f"Device: {args.device or 'auto'}")
            print(f"Webhook: {args.webhook_url or spec.webhook_url or 'none'}")
            print(f"Runs ({len(spec.runs)}):")
            for i, run in enumerate(spec.runs):
                deps = f" (depends on: {run.depends_on})" if run.depends_on else ""
                profile_or_spec = run.profile or run.spec_file
                print(f"  [{i}] {run.name}: {profile_or_spec}{deps}")
        return 0

    try:
        # Create execution limits from CLI args (P0.7)
        limits = ExecutionLimits.from_cli(
            cell_workers=args.max_workers,
            cpu_threads_per_cell=args.cpu_threads,
            gpu_memory_fraction=args.gpu_memory_fraction,
            queue_max_concurrent=args.queue_max_concurrent,
            queue_max_gpus=args.queue_max_gpus,
            queue_max_cpus=args.queue_max_cpus,
            queue_max_memory_gb=args.queue_max_memory_gb,
        )

        result = asyncio.run(
            run_campaign(
                campaign_path,
                parallel=args.parallel,
                device=args.device,
                webhook_url=args.webhook_url,
                limits=limits,
            )
        )
    except Exception:
        logger.exception("Campaign execution failed")
        return 1

    # Print summary
    if args.format == "json":
        if args.output:
            Path(args.output).write_text(json.dumps(result, indent=2), encoding="utf-8")
            logger.info(f"Results written to {args.output}")
        else:
            print(json.dumps(result, indent=2))
    else:
        print(f"\nCampaign '{result['campaign']}' completed")
        print(f"  Total runs: {result['total_runs']}")
        print(f"  Completed: {result['completed']}")
        print(f"  Failed: {result['failed']}")
        for idx, run_result in result["run_results"].items():
            status = "OK" if run_result["success"] else "FAILED"
            if run_result.get("skipped"):
                status = "SKIPPED"
            run_name = spec.runs[idx].name
            elapsed = run_result.get("elapsed_s", 0)
            print(f"  [{idx}] {run_name}: {status} ({elapsed:.1f}s)")
            if not run_result["success"] and not run_result.get("skipped"):
                print(f"       Error: {run_result.get('error', 'unknown')}")

        if args.output:
            Path(args.output).write_text(json.dumps(result, indent=2), encoding="utf-8")
            logger.info(f"Results written to {args.output}")

    return 0 if result["failed"] == 0 else 1


def _cmd_loop(args: argparse.Namespace) -> int:
    """Continuous autonomous experiment loop: explore/exploit cycles with a
    time budget.

    A thin wrapper: :class:`LoopDriver` composes the engine (registry, pipeline,
    policy, statistical promotion, baselines, multi-objective frontier). No
    proposal, promotion, or reporting is re-implemented here.
    """
    from computronium.experiment.registry.loop import LoopConfig, LoopDriver
    from computronium.experiment.schema import _ensure_registries_seeded

    _ensure_registries_seeded()
    profile = RUN_PROFILES[args.profile]
    hypothesis_ids = tuple(
        h.strip() for h in args.hypothesis_ids.split(",") if h.strip()
    )
    hypothesis_registry_path = (
        Path(args.hypothesis_registry) if args.hypothesis_registry else None
    )
    # Use CLI --n-seeds if provided, otherwise fall back to profile default
    n_seeds = args.n_seeds if args.n_seeds is not None else profile.n_seeds

    # Create execution limits from CLI args (P0.7)
    limits = ExecutionLimits.from_cli(
        cell_workers=args.max_workers,
        cpu_threads_per_cell=args.cpu_threads,
        gpu_memory_fraction=args.gpu_memory_fraction,
        queue_max_concurrent=args.queue_max_concurrent,
        queue_max_gpus=args.queue_max_gpus,
        queue_max_cpus=args.queue_max_cpus,
        queue_max_memory_gb=args.queue_max_memory_gb,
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
        master_seed=args.seed,
        hours=args.hours,
        cycles=args.cycles,
        n_seeds=n_seeds,
        explore_fidelity=args.explore_fidelity,
        exploit_fidelity=args.exploit_fidelity,
        explore_hours=args.explore_hours,
        exploit_hours=args.exploit_hours,
        explore_sweep_steps=args.explore_sweep_steps,
        exploit_sweep_steps=args.exploit_sweep_steps,
        cell_workers=limits.cell_workers,
        hypothesis_ids=hypothesis_ids,
        hypothesis_registry_path=hypothesis_registry_path,
        use_icu_guided=args.use_icu_guided,
        limits=limits,
    )
    return LoopDriver(config).run(dry_run=args.dry_run)


def _cmd_baseline(args: argparse.Namespace) -> int:
    """Online baseline discovery and registry commands."""
    import json
    from pathlib import Path

    from computronium.experiment.registry.baseline import BaselineRegistry

    # Ensure registries are seeded
    from computronium.experiment.schema import _ensure_registries_seeded

    _ensure_registries_seeded()

    if args.baseline_command == "list":
        registry = BaselineRegistry()
        baselines = (
            registry.get_baselines_for_task(args.task)
            if args.task
            else registry.STANDARD_BASELINES
        )

        if args.format == "json":
            output = json.dumps(
                [
                    {
                        "name": b.name,
                        "description": b.description,
                        "domain": b.domain,
                        "optimizer": b.optimizer,
                        "architecture": b.architecture,
                        "geometry": b.geometry,
                        "credit": b.credit,
                        "dynamics": b.dynamics,
                        "update": b.update,
                        "plasticity": b.plasticity,
                        "substrate": b.substrate,
                        "hyperparameters": b.hyperparameters,
                        "applicable_tasks": b.applicable_tasks,
                    }
                    for b in baselines
                ],
                indent=2,
            )
            print(output)
        else:
            print("Available Baseline Configurations")
            print("=" * 70)
            for b in baselines:
                print(f"\n{b.name}")
                print(f"  Domain: {b.domain}")
                print(f"  Description: {b.description}")
                print(f"  Optimizer: {b.optimizer}")
                print(f"  Architecture: {b.architecture}")
                print(f"  Geometry: {b.geometry}")
                print(f"  Credit: {b.credit}")
                print(f"  Dynamics: {b.dynamics}")
                print(f"  Update: {b.update}")
                print(f"  Plasticity: {b.plasticity}")
                print(f"  Substrate: {b.substrate}")
                print(f"  Hyperparameters: {b.hyperparameters}")
                print(f"  Applicable Tasks: {b.applicable_tasks}")
        return 0

    elif args.baseline_command == "check":
        # Check if baseline exists
        store_path = Path(args.store)
        if not store_path.exists():
            print(f"Store not found: {store_path}")
            return 1

        # Would need to query store for baseline table
        print(
            f"Baseline check for task={args.task}, budget={args.budget_seconds}s, seeds={args.seeds}"
        )
        print("Not yet implemented - requires baseline table in store")
        return 0

    elif args.baseline_command == "run":
        return asyncio.run(_run_baselines_async(args))

    return 0


async def _run_baselines_async(args: argparse.Namespace) -> int:
    """Run baseline discovery asynchronously."""
    import json
    from pathlib import Path

    from computronium.experiment.evidence.store import RecordStore, StoreConfig
    from computronium.experiment.registry.baseline import BaselineRegistry
    from computronium.experiment.registry.seed import SeedContext, SeedContextManager

    store_path = Path(args.store)
    store_path.parent.mkdir(parents=True, exist_ok=True)

    # Initialize seed context
    seed_manager = SeedContextManager(master_seed=args.seed)

    # Create registry with store
    with RecordStore(StoreConfig(path=store_path)) as store:
        registry = BaselineRegistry(store=store)

        # Run discovery
        baselines = await registry.discover_baseline(
            task=args.task,
            budget_seconds=args.budget_seconds,
            n_seeds=args.seeds,
            seed_context=SeedContext(master_seed=seed_manager.master_seed),
        )

        if args.format == "json":
            output = json.dumps([b.to_dict() for b in baselines], indent=2)
            print(output)
        else:
            print(f"Baseline Discovery for {args.task}")
            print(f"  Store: {store_path}")
            print(f"  Budget: {args.budget_seconds}s, Seeds: {args.seeds}")
            print(f"  Master seed: {seed_manager.master_seed}")
            print("=" * 70)
            for b in baselines:
                print(f"\n{b.optimizer}/{b.architecture} on {b.geometry}")
                print(f"  Task metrics: {b.metrics}")
                print(f"  Cost metrics: {b.cost_metrics}")
                print(f"  Ruler metrics: {b.ruler_metrics}")
                print(f"  Run ID: {b.run_id[:8]}")

    return 0


def _cmd_coverage(args: argparse.Namespace) -> int:  # ruff: ignore[complex-structure, too-many-branches, too-many-return-statements, too-many-statements]
    """Cross-domain coverage report commands."""
    import json

    from computronium.experiment.registry.task_registry import (
        DomainType,
        TaskRegistry,
    )

    if args.coverage_command == "tasks":
        registry = TaskRegistry()
        filter_domain = None
        if args.domain:
            try:
                filter_domain = DomainType(args.domain)
            except ValueError:
                print(f"Unknown domain: {args.domain}")
                print(f"Valid domains: {[d.value for d in DomainType]}")
                return 1

        if args.format == "json":
            tasks = []
            for task in registry:
                if filter_domain and task.domain != filter_domain:
                    continue
                tasks.append({
                    "name": task.name,
                    "domain": task.domain.value,
                    "cost_class": task.cost_class.value,
                    "primary_objective": task.primary_objective,
                    "measured_objectives": [o.name for o in task.measured_objectives()],
                    "unmeasured_objectives": [
                        o.name for o in task.unmeasured_objectives()
                    ],
                    "geometry_hint": task.geometry_hint,
                    "input_shape": task.input_shape,
                    "output_dim": task.output_dim,
                    "tags": list(task.tags),
                })
            print(json.dumps(tasks, indent=2))
        else:
            print("Cross-Domain Task Registry")
            print("=" * 80)
            for task in registry:
                if filter_domain and task.domain != filter_domain:
                    continue
                print(f"\n{task.name} ({task.domain.value})")
                print(f"  Cost: {task.cost_class.value}")
                print(f"  Primary: {task.primary_objective}")
                print(
                    f"  Measured: {', '.join(o.name for o in task.measured_objectives())}"
                )
                if task.unmeasured_objectives():
                    print(
                        f"  Unmeasured: {', '.join(o.name for o in task.unmeasured_objectives())}"
                    )
                print(f"  Geometry hint: {task.geometry_hint}")
                print(f"  Shape: {task.input_shape} -> {task.output_dim}")
        return 0

    elif args.coverage_command == "unmeasured":
        registry = TaskRegistry()
        report = registry.unmeasured_objectives_report()

        if args.format == "json":
            print(json.dumps(report, indent=2))
        else:
            print("Unmeasured Objectives (registered but not emitted)")
            print("=" * 70)
            total_unmeasured = 0
            for task_name, objs in sorted(report.items()):
                print(f"\n{task_name}: {', '.join(objs)}")
                total_unmeasured += len(objs)
                row = registry.get(task_name)
                for obj in row.unmeasured_objectives():
                    if obj.unavailable_reason:
                        print(f"  {obj.name}: {obj.unavailable_reason}")
            print(
                f"\nTotal: {total_unmeasured} unmeasured objectives across {len(report)} tasks"
            )
        return 0

    elif args.coverage_command == "backfill":
        return _coverage_backfill(args)

    elif args.coverage_command == "inventory":
        return _coverage_inventory(args)

    elif args.coverage_command == "combinations":
        return _coverage_combinations(args)

    elif args.coverage_command == "report":
        return _coverage_report(args)

    return 0


def _coverage_backfill(args: argparse.Namespace) -> int:
    """Write the logs' measured records and the stores' missing RunSpecs."""
    import json
    from pathlib import Path

    from computronium.experiment.evidence.backfill import backfill_store

    report = backfill_store(
        Path(args.root) if args.root else Path.cwd(),
        Path(args.store),
        dry_run=args.dry_run,
        all_stores=args.all_stores,
    )
    payload = report.to_dict() | {"dry_run": args.dry_run}
    if args.format == "json":
        print(json.dumps(payload, indent=2))
        return 0
    scope = "dry run" if args.dry_run else "wrote"
    print(
        f"Backfill ({scope}): {report.runs} runs, {report.specs} specs, "
        f"{report.records} records, {report.skipped} already in the store"
    )
    for run_id, reason in report.refused:
        print(f"  refused {run_id}: {reason}")
    return 0


def _coverage_report(args: argparse.Namespace) -> int:
    """The corpus's coverage: its screens, its records, and one run's axes.

    The screen is the map: the cell logs hold every screened cell, and the
    stores hold the records a run wrote. Both are read through
    ``evidence.reader``, one reader for both formats, so a repo with no root
    store answers with its screens instead of ``Store not found`` (TODO119 T0).
    ``--store`` names the store the per-run block reads; its absence is a line
    in the report, not an error.
    """
    import json
    from pathlib import Path

    from computronium.experiment.evidence.corpus import (
        default_store_paths,
        scan_corpus,
    )
    from computronium.experiment.evidence.reader import read_corpus

    root = Path.cwd()
    if args.corpus:
        corpus_coverage = scan_corpus(default_store_paths(root), root=root)
        if args.format == "json":
            print(json.dumps(corpus_coverage.to_dict(), indent=2))
        else:
            print(corpus_coverage.render())
        return 0

    corpus = read_corpus(root)
    store_path = Path(args.store)
    run = _run_coverage(store_path, args.run_id) if store_path.exists() else None
    if args.format == "json":
        print(json.dumps(_coverage_payload(corpus, run), indent=2))
        return 0
    _render_coverage(corpus, store_path, run)
    return 0


def _coverage_payload(corpus, run: dict | None) -> dict:
    """The report as JSON: the screens, the records, the stores, and the run."""
    return {
        "screens": {
            "total": len(corpus.screens),
            "logs": len(corpus.logs),
            "by_status": {
                status.value: count
                for status, count in corpus.counts().items()
                if count
            },
            "by_task": corpus.by_task(),
            "defective": len(corpus.defective()),
            "unfiled": len(corpus.unfiled()),
        },
        "records": len(corpus.records),
        "stores": list(corpus.stores),
        "busy": dict(corpus.busy),
        "unreadable": dict(corpus.unreadable),
        "run": run,
    }


def _render_coverage(corpus, store_path, run: dict | None) -> None:
    """The text report: screens, records, and the per-run axes when read."""
    counts = ", ".join(
        f"{status.value}={count}" for status, count in corpus.counts().items() if count
    )
    print(f"Screens: {len(corpus.screens)} across {len(corpus.logs)} cell logs")
    print(f"  {counts}")
    tasks = ", ".join(f"{task}={count}" for task, count in corpus.by_task().items())
    if tasks:
        print(f"  by task: {tasks}")
    print(
        f"  defects: {len(corpus.defective())} "
        f"({len(corpus.unfiled())} unfiled: no reason names the cause)"
    )
    print(f"Records: {len(corpus.records)} from {len(corpus.stores)} readable stores")
    for name, reason in corpus.busy.items():
        print(f"  busy store {name}: {reason}")
    for name, reason in corpus.unreadable.items():
        print(f"  unreadable {name}: {reason}")
    if run is None:
        print(f"Run: none in {store_path} (the screens above are the coverage)")
        return

    print(f"\nCoverage Report for run {run['run_id'][:12]}")
    print("=" * 80)
    print(f"Total PASS cells: {run['records']}")
    print("\nPer-Axis Coverage (measured / declared):")
    for axis_name, row in run["axes"].items():
        print(
            f"  {axis_name}: {len(row['measured'])} / {row['declared']} "
            f"({row['percent']:.1f}%)"
        )
        print(f"    Measured: {row['measured']}")
        if row["missing"]:
            print(f"    Missing: {row['missing']}")

    print("\nPer-Task Coverage:")
    for task_name, row in run["tasks"].items():
        if not row["records"]:
            print(f"  {task_name}: NOT TOUCHED")
        else:
            print(f"  {task_name}: {row['cells']} cells, {row['records']} records")

    print("\nNote: Full domain×primitive matrix requires task-aware scheduling")
    print(
        f"Registry has {run['registry_tasks']} tasks across "
        f"{run['registry_domains']} domains"
    )


def _run_coverage(store_path, run_id: str | None) -> dict | None:
    """One run's per-axis and per-task coverage, or ``None`` for an empty store."""
    from computronium.experiment.registry.task_registry import TaskRegistry
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis

    with RecordStore(StoreConfig(path=store_path, read_only=True)) as store:
        run = run_id or store.latest_run_id()
        if run is None:
            return None
        records = [
            record
            for record in store.query_records(run_id=run)
            if record.status.gate_verdict.value == "PASS"
        ]

    axes: dict[str, dict] = {}
    for axis in StructuralAxis:
        declared = set(AXES_REGISTRIES[axis].keys())
        measured = {getattr(record, axis.value) for record in records}
        axes[axis.value] = {
            "measured": sorted(measured),
            "declared": len(declared),
            "missing": sorted(declared - measured),
            "percent": 100.0 * len(measured) / max(1, len(declared)),
        }

    registry = TaskRegistry()
    tasks = {}
    for task_name in sorted(registry._enrichments):
        task_records = [r for r in records if r.schedule.task_id == task_name]
        tasks[task_name] = {
            "cells": len({r.cell_key for r in task_records}),
            "records": len(task_records),
        }
    return {
        "run_id": run,
        "records": len(records),
        "axes": axes,
        "tasks": tasks,
        "registry_tasks": len(registry._enrichments),
        "registry_domains": len(registry.all_domains()),
    }


def _coverage_inventory(args: argparse.Namespace) -> int:
    """Print the joined surface inventory; ``--strict`` fails on unknown rows."""
    from computronium.experiment.surface.inventory import (
        InventoryStatus,
        build_inventory,
        render_json,
    )

    report = build_inventory()
    print(render_json(report) if args.format == "json" else report.render())
    unknown = report.by_status(InventoryStatus.UNKNOWN)
    return 1 if args.strict and unknown else 0


def _coverage_combinations(args: argparse.Namespace) -> int:
    """Plan, train, and report the legal-coordinate cover (TODO91 S6)."""
    from computronium.experiment.surface.combinations import (
        render_json,
        run_combinations,
    )

    report = run_combinations(
        tuple(args.task or ("iris",)),
        budget=args.budget or None,
        seed=args.seed,
        param_budget=args.param_budget,
        epochs=args.epochs,
        batch_limit=args.batch_limit,
        device=args.device,
    )
    print(render_json(report) if args.format == "json" else report.render())
    if not args.strict:
        return 0
    return 1 if report.defects or report.uncovered else 0
