"""The lab's command line: the SEC rungs, a star run and a report.

python -m computronium.lab preflight --task xor
python -m computronium.lab probe --task xor
python -m computronium.lab ladder --task xor --knob update.step_size:1e-4:1e-1
python -m computronium.lab star --task xor --seeds 5
python -m computronium.lab claim --registration configs/lab/xor.json
python -m computronium.lab search --task xor --trials 24
python -m computronium.lab pilot --task xor
python -m computronium.lab triage --task xor
python -m computronium.lab defects
python -m computronium.lab campaign --tasks xor,digits
python -m computronium.lab report --task xor
python -m computronium.lab status
python -m computronium.lab doctor
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.lab.search import Choice, Knob

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence

    from computronium.lab.cell import CellResult, CellSpec
    from computronium.lab.config import LabConfig
    from computronium.lab.defects import Defect
    from computronium.lab.health import Health
    from computronium.lab.node import NodeConfig
    from computronium.lab.pilot import Price
    from computronium.lab.registration import Registration
    from computronium.lab.round import RoundPlan
    from computronium.lab.sec import Learning, Question
    from computronium.lab.space import Box
    from computronium.lab.store import Store

__all__ = [
    "COMMANDS",
    "COMMAND_HELP",
    "FALLBACK_WATCHDOG_S",
    "levels_for_task",
    "main",
]

#: The watchdog a box gets when its own pilot cannot complete: a safety cap,
#: never a budget, so the cell records its own failure instead of the run dying.
FALLBACK_WATCHDOG_S = 600.0

#: The lab's commands and their one-line purpose, in parser order.
COMMAND_HELP: dict[str, str] = {
    "preflight": "run rung 0 on the reference box and name what is missing",
    "probe": "run rungs 0 and 1: wired, then trains above the bar",
    "cell": "measure one declared box: the dims a knob cannot walk",
    "ladder": "run rung 2: a 3-point ladder on the primary knob",
    "law": "move the named arms' law on the declared axes and retest them",
    "star": "run the reference and one-axis moves at matched seeds",
    "claim": "run rung 3: the pre-registered paired claim",
    "sec": "run the SEC loop: decide, climb the cheapest rung, record",
    "search": "search the knobs with TPE, then promote the best",
    "pilot": "measure one cell and price its watchdog",
    "triage": "classify the stored cells and record the defects",
    "defects": "list the open defects and their probes",
    "fix": "run one defect's probe under its failing lock and close it only if it moves",
    "campaign": "run the star on the thinnest tasks, in store order",
    "report": "render the stored cells",
    "patterns": "pool each axis move across tasks and test heterogeneity",
    "health": "one cell per primitive per task: the ontology's health matrix",
    "sweep": "walk the whole matrix unattended and write health.json",
    "queue": "rank the broken primitives by leverage, with probes and locks",
    "record": "write a measured number into its identity card's patch site",
    "propose": "pre-register the highest-value two-axis interaction",
    "round": "declare, run and close one batch: one plan, one run, one page",
    "node": "serve or direct a Computronium node over HTTP: status, jobs, artifacts, merge",
    "server": "serve this machine turnkey: token, node file, 0.0.0.0, one command",
    "update": "apply this checkout's commits to each node over HTTP, then wait",
    "status": "print the store's census",
    "doctor": "answer before any spend whether this environment can produce auditable rows",
}
COMMANDS: tuple[str, ...] = tuple(COMMAND_HELP)


def levels_for_task(task: str, limit: int = 0) -> dict[str, list[str]]:
    """Every available primitive per axis, optionally capped per axis.

    The schema's registries are the one source for what exists. The primitive
    registry's ``task_families`` is a screening declaration, not a legality
    gate: ``analog``/``quantum`` substrates are declared non-vision yet train
    on digits (0.669/0.872, measured 2026-12-07), so filtering the design by
    family would hide real measurements. An inapplicable primitive is measured
    and recorded as an error row, and the queue is where it is classified
    (TODO127 D17).
    """
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
    from computronium.experiment.schema.seed_registries import seed_all_registries

    seed_all_registries()
    levels: dict[str, list[str]] = {}
    for axis in StructuralAxis:
        names = sorted(
            name for name, spec in AXES_REGISTRIES[axis].items() if spec.available
        )
        levels[axis.value] = names[:limit] if limit else names
    return levels


def _check_tasks(tasks: Sequence[str]) -> list[str]:
    """Refuse an unknown task by name, before a worker spends a cell on it."""
    from computronium.experiment.registry.task_registry import get_task_registry

    registry = get_task_registry()
    unknown = [task for task in tasks if task not in registry]
    if unknown:
        msg = f"unknown task(s) {unknown}; registered: {list(registry.task_ids())}"
        raise ValueError(msg)
    return list(tasks)


def _levels(config: LabConfig, task: str) -> dict[str, list[str]]:
    """The design's levels: the full set, overridden per declared axis.

    A named axis is restricted to its declared values; an axis the config does
    not name keeps every available primitive. That makes a slice a slice —
    ``{"substrate": ["digital"]}`` holds the other five axes — instead of
    silently emptying them. Values are validated against the registry here, at
    the I/O boundary, not inside a worker.
    """
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
    from computronium.experiment.schema.seed_registries import seed_all_registries

    seed_all_registries()
    full = levels_for_task(task, config.level_limit)
    known_axes = {axis.value for axis in StructuralAxis}
    for axis, values in config.levels.items():
        if axis not in known_axes:
            msg = f"unknown axis {axis!r}; the axes are {sorted(known_axes)}"
            raise ValueError(msg)
        registered = set(AXES_REGISTRIES[StructuralAxis(axis)].keys())
        unknown = [value for value in values if value not in registered]
        if unknown:
            msg = f"unknown {axis} value(s) {unknown}; registered: {sorted(registered)}"
            raise ValueError(msg)
        full[axis] = list(dict.fromkeys(values))
    return full


# Flags ``_config`` reads for every command: the LabConfig overrides.
_COMMON_FLAGS = {
    "config": {"type": Path, "default": None, "help": "lab config file (JSON/YAML)"},
    "task": {"default": None, "help": "single task (e.g. xor, digits)"},
    "tasks": {"default": None, "help": "comma-separated tasks for multi-task commands"},
    "store": {"type": Path, "default": None, "help": "results store (sqlite)"},
    "report": {"type": Path, "default": None, "help": "report output path"},
    "workers": {"type": int, "default": None, "help": "pool workers"},
    "threads": {"type": int, "default": None, "help": "torch threads per worker"},
    "seeds": {"type": int, "default": None, "help": "number of seeds"},
    "epochs": {"type": int, "default": None, "help": "training epochs"},
    "param_budget": {
        "type": int,
        "default": None,
        "help": "parameter ceiling for derived sizing",
    },
    "limit": {"type": int, "default": None, "help": "level limit per axis"},
    "timeout": {"type": float, "default": None, "help": "cell timeout (seconds)"},
    "device": {"default": None, "help": "device: auto, cpu, cuda"},
    "seed": {"type": int, "default": None, "help": "base seed"},
    "level": {
        "action": "append",
        "default": None,
        "help": "axis:value levels to include (repeatable)",
    },
}

# Flags beyond the common set, per command (TODO128 R5): a command declares
# exactly the flags its handler reads. The capability freeze and the lock in
# tests/unit/lab/test_each_command_declares_only_the_flags_it_reads.py derive
# from this one table plus _COMMON_FLAGS.
_SPECIFIC_FLAGS = {
    "advertise": {"default": None, "help": "address to advertise in node.json"},
    "axis": {"action": "append", "default": None, "help": "axis to walk (repeatable)"},
    "baseline": {"type": Path, "default": None, "help": "baseline file path"},
    "bind": {"default": None, "help": "bind address"},
    "budget_cells": {"type": int, "default": None, "help": "cell budget for fix lane"},
    "budget_minutes": {
        "type": float,
        "default": None,
        "help": "time budget for fix lane (minutes)",
    },
    "check": {"action": "store_true", "help": "check only, do not spend cells"},
    "close": {"action": "store_true", "help": "close the declared round"},
    "coordinate": {"action": "store_true", "help": "coordinate multiple nodes"},
    "defect": {
        "action": "append",
        "default": None,
        "help": "open defect key or unique prefix to fix (repeatable)",
    },
    "fix_class": {"dest": "fix_class", "default": None, "help": "defect class to fix"},
    "format": {
        "choices": ("md", "json", "csv"),
        "default": None,
        "help": "report page (md) or a query table (json/csv) to stdout",
    },
    "host_id": {"default": None, "help": "node host identifier"},
    "hours": {"type": float, "default": None, "help": "campaign budget (hours)"},
    "log": {"type": Path, "default": None, "help": "the loop's record file"},
    "rounds": {"type": int, "default": None, "help": "SEC rounds to run"},
    "ledger": {
        "action": "append",
        "default": None,
        "help": "a store or directory a claim's guard reads (repeatable)",
    },
    "into": {
        "type": Path,
        "default": None,
        "help": "destination path for pulled artifact",
    },
    "json": {"action": "store_true", "help": "output JSON"},
    "knob": {
        "action": "append",
        "default": None,
        "help": "name:lo:hi knob override (repeatable)",
    },
    "lane": {"default": None, "choices": ("measure", "fix"), "help": "round lane"},
    "mcp": {"action": "store_true", "help": "serve MCP"},
    "node": {"default": None, "help": "node URL to pull from"},
    "noauth": {
        "action": "store_true",
        "help": "serve without a token; every control route is open (trusted networks only)",
    },
    "nodes_file": {
        "type": Path,
        "default": None,
        "help": "nodes file for coordination",
    },
    "pilot": {"type": Path, "default": None, "help": "pilot prices file"},
    "box": {
        "action": "append",
        "default": None,
        "help": "declared box as JSON (repeatable)",
    },
    "plan": {"action": "store_true", "help": "declare the round plan"},
    "port": {"type": int, "default": None, "help": "node port"},
    "primitive": {"default": None, "help": "primitive name for axis-specific commands"},
    "refresh": {"action": "store_true", "help": "refresh ladder points"},
    "registration": {"type": Path, "default": None, "help": "pre-registration file"},
    "run": {"action": "store_true", "help": "run the declared round"},
    "serve": {"action": "store_true", "help": "serve HTTP"},
    "space": {
        "action": "store_true",
        "help": "search the six axes' primitives as categorical choices",
    },
    "shard": {"type": Path, "default": None, "help": "shard to merge"},
    "table": {
        "choices": ("tensor", "profiles"),
        "default": None,
        "help": "query table for --format json/csv (default tensor)",
    },
    "token_file": {"type": Path, "default": None, "help": "node token file"},
    "to": {"default": None, "help": "target revision to update nodes to"},
    "top": {"type": int, "default": None, "help": "top N proposals/axes"},
    "trials": {"type": int, "default": None, "help": "search trials"},
    "tune": {
        "default": None,
        "help": "store box key/prefix whose best row seeds the search",
    },
    "write_baseline": {"action": "store_true", "help": "write baseline"},
}

_COMMAND_SPECIFIC = {
    "preflight": (),
    "probe": (),
    "cell": ("box",),
    "ladder": ("knob", "pilot"),
    "law": ("defect",),
    "star": ("pilot",),
    "claim": ("registration", "pilot", "ledger"),
    "search": ("knob", "trials", "pilot", "space", "tune"),
    "pilot": ("pilot",),
    "triage": (),
    "defects": (),
    "fix": ("defect",),
    "campaign": ("pilot", "hours"),
    "report": ("format", "table"),
    "patterns": (),
    "health": (
        "axis",
        "primitive",
        "baseline",
        "check",
        "write_baseline",
        "refresh",
        "pilot",
    ),
    "sweep": (
        "axis",
        "primitive",
        "baseline",
        "check",
        "write_baseline",
        "refresh",
        "pilot",
    ),
    "queue": ("json",),
    "sec": ("rounds", "log"),
    "record": ("axis", "primitive"),
    "propose": ("top",),
    "round": (
        "axis",
        "primitive",
        "baseline",
        "lane",
        "fix_class",
        "budget_minutes",
        "budget_cells",
        "plan",
        "run",
        "close",
        "top",
        "pilot",
    ),
    "node": (
        "serve",
        "mcp",
        "coordinate",
        "bind",
        "port",
        "token_file",
        "noauth",
        "host_id",
        "node",
        "into",
        "shard",
        "nodes_file",
        "pilot",
    ),
    "server": (
        "bind",
        "port",
        "token_file",
        "noauth",
        "host_id",
        "advertise",
        "pilot",
    ),
    "update": ("nodes_file", "to", "check", "json"),
    "status": ("json",),
    "doctor": ("baseline", "pilot"),
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lab",
        description="A small, robust experiment lab over the six-axis space.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in COMMAND_HELP.items():
        command = commands.add_parser(name, help=help_text)
        for flag, spec in _COMMON_FLAGS.items():
            command.add_argument(f"--{flag.replace('_', '-')}", **spec)
        for flag in _COMMAND_SPECIFIC.get(name, ()):
            option = "--class" if flag == "fix_class" else f"--{flag.replace('_', '-')}"
            command.add_argument(option, **_SPECIFIC_FLAGS[flag])
    return parser


#: Warm pools reused across every ``_run``/``_price`` in this process (R8):
#: one pool per (workers, timeout) lane, warmed once by the pool itself.
_WARM_POOLS = {}


def _warm_pool(workers: int, timeout_s: float):
    """The lane's warm pool, created on first use and reused after."""
    from computronium.lab.pool import Pool

    key = (workers, timeout_s)
    pool = _WARM_POOLS.get(key)
    if pool is None:
        pool = Pool(workers=workers, timeout_s=timeout_s)
        _WARM_POOLS[key] = pool
    return pool


def _config(args: argparse.Namespace) -> LabConfig:
    from computronium.lab.config import LabConfig, load

    config = load(args.config) if args.config else LabConfig()
    updates: dict[str, object] = {}
    for attribute, field in (
        ("task", "task"),
        ("store", "store"),
        ("report", "report"),
        ("workers", "workers"),
        ("threads", "threads"),
        ("seeds", "seeds"),
        ("epochs", "epochs"),
        ("trials", "trials"),
        ("limit", "level_limit"),
        ("timeout", "timeout_s"),
        ("device", "device"),
        ("seed", "seed"),
        ("registration", "registration"),
        ("pilot", "pilot"),
        ("hours", "hours"),
        ("param_budget", "param_budget"),
    ):
        value = getattr(args, attribute, None)
        if value is not None:
            updates[field] = value
    if args.tasks:
        updates["tasks"] = [
            name.strip() for name in args.tasks.split(",") if name.strip()
        ]
    levels = {axis: list(values) for axis, values in config.levels.items()}
    for declaration in args.level or ():
        axis, _, value = declaration.partition(":")
        if not axis or not value:
            raise ValueError(
                f"--level needs axis:value, got {declaration!r}; "
                'for example "substrate:digital"'
            )
        levels.setdefault(axis, []).append(value)
    if args.level:
        updates["levels"] = levels
    return config.model_copy(update=updates)


def _reference_file(config: LabConfig) -> Path:
    return config.store.parent / "reference.json"


def _measured_reference(config: LabConfig) -> Box | None:
    """The tuned reference this store already recorded, if any."""
    from computronium.lab.space import Box

    path = _reference_file(config)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    box = data.get(config.task)
    return None if box is None else Box.from_dict(box)


def _reference(config: LabConfig) -> Box:
    """The declared reference, else the tuned one this store measured.

    A declared box wins: an operator who names the control means it. Otherwise
    the star's own ladder decided the control, and every later report reads
    the same box (TODO124: an under-tuned control claimed three artifacts).
    """
    from computronium.lab.space import Box

    if config.reference:
        return Box.from_dict(config.reference)
    measured = _measured_reference(config)
    return _legal_control(config.task) if measured is None else measured


def _legal_control(task: str) -> Box:
    """The task's control when no reference is declared: its first legal box.

    The empty box is the control for a task that reads a flat input. A graph
    or a sequence task cannot read it: the composer refuses geometry × task
    shape, so every run on that task started from a box the space rejects
    (2026-12-11: citeseer's control was the empty box, and the loop's first
    question was the control's own refusal). The design's first legal
    one-axis move is the control, and the composer answers it — never a
    second table.
    """
    from computronium.lab.cell import CellSpec
    from computronium.lab.rungs import compatibility_rule
    from computronium.lab.space import Box, star

    for box in star(Box(), levels_for_task(task)):
        spec = CellSpec(box=box, task=task, seed=0, epochs=2)
        if compatibility_rule(spec) is None:
            return box
    return Box()


def _save_reference(config: LabConfig, box: Box) -> None:
    path = _reference_file(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data[config.task] = box.to_dict()
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def _star_epochs(config: LabConfig) -> int:
    """The epochs a contrast runs at: the task's floor, never below it.

    A screening cell runs ``config.epochs`` (rung 1), but a step-limited
    task's epoch is one optimizer step: tuning a control at 1 epoch selects
    noise and writes it to ``reference.json`` for every later run (measured
    2026-12-07: digits' control picked ``step_size=0.0001`` and read 0.13
    against 0.92 at 10 epochs). The floor belongs to the task, like its bar.
    """
    from computronium.experiment.registry.task_registry import get_task_registry

    try:
        spec = get_task_registry().get(config.task)
    except Exception:  # ruff: ignore[blind-except] - an unknown task is the pool's error
        return config.epochs
    return max(config.epochs, spec.learning_floor)


def _tune_reference(config: LabConfig, store) -> Box:
    """The control at its own best declared point, from its primary knob.

    Rungs 0-2 are mandatory before rung 3, and the control is a box too: a
    star against an untuned reference compares a tuned arm with an untuned one
    (measured 2026-12-07: xor's reference sat at chance while three moves
    reached 1.0; the ladder found ``update.step_size=0.01``).

    A tune that clears no bar is not a tune: persisting a noise winner is
    worse than keeping the declared default, because every later run reads it
    back (``_reference``) and cannot retune (params are non-empty).
    """
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )
    from computronium.lab.report import metric_for
    from computronium.lab.space import seed_plan

    reference = _reference(config)
    if reference.params_dict():
        return reference
    name, knob = _one_knob(
        _knobs(argparse.Namespace(knob=None), config, axes=("update",)), "update"
    )
    values = _points((knob.lo, knob.hi, knob.log), config.ladder_points)
    seed = seed_plan(config.seed, 1)[0]
    epochs = _star_epochs(config)
    boxes = [reference.with_(params={name: value}) for value in values]
    _run(config, store, _per_box_specs(config, boxes, [seed], epochs=epochs))
    ruler = config.metric or metric_for(config.task)
    ranked = sorted(
        (
            result
            for result in store.results(task=config.task)
            if result.spec.box.key() in {box.key() for box in boxes}
            and result.score(ruler) is not None
        ),
        key=lambda result: result.score(ruler) or 0.0,
        reverse=_direction(config.task) == "maximize",
    )
    if not ranked:
        return reference
    best = ranked[0]
    bar = primary_pass_bar(get_task_registry().get(config.task))
    score = best.score(ruler) or 0.0
    cleared = bar is None or (
        score > bar.value if bar.direction == "maximize" else score < bar.value
    )
    if not cleared:
        print(
            f"reference kept: no ladder point clears the bar ({score:.4f}); "
            "a noise winner is not a tune",
            flush=True,
        )
        return reference
    _save_reference(config, best.spec.box)
    print(
        f"tuned reference: {name}={best.spec.box.params_dict().get(name)} "
        f"({ruler}={score:.4f})",
        flush=True,
    )
    return best.spec.box


def _seeds(config: LabConfig, n: int | None = None) -> tuple[int, ...]:
    from computronium.lab.space import seed_plan

    return seed_plan(config.seed, n or config.seeds)


def _heartbeat_dir(config: LabConfig) -> Path:
    return config.store.parent / "heartbeat"


def _specs(
    config: LabConfig,
    boxes: Sequence[Box],
    seeds: Sequence[int],
    *,
    epochs: int | None = None,
    timeout_s: float | None = None,
) -> list[CellSpec]:
    from computronium.lab.cell import CellSpec

    run_epochs = config.epochs if epochs is None else epochs
    watchdog = timeout_s or config.timeout_s or 600.0
    heartbeats = _heartbeat_dir(config)
    gpu = 1.0 / config.workers if config.device != "cpu" else None
    return [
        CellSpec(
            box=box,
            task=config.task,
            seed=seed,
            epochs=run_epochs,
            fidelity=config.fidelity,
            batch_limit=config.batch_limit,
            batch_size=config.batch_size,
            param_budget=config.param_budget,
            device=config.device,
            timeout_s=watchdog,
            threads=config.threads,
            gpu_fraction=gpu,
            heartbeat_path=str(heartbeats / f"{box.key()}_{seed}.hb"),
        )
        for box in boxes
        for seed in seeds
    ]


def _per_box_specs(
    config: LabConfig,
    boxes: Sequence[Box],
    seeds: Sequence[int],
    *,
    epochs: int,
) -> list[CellSpec]:
    """One spec per box, each under its own box's watchdog.

    A watchdog belongs to the cell that pays it: muon's cell is 11 s solo where
    the reference's is 3.8 s, so a cap priced from the control kills a healthy
    ladder point (measured 2026-12-07: four update rules read ``timeout`` while
    the reference's own price was charged for them).
    """
    return [
        spec
        for box in boxes
        for spec in _specs(
            config, [box], seeds, epochs=epochs, timeout_s=_timeout(config, epochs, box)
        )
    ]


def _run(
    config: LabConfig,
    store,
    specs: Sequence[CellSpec],
    *,
    refresh: bool = False,
) -> list[CellResult]:
    """Run the specs and append each row; a fix closes defects, not a measure."""
    pending = list(specs) if refresh else store.pending(specs)
    if not pending:
        print(f"nothing to run: {len(specs)} declarations are measured", flush=True)
        return []
    print(
        f"running {len(pending)}/{len(specs)} cells "
        f"({config.workers} workers, {max(spec.epochs for spec in pending)} epochs, "
        f"{config.task})",
        flush=True,
    )
    pool = _warm_pool(config.workers, config.timeout_s or 600.0)
    rows: list[CellResult] = []
    for index, result in enumerate(pool.map(pending), start=1):
        store.append(result)
        rows.append(result)
        print(
            f"  [{index}/{len(pending)}] {result.spec.box.key()} "
            f"{result.status} {_primary(result)}",
            flush=True,
        )
    return rows


def _primary(result: CellResult) -> str:
    if not result.metrics:
        return ""
    for key in ("val_acc", "val_loss", "mean_reward", "accuracy"):
        if key in result.metrics:
            return f"{key}={result.metrics[key]:.4f}"
    return ""


def _ranked(config: LabConfig, store, boxes: Sequence[Box], ruler: str):
    """The measured candidates, best first; an unmeasured box is absent."""
    keys = {box.key() for box in boxes}
    ranked = [
        result
        for result in store.results(task=config.task)
        if result.spec.box.key() in keys and result.score(ruler) is not None
    ]
    ranked.sort(
        key=lambda result: result.score(ruler) or 0.0,
        reverse=_direction(config.task) == "maximize",
    )
    return ranked


def _clears(config: LabConfig, score: float) -> bool:
    """Whether a score clears the task's own bar."""
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    bar = primary_pass_bar(get_task_registry().get(config.task))
    if bar is None:
        return True
    return score > bar.value if bar.direction == "maximize" else score < bar.value


def _best_arm(
    config: LabConfig,
    store,
    box: Box,
    key: str,
    knob: Knob,
    *,
    seed: int,
    epochs: int,
    refresh: bool = False,
) -> tuple[Box, float] | None:
    """One arm's rung 2: its own ladder, its best point above the bar.

    The update axis is centred on the rule's own declared value, two decades
    each way; every other axis walks the range its declaration names. Both are
    clamped to the declared range, because a point the declaration refuses is
    not a measurement of the primitive (TODO127 D19). A declared default is a
    claim, not a measurement: measured 2026-12-07 on digits, five update rules
    sat at chance at their own default (0.01) and reached 0.69-0.88 at 1.0, so
    trusting the default reported the rule as broken.
    """
    from computronium.lab.knobs import clamp
    from computronium.lab.report import metric_for
    from computronium.lab.space import declared_step_size

    if key.partition(".")[0] == "update":
        centre = declared_step_size(getattr(box, "update"))
        if centre:
            lo, hi = clamp(key, centre / 100.0, centre * 100.0)
            values = _points((lo, hi, True), config.ladder_points)
        else:
            values = [box.params_dict().get(key) or 0.01]
    else:
        lo, hi = clamp(key, knob.lo, knob.hi)
        values = _points((lo, hi, knob.log), config.ladder_points)
    candidates = [box.with_(params={key: value}) for value in values]
    _run(
        config,
        store,
        _per_box_specs(config, candidates, [seed], epochs=epochs),
        refresh=refresh,
    )
    ruler = config.metric or metric_for(config.task)
    for result in _ranked(config, store, candidates, ruler):
        if _clears(config, result.score(ruler) or 0.0):
            return result.spec.box, result.score(ruler) or 0.0
    return None


def _arm_move(  # ruff: ignore[too-many-arguments] - the design's own declaration
    config: LabConfig,
    store,
    box: Box,
    knobs: Mapping[str, Knob],
    reference: Box,
    *,
    seed: int,
    epochs: int,
    announce: bool = True,
) -> Box:
    """One move at its own best declared point before the contrast.

    A star inherits the control's knobs, and a knob is not portable across
    primitives: ``update.step_size`` is a gradient-relative lr for euclidean
    and a per-element displacement for adafactor, so the control's 0.1 that
    trains euclidean to 0.861 trains adafactor to 0.083 while adafactor's own
    0.001 reaches 0.919 (measured 2026-12-07, digits/L1/10 epochs). Contrasting
    them at one knob measures the mismatch, not the rule — rung 2 is mandatory
    per arm, so the ladder runs here and the contrast uses each arm's best.

    The move is a job, so it reads the store: a replay of a measured ladder
    returns the same box and spends no cell.
    """
    from computronium.lab.knobs import reads
    from computronium.lab.report import metric_for
    from computronium.lab.space import AXES

    moved = next(
        (axis for axis in AXES if getattr(box, axis) != getattr(reference, axis)),
        None,
    )
    key = next((name for name in knobs if name.partition(".")[0] == moved), None)
    if moved is None or key is None or not reads(key, box):
        return box
    best = _best_arm(config, store, box, key, knobs[key], seed=seed, epochs=epochs)
    if best is None:
        return box
    tuned_box, score = best
    if announce:
        ruler = config.metric or metric_for(config.task)
        print(
            f"arm {box.key()} -> {key}={tuned_box.params_dict().get(key)} "
            f"({ruler}={score:.4f})",
            flush=True,
        )
    return tuned_box


def _tune_arms(  # ruff: ignore[too-many-arguments] - the design's own declaration
    config: LabConfig,
    store,
    boxes: Sequence[Box],
    knobs: Mapping[str, Knob],
    *,
    seed: int,
    epochs: int,
    announce: bool = True,
) -> list[Box]:
    """Every move's best point, in the design's order: the contrast's arms."""
    reference = boxes[0]
    return [
        reference,
        *(
            _arm_move(
                config,
                store,
                box,
                knobs,
                reference,
                seed=seed,
                epochs=epochs,
                announce=announce,
            )
            for box in boxes[1:]
        ),
    ]


def _price(config: LabConfig, epochs: int | None = None, box: Box | None = None):
    """The cell's measured price at the run's own size and box, cached.

    The pilot is measured at the epoch count the run will spend, not at the
    screening budget: extrapolating a per-epoch cost from a one-epoch cell
    misreads a task whose first epoch carries the setup (measured 2026-12-07:
    copy_task's attention geometry costs 19 s/epoch against a 2.4 s/epoch
    feedforward cell, so a watchdog extrapolated from one epoch killed five
    cells that would have finished). The box is part of the key for the same
    reason: attention on digits costs 21 s where the reference costs 4 s, and
    a 2x reference cap kills it at 19 s.

    A box whose pilot cannot complete is a cell to measure, not a reason to
    abort the sweep: an unattended walk records the error row and lets triage
    name the mechanism. Only a completed pilot is cached as a price.
    """
    from computronium.lab import pilot

    run_epochs = epochs or config.epochs
    cell = box or _reference(config)
    prices = pilot.load(config.pilot_path)
    key = (config.task, config.fidelity, run_epochs, cell.key())
    if key in prices:
        return prices[key]
    try:
        measured = pilot.price(
            config.task,
            cell,
            epochs=run_epochs,
            fidelity=config.fidelity,
            device=config.device,
            threads=config.threads,
            batch_limit=config.batch_limit,
            param_budget=config.param_budget,
            pool=_warm_pool(1, 300.0),
        )
    except ValueError as exc:
        print(
            f"pilot {cell.key()}: {exc}; the cell runs at the fallback "
            f"watchdog {FALLBACK_WATCHDOG_S:g} s and records its own row",
            flush=True,
        )
        return pilot.Price(
            task=config.task,
            fidelity=config.fidelity,
            epochs=run_epochs,
            startup_s=0.0,
            cell_s=FALLBACK_WATCHDOG_S / pilot.WATCHDOG_MULTIPLE,
            box=cell.key(),
            measured=False,
        )
    prices[key] = measured
    pilot.save(config.pilot_path, list(prices.values()))
    return measured


def _timeout(
    config: LabConfig, epochs: int | None = None, box: Box | None = None
) -> float:
    if config.timeout_s is not None:
        return config.timeout_s
    return _price(config, epochs, box).watchdog_for(
        epochs or config.epochs, workers=config.workers
    )


def _write_report(
    config: LabConfig,
    store,
    task: str | None = None,
    rung: int | None = None,
) -> str:
    from computronium.lab.report import render

    target = task or config.task
    text = render(
        store.results(task=target),
        target,
        _reference(config),
        metric=config.metric,
        store=store,
        rung=rung,
    )
    config.report_path.parent.mkdir(parents=True, exist_ok=True)
    config.report_path.write_text(text, encoding="utf-8")
    return text


def _queue_defects(
    config: LabConfig, store, rows: Sequence[CellResult], rung: int
) -> int:
    """Record every work row's triage in the ledger, once per box.

    The judge is part of the loop, not a separate command: a star or a
    campaign cycle that only prints its triage leaves the ledger empty,
    and the page's "open defects" is a stale zero (measured 2026-12-09: a
    `digits` campaign cycle spent 25 cells and queued none).
    """
    from computronium.lab.defects import Defect, record
    from computronium.lab.triage import seed_set, triage

    grouped: dict[tuple[str, Box], list[CellResult]] = {}
    for result in rows:
        grouped.setdefault((result.spec.task, result.spec.box), []).append(result)
    queued = 0
    for (task, box), measured in grouped.items():
        if seed_set(rows, task, box) is not None:
            continue
        for result in measured:
            verdict = triage(result, rung=rung)
            if not verdict.is_work:
                continue
            record(
                store,
                Defect(
                    task=result.spec.task,
                    box=result.spec.box.to_dict(),
                    cause=result.status,
                    mechanism=verdict.mechanism or verdict.reason,
                    probe=verdict.probe or "",
                    test=verdict.test or "",
                ),
            )
            queued += 1
    return queued


def _print_triage(rows: Sequence[CellResult], rung: int) -> None:
    from computronium.lab.triage import seed_set, triage

    print("\n| box | status | triage | mechanism | probe |", flush=True)
    print("|---|---|---|---|---|", flush=True)
    grouped: dict[tuple[str, Box], list[CellResult]] = {}
    for result in rows:
        grouped.setdefault((result.spec.task, result.spec.box), []).append(result)
    for (task, box), measured in grouped.items():
        unstable = seed_set(rows, task, box)
        if unstable is not None:
            print(
                f"| {box.key()} | unstable | unstable | {unstable.reason[:60]} | |",
                flush=True,
            )
            continue
        for result in measured:
            verdict = triage(result, rung=rung)
            mechanism = verdict.mechanism or ""
            probe = verdict.probe or ""
            print(
                f"| {result.spec.box.key()} | {result.status} | {verdict.kind} | "
                f"{mechanism[:60]} | {probe[:60]} |",
                flush=True,
            )


def _run_preflight(args: argparse.Namespace) -> int:
    from computronium.lab.cell import CellSpec
    from computronium.lab.rungs import wiring
    from computronium.lab.space import seed_plan

    config = _config(args)
    failures: list[str] = []
    try:
        from computronium.experiment.registry.task_registry import get_task_registry

        spec = get_task_registry().get(config.task)
        if spec.primary_objective in {
            objective.name for objective in spec.unmeasured_objectives()
        }:
            failures.append(
                f"the primary objective {spec.primary_objective!r} is unmeasured"
            )
    except Exception as exc:  # ruff: ignore[blind-except] - the preflight names it
        failures.append(f"task {config.task}: {exc}")
    try:
        config.store.parent.mkdir(parents=True, exist_ok=True)
        probe = config.store.parent / ".lab_preflight"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        failures.append(f"store {config.store}: {exc}")
    if failures:
        print("PREFLIGHT: REFUSED")
        for failure in failures:
            print(f"  {failure}")
        return 1
    cell = CellSpec(
        box=_reference(config),
        task=config.task,
        seed=seed_plan(config.seed, 1)[0],
        epochs=2,
        fidelity=config.fidelity,
        batch_limit=1,
        param_budget=config.param_budget,
        device=config.device,
        threads=config.threads,
        timeout_s=config.timeout_s or 300.0,
    )
    answer = wiring(cell)
    print(f"PREFLIGHT: {'READY' if answer.wired else 'DEFECT'}")
    print(f"  box: {cell.box.key()} task={config.task}")
    print(f"  {_primary(answer.result) or answer.result.error or 'no metric'}")
    for failure in answer.failures:
        print(f"  defect: {failure}")
    return 0 if answer.wired else 1


def _run_cell(args: argparse.Namespace) -> int:
    """Measure a declared box as declared: one row per box per seed.

    A knob walks a float the schema declares; ``lattice_dims`` is a tuple,
    so it has no knob and no ladder (``knobs.declared`` skips it). The cell
    is the declared box itself, measured at the run's budget, so a dimension
    that is not a float is still a measured point.
    """
    import json

    from computronium.lab.space import Box
    from computronium.lab.store import Store

    config = _config(args)
    boxes = [Box.from_dict(json.loads(text)) for text in args.box or ()]
    if not boxes:
        print("cell: --box names the declared box to measure")
        return 2
    rows = _run(
        config,
        Store(config.store),
        _per_box_specs(
            config, boxes, _seeds(config), epochs=args.epochs or config.epochs
        ),
    )
    for row in rows:
        print(f"{row.spec.box.key()} {row.status} {_primary(row)}")
    _print_triage(rows, rung=2)
    return 0


def _run_probe(args: argparse.Namespace) -> int:
    from computronium.lab.cell import CellSpec
    from computronium.lab.defects import Defect, record
    from computronium.lab.rungs import compatibility_rule, wiring
    from computronium.lab.space import seed_plan
    from computronium.lab.store import Store
    from computronium.lab.triage import triage

    config = _config(args)
    store = Store(config.store)
    reference = _reference(config)
    seed = seed_plan(config.seed, 1)[0]
    base = {
        "box": reference,
        "task": config.task,
        "seed": seed,
        "fidelity": config.fidelity,
        "batch_limit": 1,
        "param_budget": config.param_budget,
        "device": config.device,
        "threads": config.threads,
        "timeout_s": config.timeout_s or 300.0,
    }
    refusal = compatibility_rule(CellSpec(**base, epochs=2))
    if refusal is not None:
        print(f"probe: the declared space refuses this box: {refusal}")
        return 1
    answer = wiring(CellSpec(**base, epochs=2))
    store.append(answer.result)
    print(f"rung 0: {'wired' if answer.wired else 'DEFECT'}")
    for failure in answer.failures:
        print(f"  defect: {failure}")
    if not answer.wired:
        verdict = triage(answer.result, rung=0, error_blind=answer.error_blind)
        record(
            store,
            Defect(
                task=config.task,
                box=reference.to_dict(),
                cause=answer.result.status,
                mechanism=verdict.mechanism or "rung 0",
                probe=verdict.probe or "",
                test=verdict.test or "",
            ),
        )
        return 1
    train = CellSpec(**base, epochs=config.epochs)
    result = _run(config, store, [train])
    if result:
        _print_triage(result, rung=1)
    _write_report(config, store, rung=1)
    return 0


def _points(knob: tuple[float, float, bool], n: int) -> list[float]:
    """n points across the knob's range, geometric when the knob is log."""
    lo, hi, log = knob
    if n <= 1:
        return [lo]
    if log:
        return [lo * (hi / lo) ** (index / (n - 1)) for index in range(n)]
    return [lo + (hi - lo) * index / (n - 1) for index in range(n)]


def _run_ladder(args: argparse.Namespace) -> int:
    from computronium.lab.space import seed_plan
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    name, knob = _one_knob(_knobs(args, config, axes=("update",)), "update")
    values = _points((knob.lo, knob.hi, knob.log), config.ladder_points)
    seed = seed_plan(config.seed, 1)[0]
    boxes = [_reference(config).with_(params={name: value}) for value in values]
    rows = _run(
        config, store, _per_box_specs(config, boxes, [seed], epochs=config.epochs)
    )
    if not rows:
        rows = [
            result
            for result in store.results(task=config.task)
            if result.spec.seed == seed
            and result.spec.box.key() in {box.key() for box in boxes}
        ]
    from computronium.lab.report import metric_for

    ruler = config.metric or metric_for(config.task)
    ranked = sorted(
        (row for row in rows if row.score(ruler) is not None),
        key=lambda row: row.score(ruler) or 0.0,
        reverse=_direction(config.task) == "maximize",
    )
    if not ranked:
        print("ladder: no point measured; the ladder cannot decide")
        return 1
    best = ranked[0]
    confirmation = seed_plan(config.seed, 1, confirmation=True)[0]
    confirm_spec = _per_box_specs(
        config, [best.spec.box], [confirmation], epochs=config.epochs
    )[0]
    _run(config, store, [confirm_spec])
    print(
        f"ladder: best {name}={best.spec.box.params_dict().get(name)} "
        f"{ruler}={best.score(ruler):.4f} (confirm seed {confirmation})",
        flush=True,
    )
    _print_triage([best], rung=2)
    _write_report(config, store, rung=2)
    return 0


def _direction(task: str) -> str:
    from computronium.lab.report import direction_for

    return direction_for(task)


def _run_star(args: argparse.Namespace) -> int:
    from computronium.lab.space import star
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    reference = _tune_reference(config, store)
    levels = _levels(config, config.task)
    boxes = star(reference, levels)
    seeds = _seeds(config)
    epochs = _star_epochs(config)
    boxes = _tune_arms(
        config,
        store,
        boxes,
        _knobs(argparse.Namespace(knob=None), config, axes=("update",)),
        seed=seeds[0],
        epochs=epochs,
    )
    rows = _run(
        config,
        store,
        _per_box_specs(config, boxes, seeds, epochs=epochs),
    )
    _queue_defects(config, store, rows, rung=3)
    _print_triage(rows, rung=3)
    print(_write_report(config, store, rung=3))
    return 0


def _ledger(store: Path, named: Sequence[Path] | None) -> list[Path]:
    """The stores a claim's guard reads: the ledger, else the store's siblings.

    A pair measured in another store is post-hoc for a margin written now, and
    the page reads every store it is given. A guard that reads only the claim's
    own store passes a pair the page refuses (W9), so the default is the
    store's directory and ``--ledger`` names the rest.

    A first claim's store has no directory yet: the default reads nothing
    rather than the missing path, which SQLite refuses (TODO134 round 1). A
    named ledger that names nothing is refused, because a guard that skips a
    misnamed ledger is the W9 defect again.

    Raises:
        ValueError: A named ledger is neither a store nor a directory.
    """
    roots = [Path(item) for item in named] if named else [Path(store).parent]
    paths: list[Path] = [Path(store)]
    for root in roots:
        if root.is_dir():
            paths += sorted(root.glob("*.sqlite3"))
        elif root.is_file():
            paths.append(root)
        elif named:
            msg = f"{root} is not a store or a directory of stores"
            raise ValueError(msg)
    return list(dict.fromkeys(paths))


def _run_claim(args: argparse.Namespace) -> int:
    from computronium.lab import registration
    from computronium.lab.space import seed_plan
    from computronium.lab.store import Store

    config = _config(args)
    if config.registration is None:
        print("claim: --registration names the committed pre-registration")
        return 2
    reg = registration.load(config.registration)
    if config.task not in {reg.task, reg.replicate}:
        print(
            f"claim: the registration is for {reg.task!r} "
            f"(replicate {reg.replicate!r}), not {config.task!r}"
        )
        return 2
    local = config.model_copy(update={"task": config.task})
    store = Store(config.store)
    try:
        ledger = _ledger(config.store, args.ledger)
    except ValueError as error:
        print(f"claim: ledger: {error}")
        return 2
    guard = [row for path in ledger for row in Store(path).results(task=config.task)]
    if registration.post_hoc(reg, guard, task=config.task):
        print(
            "claim: REFUSED: a cell for these arms predates the registration in "
            f"the ledger ({len(ledger)} store(s)); a post-hoc margin cannot "
            "carry a claim"
        )
        return 1
    seeds = seed_plan(config.seed, reg.n_max)
    _run(
        local,
        store,
        _per_box_specs(
            local,
            [reg.reference_box(), reg.treatment_box()],
            seeds,
            epochs=_star_epochs(local),
        ),
    )
    measured = registration.contrast(reg, store.results(task=config.task), config.task)
    if measured is None:
        print("claim: no paired seed measured both arms")
        return 1
    print(json.dumps(measured.to_dict(), indent=2))
    gate = registration.gate(reg, config.task)
    print(f"claim: {gate} on {config.task}")
    moved = registration.moved_reference(reg, measured)
    if moved is not None:
        _save_reference(local, moved)
    licensed = local.model_copy(update={"reference": reg.reference_box().to_dict()})
    print(_write_report(licensed, store, rung=3))
    return 0 if measured.verdict == "claim" else 1


def _pilot_prices(config: LabConfig) -> dict[str, float]:
    """Each priced task's cheapest measured cell at the run's own budget.

    A price belongs to a box, not a task, so the cheapest box's walltime is
    the task's price: the first cycle spends the cheapest cell it can, and
    an unpriced task sorts after every priced one (``schedule``).
    """
    from computronium.lab import pilot

    costs: dict[str, float] = {}
    for price in pilot.load(config.pilot_path).values():
        cost = price.walltime_for(config.epochs)
        costs[price.task] = min(costs.get(price.task, cost), cost)
    return costs


def _sec_tasks(args: argparse.Namespace, config: LabConfig, store) -> list[str]:
    """The atlas's task order: an untouched task leads, the census is the set.

    ``--task`` names one subject; ``--tasks`` names the set the atlas orders.
    With neither, the atlas reads the store's own census, and the registry is
    the first cycle's breadth. The order is the atlas's, never the flag's.
    """
    from computronium.experiment.registry.task_registry import get_task_registry
    from computronium.lab.schedule import coverage, coverage_schedule

    if args.task:
        return [config.task]
    available = (
        list(config.tasks)
        if config.tasks
        else sorted({result.spec.task for result in store.results()})
        or list(get_task_registry().task_ids())
    )
    return [
        task
        for task, _ in coverage_schedule(
            coverage(store), available, prices=_pilot_prices(config)
        )
    ]


def _claim_detail(
    reg: Registration | None, rows: Sequence[CellResult], task: str
) -> str:
    """The claim's own numbers, named in its row: CI, p, MDE and n."""
    from computronium.lab.registration import contrast

    measured = contrast(reg, rows, task) if reg is not None else None
    if measured is None or measured.effect is None:
        return ""
    return (
        f"{measured.effect:+.4f} [{measured.lo:+.4f}, {measured.hi:+.4f}], "
        f"p={measured.p_value:.4f}, MDE {measured.mde:.4f}, n={measured.n}"
        if measured.lo is not None
        and measured.hi is not None
        and measured.p_value is not None
        and measured.mde is not None
        else f"effect {measured.effect:+.4f}, n={measured.n}"
    )


def _sec_settle(
    question: Question,
    rows: Sequence[CellResult],
    store: Store,
    task: str,
    reg: Registration | None,
    open_before: set[str],
) -> Learning:
    """Run one question's rung and settle it; a crash is a refused row."""
    from computronium.lab import sec
    from computronium.lab.defects import open_defects

    failure: str | None = None
    try:
        code = 0 if question.free else main(question.argv)
    except Exception as exc:  # ruff: ignore[blind-except] - the round names its failure; the log is not the crash site
        code, failure = 2, f"{type(exc).__name__}: {exc}"
    after = store.results(task=task)
    if failure is not None:
        return sec.Learning(
            question.decision,
            question.rung,
            "refused",
            "refused",
            f"the round did not run: {failure}",
            0,
        )
    closed = len(open_before - {item.key for item in open_defects(store, task=task)})
    return sec.settle(
        question,
        rows,
        after,
        closed=closed,
        code=code,
        detail=_claim_detail(reg, after, task) if question.rung == 3 else "",
    )


def _run_sec(args: argparse.Namespace) -> int:
    """Run the SEC loop: decide, climb the cheapest rung, triage, record."""
    from computronium.lab import registration, sec
    from computronium.lab.defects import all_defects, open_defects
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    log = Path(args.log) if args.log else Path(config.store).parent / "sec.log"
    known = registration.load_all(
        config.registration.parent if config.registration else registration.DEFAULT_ROOT
    )
    level = args.level[0] if args.level else ""
    learned: list[sec.Learning] = []
    for _ in range(args.rounds or 1):
        answered = sec.answered(log)
        for task in _sec_tasks(args, config, store):
            rows = store.results(task=task)
            reg = (
                registration.load(config.registration)
                if config.registration is not None
                else next(
                    (item for item in known if task in {item.task, item.replicate}),
                    None,
                )
            )
            question = sec.decide(
                rows,
                all_defects(store, task=task),
                config.store,
                task,
                level=level,
                skip=answered,
                reference=_reference(config.model_copy(update={"task": task})),
                registration=reg,
            )
            if question is not None:
                break
        else:
            print("sec: nothing to decide; the atlas is covered")
            break
        print(f"sec: DECIDE rung {question.rung}: {question.decision}")
        open_before = {item.key for item in open_defects(store, task=task)}
        learning = _sec_settle(question, rows, store, task, reg, open_before)
        learned.append(learning)
        print(learning.to_row())
        sec.record(log, learning)
        if learning.verdict == "defect":
            print("sec: FIX first; a defective box is not a comparison")
            break
        if learning.verdict == "refused":
            print("sec: the batch refused; the next round prices the next batch")
    if not learned:
        return 1
    print(f"sec: {len(learned)} round(s) recorded in {log}")
    return 0


def _study_name(task: str, store: Path, knobs: Mapping[str, Knob | Choice]) -> str:
    """The study's name: its space, never only its task.

    A study is bound to its distributions. A changed choice set (``--space``,
    ``--limit``) is a new study, so the sampler never reads a trial whose
    value the current choices do not contain (measured: ``'optical' not in
    ('analog', 'complex')``).
    """
    import hashlib

    parts = [
        f"{name}={','.join(knob.values)}"
        if isinstance(knob, Choice)
        else f"{name}={knob.lo}:{knob.hi}:{knob.log}"
        for name, knob in sorted(knobs.items())
    ]
    digest = hashlib.sha256("|".join(parts).encode()).hexdigest()[:8]
    return f"{task}-{store.stem}-{digest}"


def _tunable_box(
    store, task: str, prefix: str, metric: str | None
) -> tuple[Box, dict[str, float]]:
    """The store's best measured box at the prefix, and its numeric knobs.

    The axis walk finds the legal box; TPE tunes the knobs on that box, not
    on the declared reference (measured 2026-12-11: the walk's 0.9806 box is
    a different rule, and the reference's numeric search reached 0.9278).
    """
    from computronium.lab.report import direction_for, metric_for

    ruler = metric or metric_for(task)
    rows = [
        row
        for row in store.results(task=task)
        if row.status == "ok" and row.spec.box.key().startswith(prefix)
    ]
    scored = [row for row in rows if row.score(ruler) is not None]
    if not scored:
        msg = f"--tune {prefix!r} names no measured {ruler} box on {task!r}"
        raise ValueError(msg)

    def key(row) -> float:
        return row.score(ruler) or 0.0

    best = (
        max(scored, key=key)
        if direction_for(task) == "maximize"
        else min(scored, key=key)
    )
    return best.spec.box, dict(best.spec.box.params_dict())


def _run_search(args: argparse.Namespace) -> int:
    from computronium.lab.search import SearchPlan, search
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    knobs = (
        _space_knobs(args, config)
        if getattr(args, "space", False)
        else _knobs(args, config)
    )
    reference = _reference(config)
    warm_start = None
    if args.tune:
        tuned, params = _tunable_box(store, config.task, args.tune, config.metric)
        reference = tuned
        warm_start = {name: value for name, value in params.items() if name in knobs}
    report = search(
        config.task,
        reference,
        knobs,
        SearchPlan(
            trials=config.trials,
            workers=config.workers,
            epochs=config.epochs,
            fidelity=config.fidelity,
            seed=config.seed,
            timeout_s=_timeout(config, config.epochs),
            threads=config.threads,
            batch_limit=config.batch_limit,
            param_budget=config.param_budget,
            metric=config.metric,
            promotion_epochs=config.promotion_epochs,
            storage=f"sqlite:///{config.store.with_name('study.sqlite3')}",
            study_name=_study_name(config.task, config.store, knobs),
            warm_start=warm_start,
        ),
        on_cell=store.append,
    )
    print(
        f"search: {report.trials} trials, best {report.best_score} "
        f"at {report.metric} ({report.direction})",
        flush=True,
    )
    print(_write_report(config, store, rung=4))
    return 0


def _run_pilot(args: argparse.Namespace) -> int:
    from computronium.lab import pilot

    config = _config(args)
    measured = pilot.price(
        config.task,
        _reference(config),
        epochs=config.epochs,
        fidelity=config.fidelity,
        device=config.device,
        threads=config.threads,
        batch_limit=config.batch_limit,
        param_budget=config.param_budget,
        pool=_warm_pool(1, 300.0),
    )
    pilot.save(config.pilot_path, [*pilot.load(config.pilot_path).values(), measured])
    print(
        f"pilot: startup {measured.startup_s:.2f} s + {measured.cell_s:.2f} s "
        f"at {measured.epochs} epochs; watchdog "
        f"{measured.watchdog_for(measured.epochs):.2f} s ({config.pilot})"
    )
    return 0


def _run_triage(args: argparse.Namespace) -> int:
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    rows = store.results(task=config.task)
    if not rows:
        print(f"triage: no cells for {config.task!r}")
        return 0
    queued = _queue_defects(config, store, rows, rung=3)
    _print_triage(rows, rung=3)
    print(
        f"\ntriage: {queued} work row(s) queued; "
        "defects stay open until a fix's lock and retest pass"
    )
    return 0


def _law_moves(declarations: Sequence[str]) -> dict[str, str]:
    """The declared mechanism: one or more axis moves, or a refusal.

    A law fix names one axis; a mechanism names the crossing its claim needs
    (W5's ``geometry=attention x substrate=analog``). Each axis is named
    once: a repeated axis is one move written twice, not a mechanism.
    """
    from computronium.lab.space import AXES

    moves: dict[str, str] = {}
    for declaration in declarations:
        axis, _, level = declaration.partition(":")
        if axis not in AXES or not level:
            msg = f"--level needs one of {AXES} and a value, got {declaration!r}"
            raise ValueError(msg)
        if axis in moves:
            msg = f"--level names {axis!r} twice; a mechanism moves each axis once"
            raise ValueError(msg)
        moves[axis] = level
    return moves


def _move_label(moves: Mapping[str, str]) -> str:
    """The declared mechanism as one label; empty is the declared point."""
    if not moves:
        return "the declared point"
    return " x ".join(f"{axis}={level}" for axis, level in moves.items())


def _select_defects(
    defects: Sequence[Defect], selected: Sequence[str] | None
) -> list[Defect]:
    """The named open defects; a prefix must name exactly one, or refuse.

    A law fix spends cells on every arm it reads, so an unnamed selection is
    the whole queue. A screen names its arms by the defect that proves them,
    and a prefix that matches none or several is refused before a cell runs:
    a typo must not silently price the task.
    """
    if not selected:
        return list(defects)
    chosen: list[Defect] = []
    for prefix in dict.fromkeys(selected):
        matches = [defect for defect in defects if defect.key.startswith(prefix)]
        if len(matches) != 1:
            named = ", ".join(defect.key for defect in matches) or "none"
            msg = f"--defect {prefix!r} names {len(matches)} open defects: {named}"
            raise ValueError(msg)
        if matches[0] not in chosen:
            chosen.append(matches[0])
    return chosen


def _law_arms(
    defects: Sequence[Defect], moves: Mapping[str, str], reference: Box
) -> dict[str, tuple[Box, list[Defect]]]:
    """The open arms, grouped by moved box (``defects.law_arms``)."""
    from computronium.lab.defects import law_arms

    return law_arms(defects, moves, reference)


def _retests(rows: Sequence[CellResult], moved: Box, since: str) -> list[CellResult]:
    """The rows at the moved box that postdate the defect: its evidence.

    A row measured before the defect existed is not its repair, so it is
    not its evidence either: an arm closed on a predating row is the false
    close the audit reopens (measured 2026-12-09). A seed whose primary
    row predates the defect is covered by the confirmation plan instead
    (``_evidence``), because the store is resumable by cell key and the
    same key cannot be re-measured.
    """
    return [row for row in rows if row.spec.box == moved and row.created > since]


def _missing_seeds(
    rows: Sequence[CellResult], moved: Box, since: str, seeds: set[int]
) -> tuple[int, ...]:
    """The primary seeds at the moved box with no row after the defect."""
    covered = {
        row.spec.seed for row in _retests(rows, moved, since) if row.spec.seed in seeds
    }
    return tuple(seed for seed in sorted(seeds) if seed not in covered)


def _evidence(
    rows: Sequence[CellResult], moved: Box, since: str, seeds: set[int]
) -> tuple[list[CellResult], tuple[int, ...]]:
    """The evidence at a moved box: the primary plan, else its confirmation.

    A box whose primary seed predates the defect is re-sampled on the
    confirmation plan (`space.seed_plan(confirmation=True)`): a new seed is
    a new sample, not a rerun of the key the store already holds. The
    closure reads only the confirmation rows then; the primary rows stay
    the ladder's evidence, not this fix's.
    """
    from computronium.lab.space import seed_plan

    missing = _missing_seeds(rows, moved, since, seeds)
    retests = _retests(rows, moved, since)
    primary = [row for row in retests if row.spec.seed in seeds]
    if not missing:
        return primary, ()
    confirmation = set(seed_plan(0, len(seeds), confirmation=True))
    return [row for row in retests if row.spec.seed in confirmation], missing


def _run_law(args: argparse.Namespace) -> int:  # ruff: ignore[too-many-locals] - one lane, one table
    """Move the selected arms' law and close what their retests clear.

    A ladder point below the task's best point is not closed by its own
    retune: the same box returns the same score, and ``_passes`` refuses it.
    The fix is the law: the arm's box moved on one or more declared axes
    (V6's ``geometry=attention``; W5's crossing), retested on every seed at
    the moved box. Without ``--level`` the mechanism is the task's declared
    point, so the whole queue is one question. The closure names the moved
    row (``defects.law_fix``), so the ledger reads the law it moved to.
    ``--defect`` names the arms a screen prices; without it the command
    reads the task's whole queue.
    """
    from computronium.lab.defects import law_fix, open_defects
    from computronium.lab.space import seed_plan
    from computronium.lab.store import Store

    config = _config(args)
    try:
        moves = _law_moves(args.level or ())
    except ValueError as exc:
        print(f"law: REFUSED: {exc}")
        return 2
    store = Store(config.store)
    try:
        selected = _select_defects(
            [
                defect
                for defect in open_defects(store, task=config.task)
                if defect.cause == "ok"
            ],
            args.defect,
        )
    except ValueError as exc:
        print(f"law: REFUSED: {exc}")
        return 2
    arms = _law_arms(
        selected, moves, _reference(config.model_copy(update={"task": config.task}))
    )
    if not arms:
        print(f"law: no open defect moves on {_move_label(moves)}")
        return 1
    moved = [box for box, _ in arms.values()]
    seeds = set(_seeds(config))
    epochs = _star_epochs(config)
    _run(config, store, _per_box_specs(config, moved, _seeds(config), epochs=epochs))
    keys = {box.key() for box in moved}
    rows = [
        row for row in store.results(task=config.task) if row.spec.box.key() in keys
    ]
    confirmation = [
        box
        for box, defects in arms.values()
        if _missing_seeds(rows, box, max(item.created for item in defects), seeds)
    ]
    if confirmation:
        fresh = seed_plan(config.seed, len(seeds), confirmation=True)
        _run(config, store, _per_box_specs(config, confirmation, fresh, epochs=epochs))
        rows = [
            row for row in store.results(task=config.task) if row.spec.box.key() in keys
        ]
    closed = 0
    print("| arm | seeds | cleared | closed |")
    print("|---|---:|---:|---:|")
    for box, defects in arms.values():
        since = max(defect.created for defect in defects)
        retests, missing = _evidence(rows, box, since, seeds)
        if len(retests) != len(seeds):
            print(
                f"| {box.key()} | {len(retests)} | 0 | 0 | "
                f"seed(s) {sorted(missing)} predate the defect: the lane "
                "cannot close it"
            )
            continue
        count = law_fix(
            store,
            defects[0].task,
            [defect.box for defect in defects],
            moved=box,
            retests=retests,
        )
        closed += count
        cleared = sum(1 for row in retests if row.clears())
        print(f"| {box.key()} | {len(retests)} | {cleared} | {count} |")
    left = len(open_defects(store, task=config.task))
    print(
        f"law: {len(arms)} arm(s) at {_move_label(moves)}, {len(rows)} cell(s), "
        f"{closed} closed, {left} open",
        flush=True,
    )
    return 0


def _run_defects(args: argparse.Namespace) -> int:
    from computronium.lab.defects import open_defects
    from computronium.lab.store import Store
    from computronium.lab.triage import seed_set

    config = _config(args)
    # The ledger lists every task unless the flag names one: the command's
    # step 0 must not read the config's default task and report an empty
    # queue on a ledger with 81 open defects (measured 2026-12-10).
    store = Store(config.store)
    defects = open_defects(store, task=args.task)
    if not defects:
        print("no open defects")
        return 0
    by_task: dict[str, list[Defect]] = {}
    for defect in defects:
        by_task.setdefault(defect.task, []).append(defect)
    print("| task | mechanism | arms | probe | test |")
    print("|---|---|---:|---|---|")
    for task, group in sorted(by_task.items()):
        local = config.model_copy(update={"task": task})
        reference = _reference(local)
        unstable = seed_set(store.results(task=task), task, reference)
        if unstable is not None:
            print(
                f"| {task} | `{reference.key()}` | {len(group)} | "
                f"unstable: {unstable.reason[:50]} | the store |"
            )
            continue
        arms = _law_arms(group, {}, reference)
        if not arms:
            print(
                f"| {task} | `{reference.key()}` | {len(group)} | "
                "the declared point: no law move | the store |"
            )
            continue
        for box, arm_defects in arms.values():
            held = (
                "the store"
                if any(defect.cause == "ok" for defect in arm_defects)
                else f"`{arm_defects[0].test}`"
            )
            print(
                f"| {task} | `{box.key()}` | {len(arm_defects)} | "
                f"`{arm_defects[0].probe}` | {held} |"
            )
    return 0


def _campaign_star(
    config: LabConfig, store, task: str, *, deadline: float | None = None
) -> None:
    """One scheduled task's experiments, stopping at the budget's job edge.

    The store holds every finished cell, so a star that stops at the
    budget continues from its next unmeasured job on the next pass.
    """
    import time

    for _name, job in _cycle_jobs(config, store, task):
        if deadline is not None and time.monotonic() >= deadline:
            return
        job()


def _cycle_jobs(
    config: LabConfig, store, task: str
) -> Iterator[tuple[str, Callable[[], None]]]:
    """One task's experiments in order: the tune, one per arm, one judge
    per arm, then the page.

    Each job saves its cells to the store and reads the store for what is
    already measured. A job that raises is logged by the campaign, and the
    next task starts; the store is the checkpoint.
    """
    from computronium.lab.space import star

    local = config.model_copy(update={"task": task})
    knobs = _knobs(argparse.Namespace(knob=None), local, axes=("update",))
    seeds = _seeds(local)
    epochs = _star_epochs(local)

    def tune() -> None:
        _tune_reference(local, store)

    yield "tune", tune

    reference = _reference(local)
    boxes = star(reference, _levels(local, task))
    for box in boxes[1:]:

        def move(box: Box = box) -> None:
            _arm_move(
                local,
                store,
                box,
                knobs,
                reference,
                seed=seeds[0],
                epochs=epochs,
            )

        yield f"arm:{box.key()}", move

    for box in (reference, *boxes[1:]):

        def retest(box: Box = box) -> None:
            tuned = _arm_move(
                local,
                store,
                box,
                knobs,
                reference,
                seed=seeds[0],
                epochs=epochs,
                announce=False,
            )
            rows = _run(
                local, store, _per_box_specs(local, [tuned], seeds, epochs=epochs)
            )
            _queue_defects(local, store, rows, rung=3)

        yield f"judge:{box.key()}", retest

    def judge() -> None:
        print(_write_report(local, store, task=task, rung=3))

    yield "judge", judge


def _campaign_run(config: LabConfig, store, rows: Sequence[tuple[str, str]]) -> int:
    """Run each task's experiments until the budget expires.

    A task's star is the experiments; a cycle is not a timing unit. A star
    that raises is logged, and the next task starts. The store is the
    checkpoint and SQLite is the lock: a cell already measured is skipped.
    """
    import time
    import traceback
    from datetime import UTC, datetime

    hours = config.hours or 0.0
    deadline = time.monotonic() + hours * 3600.0 if hours else None
    errors = 0
    last_error = ""
    error_path = config.store.with_name("errors.log")
    while True:
        progressed = False
        for task, _reason in rows:
            if deadline is not None and time.monotonic() >= deadline:
                break
            local = config.model_copy(update={"task": task, "store": config.store})
            before = len(store.results())
            try:
                _campaign_star(local, store, task, deadline=deadline)
            except Exception as exc:  # ruff: ignore[blind-except] - one task's error is reported, not fatal
                errors += 1
                last_error = f"{task}: {exc!r}"
                print(f"campaign: {last_error}", flush=True)
                error_path.parent.mkdir(parents=True, exist_ok=True)
                with error_path.open("a", encoding="utf-8") as handle:
                    handle.write(f"--- {task} at {datetime.now(UTC).isoformat()}\n")
                    handle.write(traceback.format_exc())
                    handle.write("\n")
            progressed = progressed or len(store.results()) > before
        if deadline is None or time.monotonic() >= deadline:
            break
        if not progressed:
            time.sleep(1.0)
    from computronium.lab.schedule import declared_hours

    path = config.store.with_name("campaign.md")
    declared = (declared_hours(path, 0.0) if path.is_file() else 0.0) + hours
    page = _campaign_page(
        config, rows, store, errors=errors, last_error=last_error, declared=declared
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    print(page, end="")
    return 0


def _budget(config: LabConfig, declared: float | None) -> str:
    """The campaign's spend: this run's hours, cumulative when a page exists.

    A second campaign's page names the store's whole declared spend: 0.1 h
    beside the first run's 1.0 h is 1.1 h, and a header that read only the
    last declaration captioned 3150 cells "over 0.1 h" (2026-12-11).
    """
    if not config.hours:
        return "one pass"
    if declared is None or declared == config.hours:
        return f"{config.hours:g} h"
    return f"{declared:g} h declared ({config.hours:g} h this run)"


def _campaign_page(
    config: LabConfig,
    rows: Sequence[tuple[str, str]],
    store,
    *,
    errors: int,
    last_error: str,
    declared: float | None = None,
) -> str:
    """The campaign's page: cells, open defects, timeout rows and errors.

    A timeout spends a chunk and appends no cell key, so the page names it
    as a timeout and never as a cycle closed (V9).
    """
    from computronium.lab.defects import open_defects

    opened = open_defects(store)
    timeouts = sum(1 for defect in opened if "watchdog" in defect.mechanism)
    lines = [
        f"# Campaign: {len(rows)} task(s), {_budget(config, declared)}",
        "",
        "- schedule: " + ", ".join(f"{task} ({reason})" for task, reason in rows),
        f"- cells: {len(store.results())}; open defects: {len(opened)}",
        f"- timeouts: {timeouts}; a timeout appends no cell key",
        f"- errors: {errors}" + (f"; last: {last_error}" if last_error else ""),
    ]
    return "\n".join(lines) + "\n"


def _run_campaign(args: argparse.Namespace) -> int:
    from computronium.experiment.registry.task_registry import get_task_registry
    from computronium.lab.schedule import coverage, coverage_schedule
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    candidates = _check_tasks(config.tasks or list(get_task_registry().task_ids()))
    rows = coverage_schedule(
        coverage(store),
        candidates,
        prices=_pilot_prices(config),
        limit=config.campaign_tasks,
    )
    tasks = tuple(task for task, _ in rows)
    print(
        "campaign: "
        + ", ".join(f"{task} ({reason})" for task, reason in rows)
        + " (most in need first)",
        flush=True,
    )
    if args.hours:
        if not config.hours or not tasks:
            print("campaign: needs a budget (--hours) and a task")
            return 2
        return _campaign_run(config, store, rows)
    for task, _reason in rows:
        if len(store.results()) >= config.campaign_cells:
            print(f"campaign: cell budget {config.campaign_cells} reached")
            break
        _campaign_star(config, store, task)
    return 0


def _query_table(args: argparse.Namespace, config: LabConfig, store) -> str:
    """One of the query's tables, in md/json/csv: no cell is spent."""
    from computronium.lab.report import (
        effect_tensor,
        profiles,
        render_profiles,
        render_tensor,
    )

    results = store.results()
    tasks = _check_tasks(config.tasks or sorted({row.spec.task for row in results}))
    references = {
        task: _reference(config.model_copy(update={"task": task})) for task in tasks
    }
    table = "markdown" if args.format in {None, "md"} else args.format
    if args.table == "profiles":
        return render_profiles(
            profiles(results, tasks, references, config.metric), format=table
        )
    return render_tensor(
        effect_tensor(results, tasks, references, config.metric), tasks, format=table
    )


def _run_report(args: argparse.Namespace) -> int:
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    if args.format in {None, "md"} and not args.table:
        print(_write_report(config, store))
        return 0
    if not store.results():
        print(f"report: no cells in {config.store} to query")
        return 1
    print(_query_table(args, config, store))
    return 0


def _fresh_cell(config: LabConfig, store: Store, defect: Defect) -> CellResult | None:
    """One fresh cell of an illegal box: its refusal, or the rule that moved."""
    from computronium.lab.space import Box

    local = config.model_copy(update={"task": defect.task, "store": store.path})
    rows = _run(
        local,
        store,
        _per_box_specs(
            local,
            [Box.from_dict(defect.box)],
            _seeds(local, 1),
            epochs=_star_epochs(local),
        ),
        refresh=True,
    )
    return rows[-1] if rows else None


def _remeasure(config: LabConfig, store, defect) -> tuple[bool, str]:
    """The row is the probe: re-measure its box at a fresh seed, its store.

    A probe copied into the ledger names another store or an old budget
    (measured 2026-12-10: ``comp ladder --task breast_cancer`` wrote the
    default store, so the row's own cell never moved). The row's spec is
    the declaration; only the seed is fresh, so the value is a new read of
    the same cell.
    """
    from dataclasses import replace

    from computronium.lab import fix

    last = fix.row(store, defect)
    if last is None:
        return False, "the store holds no cell for this box"
    rows = _run(config, store, [replace(last.spec, seed=last.spec.seed + 1)])
    if not rows:
        return False, "the store already measured this seed"
    return rows[0].status == "ok", f"{rows[0].status} at {rows[0].spec.epochs} epoch(s)"


def _run_fix(args: argparse.Namespace) -> int:
    """Run one defect's probe under its failing lock; close only on a move."""
    from computronium.lab import fix
    from computronium.lab.defects import all_defects, rule_of
    from computronium.lab.store import Store

    config = _config(args)
    named = args.defect or ()
    if len(named) != 1:
        print("fix: --defect names exactly one open defect")
        return 2
    store = Store(config.store)
    prefix = named[0]
    matches = [item for item in all_defects(store) if item.key.startswith(prefix)]
    if len(matches) != 1:
        print(
            f"fix: {prefix!r} names {len(matches)} defects; one fix is one defect"
            if matches
            else f"fix: no defect matches {prefix!r}"
        )
        return 2
    defect = matches[0]
    if defect.status != "open":
        print(f"fix: {defect.key} is already {defect.status}; nothing to fix")
        return 2
    rule = rule_of(defect)
    remeasure = (
        (lambda _command: _remeasure(config, store, defect))
        if defect.cause == "ok"
        else None
    )
    outcome = (
        fix.quarantine(
            defect,
            store,
            rule=rule,
            retest=lambda: _fresh_cell(config, store, defect),
        )
        if rule is not None
        else fix.run(defect, store, probe_runner=remeasure)
    )
    print(outcome.to_rows())
    return 0 if outcome.closed else 1


def _run_patterns(args: argparse.Namespace) -> int:
    from computronium.lab.patterns import patterns, render
    from computronium.lab.store import Store

    config = _config(args)
    results = Store(config.store).results()
    if not results:
        print("patterns: the store is empty")
        return 1
    tasks = _check_tasks(
        config.tasks or sorted({result.spec.task for result in results})
    )
    references = {
        task: _reference(config.model_copy(update={"task": task})) for task in tasks
    }
    found, skipped = patterns(results, tasks, references, config.metric)
    text = render(found, tasks, skipped)
    print(text)
    target = config.store.with_name("patterns.md")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return 0


def _run_health(args: argparse.Namespace) -> int:  # ruff: ignore[too-many-locals]
    from computronium.lab import health
    from computronium.lab.space import AXES
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    tasks = _check_tasks(config.tasks or [config.task])
    axes = tuple(args.axis or AXES)
    if args.check:
        # A check reads the matrix that exists; it never spends a cell.
        # Measured 2026-12-08: `--check` walked the default task's whole
        # matrix and measured 63 xor cells into another store (TODO128 R0).
        target = _health_file(config)
        rows = health.read(target) if target.exists() else []
        if not rows:
            print(
                f"health --check: no matrix at {target}; "
                "run `comp sweep` first - a check never spends a cell"
            )
            return 2
    else:
        rows = _sweep_rows(
            config,
            store,
            tasks,
            axes=axes,
            seeds=_seeds(config, 1),
            primitive=args.primitive,
            refresh=args.refresh,
        )
    text = health.render(rows, axes, tasks)
    print(text)
    summary = health.summarize(rows, axes)
    print(
        "| axis | "
        + " | ".join(sorted({k for c in summary.values() for k in c}))
        + " |"
    )
    for axis, counts in summary.items():
        kinds = sorted({k for c in summary.values() for k in c})
        print(f"| {axis} | " + " | ".join(str(counts.get(k, 0)) for k in kinds) + " |")
    if args.check:
        return _health_verdict(args, rows)
    written = _write_matrix(config, store.results())
    return _health_verdict(args, written)


def _sweep_rows(  # ruff: ignore[too-many-arguments] - the matrix's own declaration
    config: LabConfig,
    store,
    tasks: Sequence[str],
    *,
    axes: Sequence[str],
    seeds: Sequence[int],
    primitive: str | None = None,
    refresh: bool = False,
):
    """Walk one laddered cell per primitive per task, then read the matrix.

    A health row is the primitive's best declared point (rung 2), not its
    default: a declared default is a claim, and five of eighteen update rules
    fail at their own (D7). Each axis walks the knob it declares, so the
    matrix ladders six axes and not only the update rule (TODO127, the
    declared ladders). The store's keys make the walk resumable, so a second
    invocation measures only the declarations that are missing.
    """
    from computronium.lab.health import health
    from computronium.lab.knobs import declared, key_for, reads
    from computronium.lab.space import arm

    for task in tasks:
        local = config.model_copy(update={"task": task})
        reference = _tune_reference(local, store)
        epochs = _star_epochs(local)
        full = local.model_copy(update={"level_limit": 0})
        boxes = [reference]
        table = declared()
        for axis in axes:
            for value in _levels(full, task).get(axis, ()):
                if primitive is not None and value != primitive:
                    continue
                if value == getattr(reference, axis):
                    continue
                moved = arm(reference, axis, value)
                key = key_for(axis)
                # A knob is read by the primitive that declares it: the schema
                # names the axis's primary, and the primitive's row says which
                # names it takes, so a knob either side excludes is not
                # laddered (TODO127 D18: 40 cells measured their start).
                if key is None or not reads(key, moved):
                    boxes.append(moved)
                    continue
                # Rung 2 per primitive: a declared default is a claim.
                best = _best_arm(
                    local,
                    store,
                    moved,
                    key,
                    table[key],
                    seed=seeds[0],
                    epochs=epochs,
                    refresh=refresh,
                )
                boxes.append(moved if best is None else best[0])
        _run(
            local,
            store,
            _per_box_specs(local, boxes, seeds, epochs=epochs),
            refresh=refresh,
        )
    return health(store.results(), tasks=tasks, axes=axes)


def _health_file(config: LabConfig) -> Path:
    """The matrix file belongs to the store, not to the report directory.

    Measured 2026-12-08 (round 3d): a probe with ``--store
    /tmp/.../i10probe/s.sqlite3`` and the default report wrote its three
    rows over the shared ``results/lab/health.json`` — the matrix file was
    derived from the report's path, so a scratch store overwrote another
    store's matrix. Same class as D20, one level out: the rows were the
    store's, the file was not (TODO127 I17).
    """
    return config.store.with_name("health.json")


def _write_matrix(config: LabConfig, stored) -> list[Health]:
    """Write the whole matrix the store holds, not the slice a run walked.

    ``comp health --axis credit`` wrote 18 of the store's 67 rows over the
    file the queue and the next session read (TODO127 D20): the file is the
    store's, so a narrowed run cannot shrink it.
    """
    from computronium.lab import health
    from computronium.lab.space import AXES

    target = _health_file(config)
    rows = health.matrix(stored, axes=AXES)
    health.write(target, rows)
    target.with_suffix(".md").write_text(
        health.render(rows, AXES, sorted({row.task for row in rows})), encoding="utf-8"
    )
    return rows


def _baseline_file(args: argparse.Namespace) -> Path:
    from computronium.lab.health import BASELINE

    return args.baseline or BASELINE


def _health_verdict(args: argparse.Namespace, rows) -> int:
    """Write or check the committed baseline; a regression is exit 1."""
    from computronium.lab.health import baseline, check, read, render_regressions, write

    path = _baseline_file(args)
    if args.write_baseline:
        write(path, baseline(rows))
        print(f"baseline written: {path} ({len(rows)} rows)")
    if not args.check:
        return 0
    stored = read(path)
    if not stored:
        print(f"health --check: no baseline at {path}; write one first")
        return 2
    regressions = check(rows, stored)
    print(render_regressions(regressions), end="")
    return 1 if regressions else 0


def _run_sweep(args: argparse.Namespace) -> int:
    from computronium.lab import health
    from computronium.lab.space import AXES
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    tasks = _check_tasks(config.tasks or [config.task])
    axes = tuple(args.axis or AXES)
    seeds = _seeds(config)
    rows = _sweep_rows(
        config,
        store,
        tasks,
        axes=axes,
        seeds=seeds,
        primitive=args.primitive,
        refresh=args.refresh,
    )
    text = health.render(rows, axes, tasks)
    print(text)
    written = _write_matrix(config, store.results())
    print(
        f"sweep: {len(rows)} rows in the slice, {len(written)} in the matrix -> "
        f"{_health_file(config)}"
    )
    return _health_verdict(args, written)


def _run_status(args: argparse.Namespace) -> int:
    from computronium.lab.health import instrument_ratio, kind_counts, matrix
    from computronium.lab.report import census
    from computronium.lab.store import Store

    config = _config(args)
    results = Store(config.store).results()
    if args.json:
        rows = matrix(results)
        instrument, verdict = instrument_ratio(rows)
        print(
            json.dumps(
                {
                    "census": census(results),
                    "instrument": instrument,
                    "kinds": kind_counts(rows),
                    "ratio": f"{instrument}:{verdict}",
                    "verdict": verdict,
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0
    if not results:
        print(f"store {config.store} is empty")
        return 0
    for task, counts in census(results).items():
        print(f"{task}: {counts}")
    return 0


def _run_doctor(args: argparse.Namespace) -> int:
    import computronium.lab.doctor as doctor  # ruff: ignore[manual-from-import] - the root surface checker reads the full module path; lab/__init__ deliberately does not define doctor

    config = _config(args)
    refusals = doctor.check(config, _baseline_file(args))
    for refusal in refusals:
        print(f"doctor: REFUSED: {refusal}")
    if refusals:
        return 1
    print(f"doctor: READY (store {config.store}, baseline {_baseline_file(args)})")
    return 0


def _run_queue(args: argparse.Namespace) -> int:
    from computronium.lab import health
    from computronium.lab.defects import open_defects
    from computronium.lab.queue import dump, queue, record_defects, render
    from computronium.lab.store import Store

    config = _config(args)
    rows = health.read(_health_file(config))
    if not rows:
        print(f"queue: no matrix at {_health_file(config)}; run `comp sweep` first")
        return 2
    store = Store(config.store)
    opened = record_defects(store, rows)
    work = queue(rows, open_defects(store))
    print(dump(work) if args.json else render(work), end="")
    print(f"queue: {opened} new defect(s) opened, {len(work)} work item(s)")
    return 0


def _run_record(args: argparse.Namespace) -> int:
    from computronium.lab import record
    from computronium.lab.report import metric_for
    from computronium.lab.store import Store

    config = _config(args)
    axis = (args.axis or ["update"])[0]
    if not args.primitive:
        print("record: --primitive names the mechanism to record")
        return 2
    metric = config.metric or metric_for(config.task)
    measured = record.measure(
        Store(config.store).results(), axis, args.primitive, config.task, metric
    )
    if measured is None:
        print(
            f"record: no stored row for {axis}={args.primitive} against a "
            f"control on {config.task}; a number needs the row that produced it"
        )
        return 1
    print(record.render(measured), end="")
    return 0


def _run_propose(args: argparse.Namespace) -> int:
    from computronium.lab import registration
    from computronium.lab.patterns import patterns
    from computronium.lab.propose import propose
    from computronium.lab.store import Store

    config = _config(args)
    results = Store(config.store).results()
    if not results:
        print("propose: the store is empty; a proposal is fitted over rows")
        return 2
    tasks = _check_tasks(
        config.tasks or sorted({result.spec.task for result in results})
    )
    references = {
        task: _reference(config.model_copy(update={"task": task})) for task in tasks
    }
    found, skipped = patterns(results, tasks, references, config.metric)
    if not found:
        print(
            "propose: no cross-task pattern in the store; a pattern needs the "
            "seed floor (>=2 paired seeds per task), so run `comp sweep --seeds 5`"
        )
        return 1
    proposals, refusals = propose(
        results,
        found,
        tasks,
        config.metric,
        top=args.top or 3,
        skipped=skipped,
        references=references,
    )
    for reason in refusals:
        print(f"propose: refused: {reason}")
    written = 0
    for proposal in proposals:
        print(f"\n{proposal.rationale}")
        try:
            path = registration.register(proposal.registration)
        except ValueError as exc:
            print(f"propose: not written: {exc}")
            continue
        written += 1
        print(f"registration: {path}")
        print(f"  task={proposal.task} replicate={proposal.replicate}")
    return 0 if written else 1


def _knobs(
    args: argparse.Namespace, config: LabConfig, axes: Sequence[str] | None = None
) -> dict[str, Knob]:
    """The knob each axis declares, or the run's own override of it.

    The range is the schema's: a second table of ranges is a second source of
    truth, and the last one declared ``update.step_size`` 1e-4..1e-1 while the
    rules' working point was 1.0 (TODO127 D18). ``axes`` narrows the
    declaration to the axes a command walks, so a star keeps its subject.
    """
    from computronium.lab.knobs import declared
    from computronium.lab.search import Knob

    if args.knob:
        knobs: dict[str, Knob] = {}
        for declaration in args.knob:
            name, lo, hi = declaration.split(":", 2)
            knobs[name] = Knob(float(lo), float(hi))
        return knobs
    table: dict[str, Knob] = declared()
    if axes is not None:
        table = {
            key: knob for key, knob in table.items() if key.partition(".")[0] in axes
        }
    table.update({
        name: Knob(knob.lo, knob.hi, knob.log) for name, knob in config.knobs.items()
    })
    return table


def _space_knobs(
    args: argparse.Namespace, config: LabConfig
) -> dict[str, Knob | Choice]:
    """The six axes' primitives as categorical choices, plus the numeric knobs.

    ``--limit`` narrows each axis to its declared levels, so a dense space
    (6^3 boxes) is sampled instead of the registry's full product.

    One study samples the structural space (which primitive on each axis) and
    the numeric knobs on the box the sample builds: TPE's categorical and
    numeric dimensions, not two separate searches.
    """
    from computronium.lab.search import Choice
    from computronium.lab.space import AXES

    levels = _levels(config, config.task)
    choices: dict[str, Knob | Choice] = {
        axis: Choice(tuple(values)) for axis in AXES if (values := levels.get(axis))
    }
    choices.update(_knobs(args, config))
    return choices


def _one_knob(knobs: Mapping[str, Knob], axis: str) -> tuple[str, Knob]:
    """The knob a single-knob command walks: the named axis's, else the first.

    Rung 2 walks one axis, and the axis is named, not the position: the last
    update rule's own step is what ``comp ladder`` and the control's tune move.
    """
    key = next((name for name in knobs if name.partition(".")[0] == axis), None)
    return (key, knobs[key]) if key is not None else next(iter(knobs.items()))


def _round_path(config: LabConfig) -> Path:
    return config.store.with_name("round.md")


def _snapshot(store) -> dict[str, str]:
    """Each stored row's verdict at plan time: the close's before picture."""
    from computronium.lab.health import matrix

    return {
        f"{row.task}|{row.axis}|{row.primitive}": row.kind
        for row in matrix(store.results())
    }


def _illegal_boxes(
    task: str, boxes: Sequence[Box], config: LabConfig
) -> frozenset[tuple[str, str]]:
    """Boxes the ontology refuses at compose, probed without training.

    A refused box's cell is a refusal row measured in milliseconds, and a
    pilot for it can never complete — so the plan prices it by its refusal
    instead of demanding a price that cannot exist. The probe is the
    cell's own compose path (``compose_cell_system`` builds no training),
    and only the refusal type counts: any other failure is not a refusal,
    and the box still needs its pilot.
    """
    from computronium.experiment.registry.task_registry import get_task_registry

    spec = get_task_registry().get(task)
    if spec.input_shape is None or spec.output_dim is None:
        return frozenset()
    shape = tuple(int(dimension) for dimension in spec.input_shape)
    return frozenset(
        (task, box.key())
        for box in boxes
        if _refused_at_compose(box, shape, int(spec.output_dim), config)
    )


def _refused_at_compose(
    box: Box, shape: tuple[int, ...], output_dim: int, config: LabConfig
) -> bool:
    """Whether composing this box raises the refusal type, nothing else."""
    from computronium.core.exceptions import StructuralVoidError
    from computronium.experiment.kernel.compose import compose_cell_system
    from computronium.experiment.schema.coordinate import Coordinate

    try:
        compose_cell_system(
            coordinate=Coordinate(
                **box.structural(),
                params=box.params_dict(),  # type: ignore[arg-type]
            ),
            geometry={},
            input_shape=shape,
            output_dim=output_dim,
            param_budget=config.param_budget,
        )
    except StructuralVoidError:
        return True
    except Exception:  # ruff: ignore[blind-except] - a probe error is not a refusal
        return False
    return False


def _store_prices(
    store, boxes_by_task, epochs_by_task, fidelity: str
) -> dict[tuple[str, str, int, str], Price]:
    """Prices a stored row already paid: its walltime at its own epochs.

    A box whose pilot cell fails in training can never hold a pilot price
    (a failed pilot is not a price), but the row that failure landed as
    carries its measured walltime — so one prior touch prices the box,
    whatever its verdict was.
    """
    from computronium.lab.pilot import Price

    wanted = {
        (task, fidelity, epochs_by_task.get(task, 0), box.key())
        for task, boxes in boxes_by_task.items()
        for box in boxes
    }
    prices: dict[tuple[str, str, int, str], Price] = {}
    for result in store.results():
        key = (
            result.spec.task,
            result.spec.fidelity,
            epochs_by_task.get(result.spec.task, 0),
            result.spec.box.key(),
        )
        if key not in wanted or result.spec.epochs != key[2]:
            continue
        held = prices.get(key)
        if held is None or result.walltime_s > held.cell_s:
            prices[key] = Price(
                task=key[0],
                fidelity=key[1],
                epochs=key[2],
                startup_s=0.0,
                cell_s=max(result.walltime_s, 0.01),
                box=key[3],
            )
    return prices


def _round_plan(args: argparse.Namespace, config: LabConfig) -> int:
    from computronium.lab import health, pilot
    from computronium.lab.defects import open_defects
    from computronium.lab.queue import queue
    from computronium.lab.round import (
        RoundRefusalError,
        declare,
        describe,
        measure_boxes,
        plan,
    )
    from computronium.lab.space import AXES
    from computronium.lab.store import Store

    lane = args.lane or "measure"
    tasks = _check_tasks(config.tasks or [config.task])
    axes = tuple(args.axis or AXES)
    store = Store(config.store)
    boxes_by_task = {}
    epochs_by_task = {}
    for task in tasks:
        local = config.model_copy(update={"task": task})
        # The sweep walks the full matrix (level_limit=0 in _sweep_rows):
        # the declared batch is that walk, not a --limit slice of it.
        full = local.model_copy(update={"level_limit": 0})
        boxes_by_task[task] = measure_boxes(
            _reference(local), _levels(full, task), axes
        )
        epochs_by_task[task] = _star_epochs(local)
    illegal = (
        frozenset().union(
            *(_illegal_boxes(task, boxes_by_task[task], config) for task in tasks)
        )
        if lane == "measure"
        else frozenset()
    )
    work = ()
    if lane == "fix":
        from computronium.lab.round import ledger_work

        rows = health.read(_health_file(config)) or health.matrix(store.results())
        work = (*ledger_work(open_defects(store)), *queue(rows, open_defects(store)))
    try:
        declared = plan(
            lane=lane,
            tasks=tasks,
            axes=axes,
            seeds=_seeds(config),
            budget_minutes=args.budget_minutes,
            budget_cells=args.budget_cells,
            fix_class=args.fix_class,
            store=config.store,
            boxes_by_task=boxes_by_task,
            epochs_by_task=epochs_by_task,
            fidelity=config.fidelity,
            prices={
                **_store_prices(store, boxes_by_task, epochs_by_task, config.fidelity),
                **pilot.load(config.pilot_path),
            },
            illegal=illegal,
            workers=config.workers,
            baseline_rows=health.read(_baseline_file(args)),
            baseline_path=_baseline_file(args),
            snapshot=_snapshot(store),
            already_open=tuple(defect.key for defect in open_defects(store)),
            work=work,
            primitives=(args.primitive,) if args.primitive else (),
            top=args.top or 3,
        )
    except RoundRefusalError as exc:
        print(f"round: REFUSED: {exc}")
        return 2
    path = declare(declared, _round_path(config))
    print(describe(declared), end="")
    print(f"round: declared at {path} before the first cell")
    return 0


def _declared(
    args: argparse.Namespace, config: LabConfig
) -> tuple[RoundPlan, None] | tuple[None, int]:
    from computronium.lab.round import RoundRefusalError, read_plan

    try:
        return read_plan(_round_path(config)), None
    except RoundRefusalError as exc:
        print(f"round: REFUSED: {exc}")
        return None, 2


def _refusal_row(rows: Sequence[CellResult], rule: str) -> CellResult | None:
    """The row that breaks the rule: a retest for an illegal box is a refusal."""
    from computronium.lab.triage import rule_for_row

    for row in rows:
        if rule_for_row(row) == rule:
            return row
    return None


def _round_retest(
    config: LabConfig, store, declared
) -> Callable[[object], tuple[bool, str]]:
    """The fix lane's retest: a green rerun, or a refusal that names the rule."""
    from computronium.lab.defects import (
        open_defects,
        quarantine,
        resolve_box,
        rule_moved,
        rule_of,
    )
    from computronium.lab.space import Box

    def retest(job) -> tuple[bool, str]:
        named = open_defects(store, task=job.task or None)
        defects = (
            [defect for defect in named if defect.key in job.box_keys]
            if job.box_keys
            else [
                defect for defect in named if defect.box.get(job.axis) == job.primitive
            ]
        )
        if not defects:
            return False, f"no open defect for {job.axis}={job.primitive}"
        closed = 0
        for defect in defects:
            local = config.model_copy(
                update={"task": defect.task, "store": Path(declared.store)}
            )
            rows = _run(
                local,
                store,
                _per_box_specs(
                    local,
                    [Box.from_dict(defect.box)],
                    _seeds(local),
                    epochs=_star_epochs(local),
                ),
                refresh=True,
            )
            rule = rule_of(defect)
            if rule is not None:
                # An illegal box never measures: its retest is the refusal,
                # and the quarantine closes only when it names the rule. A
                # rule that moved closes on the fresh green row instead.
                refusal = _refusal_row(rows, rule)
                if refusal is None:
                    closed += rule_moved(store, defect, rows)
                    continue
                closed += quarantine(
                    store,
                    defect.task,
                    defect.box,
                    mechanism=rule,
                    test_passed=refusal is not None,
                    refusal=refusal,
                )
                continue
            green = [row for row in rows if row.status == "ok"]
            if green:
                closed += resolve_box(
                    store,
                    defect.task,
                    defect.box,
                    test_passed=True,
                    retests=green,
                )
        return closed > 0, f"{closed} defect(s) closed by a green retest"

    return retest


def _round_run(args: argparse.Namespace, config: LabConfig) -> int:
    from computronium.lab.round import run, write_outcome
    from computronium.lab.store import Store

    declared, refusal = _declared(args, config)
    if declared is None:
        return refusal or 2
    store = Store(Path(declared.store))

    def sweep_task(task: str) -> None:
        local = config.model_copy(update={"task": task, "store": Path(declared.store)})
        _sweep_rows(
            local,
            store,
            [task],
            axes=declared.axes,
            seeds=declared.seeds,
            refresh=False,
        )

    retest = _round_retest(config, store, declared)
    outcome = run(declared, store, sweep_task=sweep_task, retest_runner=retest)
    if declared.lane == "measure":
        _write_matrix(config, store.results())
    path = _round_path(config)
    write_outcome(path, declared, outcome)
    print(
        f"round: measured {len(outcome.measured_keys)} cell(s), "
        f"done {', '.join(outcome.jobs_done) or '—'}"
    )
    if outcome.jobs_remaining:
        print(
            f"round: remaining {', '.join(outcome.jobs_remaining)} (named at --close)"
        )
    if outcome.stopped_reason:
        print(f"round: stopped: {outcome.stopped_reason}")
    return 1 if any(not ok for _, ok, _ in outcome.fix_results) else 0


def _round_close(args: argparse.Namespace, config: LabConfig) -> int:
    from computronium.lab.defects import open_defects
    from computronium.lab.health import matrix
    from computronium.lab.queue import queue
    from computronium.lab.round import (
        RoundRefusalError,
        close_page,
        read_outcome,
        render_closed,
    )
    from computronium.lab.store import Store

    declared, refusal = _declared(args, config)
    if declared is None:
        return refusal or 2
    store = Store(Path(declared.store))
    rows = matrix(store.results())
    open_now = tuple(defect.key for defect in open_defects(store))
    work = tuple(queue(rows, open_defects(store)))
    outcome = read_outcome(_round_path(config))
    try:
        page = close_page(declared, outcome, rows, work, open_now=open_now)
    except RoundRefusalError as exc:
        print(f"round: REFUSED: {exc}")
        return 2
    path = _round_path(config)
    path.write_text(render_closed(declared, outcome, page), encoding="utf-8")
    print(page, end="")
    return 0


def _run_round(args: argparse.Namespace) -> int:
    config = _config(args)
    if args.close:
        return _round_close(args, config)
    if args.run:
        return _round_run(args, config)
    if args.plan or args.lane:
        return _round_plan(args, config)
    print("round: name --plan, --run or --close; a round is declared before it spends")
    return 2


def _beside(path: Path, root: Path) -> Path:
    """A token path relative to its node file when it lives under the root.

    A relative ``token_file`` resolves beside ``node.json``, so a copy
    carries the token with it. A token outside the root is written
    absolute: the copy then needs its path named.
    """
    try:
        return path.resolve().relative_to(root.resolve())
    except ValueError:
        return path.resolve()


def _node_config(
    config: LabConfig,
    host_id: str,
    token_file: Path | None,
    *,
    noauth: bool = False,
) -> NodeConfig:
    """One node's files: the store's parent is its root, the token its value."""
    from computronium.lab.node import NodeConfig

    token = (
        token_file.read_text(encoding="utf-8").strip()
        if token_file is not None and token_file.exists()
        else ""
    )
    return NodeConfig(
        host_id=host_id,
        root=config.store.parent,
        store=config.store,
        pilot=config.pilot_path,
        report=config.report_path,
        token=token,
        noauth=noauth,
    )


def _server_argv(args: argparse.Namespace) -> list[str]:
    """The command the update re-execs: this server, with the flags it got."""
    argv = [sys.executable, "-m", "computronium.lab.cli", "server"]
    for flag in (*_COMMON_FLAGS, *_COMMAND_SPECIFIC["server"]):
        value = getattr(args, flag, None)
        option = f"--{flag.replace('_', '-')}"
        if isinstance(value, bool):
            if value:
                argv.append(option)
            continue
        if value is None:
            continue
        argv += [option, str(value)]
    return argv


def _run_server(args: argparse.Namespace) -> int:
    import ipaddress
    import socket

    from computronium.lab.node import (
        DEFAULT_PORT,
        SERVER_BIND,
        ensure_token,
        lan_address,
        serve,
        write_node_file,
    )
    from computronium.lab.update import UpdatePlan

    config = _config(args)
    if sys.prefix == sys.base_prefix:
        print("server: needs a virtualenv; the update syncs sys.prefix")
        return 2
    root = config.store.parent
    token_path = None if args.noauth else (args.token_file or root / "node.token")
    if token_path is not None:
        try:
            ensure_token(token_path)
        except ValueError as exc:
            print(f"server: {exc}")
            return 2
    node_config = _node_config(
        config,
        args.host_id or socket.gethostname(),
        token_path,
        noauth=args.noauth,
    )
    port = args.port or DEFAULT_PORT
    host = args.advertise or lan_address()
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if loopback:
        print(f"server: WARNING {host} is loopback; only this host can reach it")
    node_file = write_node_file(
        root / "node.json",
        name=node_config.host_id,
        base_url=f"http://{host}:{port}",
        token_file=None if token_path is None else _beside(token_path, root),
    )
    bind = args.bind or SERVER_BIND
    print(f"server: {bind}:{port}")
    print(f"server: node file {node_file}")
    if token_path is None:
        print("server: noauth; every control route is open (trusted networks only)")
    else:
        print(f"server: token file {token_path}")
    serve(
        node_config,
        bind=bind,
        port=port,
        update=UpdatePlan(
            root=root,
            git_root=Path.cwd(),
            python=Path(sys.executable),
            argv=tuple(_server_argv(args)),
        ),
    )
    return 0


def _run_update(args: argparse.Namespace) -> int:
    from computronium.lab.update import update_nodes

    if not args.nodes_file:
        print("update: needs --nodes-file with the nodes to update")
        return 2
    try:
        report = update_nodes(
            args.nodes_file,
            git_root=Path.cwd(),
            to=args.to,
            apply=not args.check,
        )
    except ValueError as exc:
        print(exc)
        return 2
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        print(f"update: target {report['target']} tree {report['target_tree']}")
        for node in report["nodes"]:  # type: ignore[union-attr]
            detail = node.get("detail") or node.get("tree")
            print(f"update: {node['name']} {node['status']} {detail}")
    return (
        1
        if any(
            node["status"] in {"refused", "failed", "unconfirmed"}
            for node in report["nodes"]
        )
        else 0
    )  # type: ignore[union-attr]


def _run_node(args: argparse.Namespace) -> int:
    import socket

    from computronium.lab.node import (
        DEFAULT_PORT,
        NODE_BIND,
        coordinate,
        load_nodes,
        merge_store,
        pull_artifact,
        serve,
    )

    config = _config(args)
    node_config = _node_config(
        config,
        args.host_id or socket.gethostname(),
        args.token_file,
        noauth=args.noauth,
    )
    code = 2
    if args.serve or args.mcp:
        if args.serve and not node_config.token and not node_config.noauth:
            print("node: --serve needs --token-file, or --noauth")
        else:
            if args.mcp:
                from computronium.lab.node_mcp import serve_mcp

                serve_mcp(node_config)
            else:
                serve(
                    node_config,
                    bind=args.bind or NODE_BIND,
                    port=args.port or DEFAULT_PORT,
                )
            code = 0
    elif args.shard:
        report = merge_store(config.store, args.shard)
        print(json.dumps(report.to_dict(), indent=2))
        code = 0
    elif args.node:
        dest = args.into or config.store
        pull_artifact(args.node, node_config.token, "store", dest)
        print(f"node: pulled store -> {dest}")
        code = 0
    elif args.coordinate and args.nodes_file:
        report = coordinate(
            load_nodes(args.nodes_file),
            config.tasks or [config.task],
            config.store,
            pilot_path=config.pilot_path,
            workers=config.workers,
            threads=config.threads,
            seeds=config.seeds,
        )
        print(json.dumps(report, indent=2, default=str))
        code = 1 if report["failures"] else 0
    elif args.coordinate:
        print("node: --coordinate needs --nodes-file")
    else:
        print("node: name --serve, --node <url>, --shard <path> or --coordinate")
    return code


_COMMANDS = {
    "preflight": _run_preflight,
    "cell": _run_cell,
    "probe": _run_probe,
    "ladder": _run_ladder,
    "law": _run_law,
    "star": _run_star,
    "claim": _run_claim,
    "sec": _run_sec,
    "search": _run_search,
    "pilot": _run_pilot,
    "triage": _run_triage,
    "defects": _run_defects,
    "fix": _run_fix,
    "campaign": _run_campaign,
    "report": _run_report,
    "health": _run_health,
    "sweep": _run_sweep,
    "queue": _run_queue,
    "record": _run_record,
    "propose": _run_propose,
    "round": _run_round,
    "node": _run_node,
    "server": _run_server,
    "update": _run_update,
    "patterns": _run_patterns,
    "status": _run_status,
    "doctor": _run_doctor,
}


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch one lab command; a declaration refusal is a line, not a traceback.

    A task, axis or value the declaration boundaries refuse is the
    operator's input, so it prints one named line and exits 2. A run's
    ValueError is already the pool's error row, so this boundary only sees
    the declarations.
    """
    args = _parser().parse_args(argv)
    try:
        return _COMMANDS[args.command](args)
    except ValueError as exc:
        print(f"{args.command}: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
