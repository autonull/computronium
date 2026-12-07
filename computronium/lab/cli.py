"""The lab's command line: ``star``, ``search``, ``report``, ``status``.

python -m computronium.lab star --task xor --seeds 3 --workers 3
python -m computronium.lab search --task xor --trials 24 --workers 3
python -m computronium.lab report --task xor
python -m computronium.lab status
python -m computronium.lab preflight --task xor
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.lab.cell import CellResult
    from computronium.lab.config import LabConfig
    from computronium.lab.search import Knob
    from computronium.lab.space import Box

__all__ = ["levels_for_task", "main"]

DEFAULT_KNOBS = {"update.step_size": (1e-4, 1e-1, True)}

#: The lab's commands and their one-line purpose, in parser order.
COMMAND_HELP: dict[str, str] = {
    "star": "run the reference and one-axis moves",
    "search": "search the knobs with TPE, then promote the best",
    "report": "render the stored cells",
    "status": "print the store's census",
    "preflight": "run one smoke cell and name what is missing",
}
COMMANDS: tuple[str, ...] = tuple(COMMAND_HELP)


def levels_for_task(task: str, limit: int = 0) -> dict[str, list[str]]:
    """Every available primitive per axis, optionally capped per axis.

    The schema's registries are the one source for what exists; the task is
    only the filter's subject. An illegal pairing is measured and recorded as
    an error row, not silently dropped.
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


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lab",
        description="A small, robust experiment lab over the six-axis space.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in COMMAND_HELP.items():
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--config", type=Path, default=None)
        command.add_argument("--task", default=None)
        command.add_argument("--store", type=Path, default=None)
        command.add_argument("--report", type=Path, default=None)
        command.add_argument("--workers", type=int, default=None)
        command.add_argument("--seeds", type=int, default=None)
        command.add_argument("--epochs", type=int, default=None)
        command.add_argument("--trials", type=int, default=None)
        command.add_argument("--limit", type=int, default=0)
        command.add_argument("--threads", type=int, default=None)
        command.add_argument("--timeout", type=float, default=None)
        command.add_argument("--device", default=None)
        command.add_argument("--seed", type=int, default=None)
        command.add_argument("--knob", action="append", default=None)
    return parser


def _config(args: argparse.Namespace) -> LabConfig:
    from computronium.lab.config import LabConfig, load

    config = load(args.config) if args.config else LabConfig()
    updates: dict[str, object] = {}
    for attribute, field in (
        ("task", "task"),
        ("store", "store"),
        ("report", "report"),
        ("workers", "workers"),
        ("seeds", "seeds"),
        ("epochs", "epochs"),
        ("trials", "trials"),
        ("timeout", "timeout_s"),
        ("device", "device"),
        ("seed", "seed"),
        ("threads", "threads"),
        ("limit", "level_limit"),
    ):
        value = getattr(args, attribute, None)
        if value is not None:
            updates[field] = value
    return config.model_copy(update=updates)


def _reference(config: LabConfig) -> Box:
    from computronium.lab.space import Box

    return Box.from_dict(config.reference) if config.reference else Box()


def _star_specs(config: LabConfig) -> list[object]:
    from computronium.lab.cell import CellSpec
    from computronium.lab.space import seed_plan, star

    levels = config.levels or levels_for_task(config.task, config.level_limit)
    reference = _reference(config)
    seeds = seed_plan(config.seed, config.seeds)
    return [
        CellSpec(
            box=box,
            task=config.task,
            seed=seed,
            epochs=config.epochs,
            fidelity=config.fidelity,
            batch_limit=config.batch_limit,
            batch_size=config.batch_size,
            param_budget=config.param_budget,
            device=config.device,
            timeout_s=config.timeout_s,
            threads=config.threads,
        )
        for box in star(reference, levels)
        for seed in seeds
    ]


def _knobs(args: argparse.Namespace, config: LabConfig) -> dict[str, Knob]:
    from computronium.lab.search import Knob

    if args.knob:
        knobs: dict[str, Knob] = {}
        for declaration in args.knob:
            name, lo, hi = declaration.split(":", 2)
            knobs[name] = Knob(float(lo), float(hi))
        return knobs
    if config.knobs:
        return {
            name: Knob(knob.lo, knob.hi, knob.log)
            for name, knob in config.knobs.items()
        }
    return {name: Knob(lo, hi, log) for name, (lo, hi, log) in DEFAULT_KNOBS.items()}


def _write_report(config: LabConfig, results: Sequence[CellResult]) -> str:
    from computronium.lab.report import render

    text = render(results, config.task, _reference(config), metric=config.metric)
    config.report.parent.mkdir(parents=True, exist_ok=True)
    config.report.write_text(text, encoding="utf-8")
    return text


def _run_star(args: argparse.Namespace) -> int:
    from computronium.lab.pool import Pool
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    declared = _star_specs(config)
    pending = store.pending(declared)  # type: ignore[arg-type]
    print(
        f"star: {len(declared)} declared, {len(pending)} to run "
        f"({config.workers} workers, {config.epochs} epochs, {config.task})",
        flush=True,
    )
    pool = Pool(workers=config.workers, timeout_s=config.timeout_s)
    for written, result in enumerate(pool.map(pending), start=1):
        store.append(result)
        key = result.spec.box.key()
        score = _primary(result)
        print(f"  [{written}/{len(pending)}] {key} {result.status} {score}", flush=True)
    text = _write_report(config, store.results(task=config.task))
    print(text)
    return 0


def _primary(result: object) -> str:
    from computronium.lab.cell import CellResult

    if not isinstance(result, CellResult) or not result.metrics:
        return ""
    keys = ("val_acc", "val_loss", "mean_reward", "accuracy")
    for key in keys:
        if key in result.metrics:
            return f"{key}={result.metrics[key]:.4f}"
    return ""


def _run_search(args: argparse.Namespace) -> int:
    from computronium.lab.search import SearchPlan, search
    from computronium.lab.store import Store

    config = _config(args)
    store = Store(config.store)
    report = search(
        config.task,
        _reference(config),
        _knobs(args, config),
        SearchPlan(
            trials=config.trials,
            workers=config.workers,
            epochs=config.epochs,
            fidelity=config.fidelity,
            seed=config.seed,
            timeout_s=config.timeout_s,
            threads=config.threads,
            batch_limit=config.batch_limit,
            param_budget=config.param_budget,
            metric=config.metric,
            promote=config.promote,
            promotion_epochs=config.promotion_epochs,
        ),
    )
    store.append_many(report.results)
    print(
        f"search: {report.trials} trials, best {report.best_score} "
        f"at {report.metric} ({report.direction})",
        flush=True,
    )
    text = _write_report(config, list(store.results(task=config.task)))
    print(text)
    return 0


def _run_report(args: argparse.Namespace) -> int:
    from computronium.lab.report import render
    from computronium.lab.store import Store

    config = _config(args)
    results = Store(config.store).results(task=config.task)
    text = render(results, config.task, _reference(config), metric=config.metric)
    config.report.parent.mkdir(parents=True, exist_ok=True)
    config.report.write_text(text, encoding="utf-8")
    print(text)
    return 0


def _run_status(args: argparse.Namespace) -> int:
    from computronium.lab.report import census
    from computronium.lab.store import Store

    config = _config(args)
    results = Store(config.store).results()
    if not results:
        print(f"store {config.store} is empty")
        return 0
    for task, counts in census(results).items():
        print(f"{task}: {counts}")
    return 0


def _run_preflight(args: argparse.Namespace) -> int:
    from computronium.lab.cell import CellSpec
    from computronium.lab.pool import Pool
    from computronium.lab.space import seed_plan

    config = _config(args)
    failures: list[str] = []
    try:
        from computronium.experiment.registry.task_registry import get_task_registry

        get_task_registry().get(config.task)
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
    spec = CellSpec(
        box=_reference(config),
        task=config.task,
        seed=seed_plan(config.seed, 1)[0],
        epochs=1,
        fidelity=config.fidelity,
        batch_limit=1,
        param_budget=config.param_budget,
        device=config.device,
        timeout_s=min(config.timeout_s, 300.0),
    )
    result = Pool(workers=1, timeout_s=spec.timeout_s).run(spec)
    print(f"PREFLIGHT: {result.status.upper()}")
    print(f"  box: {result.spec.box.key()} task={config.task}")
    print(f"  {_primary(result) or result.error or 'no metric'}")
    return 0 if result.status == "ok" else 1


_COMMANDS = {
    "star": _run_star,
    "search": _run_search,
    "report": _run_report,
    "status": _run_status,
    "preflight": _run_preflight,
}


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch one lab command."""
    args = _parser().parse_args(argv)
    return _COMMANDS[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
