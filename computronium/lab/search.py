"""The lab's search: TPE over the knobs, successive halving under a budget.

Optuna owns the sampler. A bracket is a schedule, not a mechanism claim: a
rung measures its arms, promotes the best ``1/eta``, and the cells the whole
bracket spends never exceed the declared budget. The budget is cells, not a
wall clock: a per-run deadline made the same search spend differently on a
busy host, so the schedule is the contract. A failed cell is a failed trial,
never a zero. A persistent study carries the sampler across runs.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    import optuna

    from computronium.lab.cell import CellResult, CellSpec
    from computronium.lab.pool import Pool
    from computronium.lab.space import Box

__all__ = ["Choice", "Knob", "RungReport", "SearchPlan", "SearchReport", "search"]


@dataclass(frozen=True, slots=True)
class Knob:
    """One numeric hyperparameter: a bounded range, log-scaled when asked."""

    lo: float
    hi: float
    log: bool = False

    def suggest(self, trial: object, name: str) -> float:
        """The trial's draw for this knob."""
        import optuna

        if not isinstance(trial, optuna.Trial):
            msg = f"expected an optuna Trial, got {type(trial).__name__}"
            raise TypeError(msg)
        if self.log:
            return float(trial.suggest_float(name, self.lo, self.hi, log=True))
        return float(trial.suggest_float(name, self.lo, self.hi))


@dataclass(frozen=True, slots=True)
class Choice:
    """One structural axis: a primitive chosen from the registry's values."""

    values: tuple[str, ...]

    def suggest(self, trial: object, name: str) -> str:
        """The trial's draw for this axis."""
        import optuna

        if not isinstance(trial, optuna.Trial):
            msg = f"expected an optuna Trial, got {type(trial).__name__}"
            raise TypeError(msg)
        return str(trial.suggest_categorical(name, list(self.values)))


@dataclass(frozen=True, slots=True)
class SearchPlan:
    """What one search spends, before it sees a result.

    ``trials`` is the total cell budget of the bracket, not a per-run clock;
    ``eta`` is the successive-halving reduction factor.
    """

    trials: int = 32
    workers: int = 4
    epochs: int = 1
    fidelity: str = "L0"
    seed: int = 0
    timeout_s: float = 600.0
    threads: int = 1
    batch_limit: int = 0
    param_budget: int = 50_000
    metric: str | None = None
    promotion_epochs: int = 3
    eta: int = 2
    storage: str | None = None
    study_name: str = "lab"
    warm_start: Mapping[str, float] | None = None


@dataclass(frozen=True, slots=True)
class RungReport:
    """One completed rung: its fidelity, its cells and the arms it promoted."""

    fidelity: str
    epochs: int
    cells: int
    promoted: int

    def to_dict(self) -> dict[str, object]:
        return {
            "fidelity": self.fidelity,
            "epochs": self.epochs,
            "cells": self.cells,
            "promoted": self.promoted,
        }


@dataclass(frozen=True, slots=True)
class SearchReport:
    """What the search spent and what it found."""

    trials: int
    metric: str
    direction: str
    results: tuple[CellResult, ...]
    best: CellSpec | None
    best_score: float | None
    rungs: tuple[RungReport, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "trials": self.trials,
            "metric": self.metric,
            "direction": self.direction,
            "best": None if self.best is None else self.best.to_dict(),
            "best_score": self.best_score,
            "rungs": [rung.to_dict() for rung in self.rungs],
        }


def _metric(task: str, metric: str | None) -> str:
    from computronium.lab.report import metric_for

    return metric or metric_for(task)


def _rungs(plan: SearchPlan) -> tuple[tuple[str, int], ...]:
    """The bracket's fidelities: the declared one, then its promotion.

    Epochs strictly increase, so a promotion is a higher-fidelity measurement
    of the same arm, never a rerun of the same cell.
    """
    second = "L1" if plan.fidelity == "L0" else plan.fidelity
    promotion = max(plan.promotion_epochs, plan.epochs + 1)
    return ((plan.fidelity, plan.epochs), (second, promotion))


def _halving_sizes(budget: int, eta: int, rungs: int) -> tuple[int, ...]:
    """The largest successive-halving bracket whose cells fit the budget.

    A rung keeps ``ceil(n / eta)`` arms; the search spends one cell per arm
    per rung, so the sizes' sum is the total budget. A bracket that cannot
    afford a second rung is one rung, not an overrun.
    """
    if budget < 1:
        msg = f"a bracket needs a positive cell budget, got {budget}"
        raise ValueError(msg)
    if eta < 2:
        msg = f"a reduction factor must be at least 2, got {eta}"
        raise ValueError(msg)
    if rungs < 1:
        msg = f"a bracket needs at least one rung, got {rungs}"
        raise ValueError(msg)

    def sizes(start: int) -> tuple[int, ...]:
        rows = [start]
        while len(rows) < rungs and rows[-1] > 1:
            rows.append(max(1, ceil(rows[-1] / eta)))
        return tuple(rows)

    best = sizes(1)
    for start in range(1, budget + 1):
        candidate = sizes(start)
        if sum(candidate) > budget:
            break
        best = candidate
    return best


def _spec(
    trial: object,
    reference: Box,
    knobs: Mapping[str, Knob | Choice],
    task: str,
    seed: int,
    plan: SearchPlan,
    *,
    fidelity: str,
    epochs: int,
) -> CellSpec:
    from computronium.lab.cell import CellSpec
    from computronium.lab.knobs import reads
    from computronium.lab.space import arm

    box = reference
    for name, knob in knobs.items():
        if isinstance(knob, Choice):
            box = arm(box, name, knob.suggest(trial, name))
    params = {
        name: knob.suggest(trial, name)
        for name, knob in knobs.items()
        if isinstance(knob, Knob) and reads(name, box)
    }
    return CellSpec(
        box=box.with_(params=params),
        task=task,
        seed=seed,
        epochs=epochs,
        fidelity=fidelity,
        batch_limit=plan.batch_limit,
        param_budget=plan.param_budget,
        timeout_s=plan.timeout_s,
        threads=plan.threads,
    )


def _respec(spec: CellSpec, *, fidelity: str, epochs: int) -> CellSpec:
    """The same arm at a higher rung: its box and seed are held."""
    from dataclasses import replace

    return replace(spec, fidelity=fidelity, epochs=epochs)


def _rank(
    results: Sequence[CellResult], ruler: str, direction: str
) -> list[CellResult]:
    scored = [result for result in results if result.score(ruler) is not None]
    return sorted(
        scored,
        key=lambda result: result.score(ruler) or 0.0,
        reverse=direction == "maximize",
    )


def _study(plan: SearchPlan, task: str):
    import optuna

    from computronium.lab.report import direction_for

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    return optuna.create_study(
        direction=direction_for(task),
        sampler=optuna.samplers.TPESampler(seed=plan.seed),
        storage=plan.storage,
        study_name=plan.study_name,
        load_if_exists=plan.storage is not None,
    )


def _run_bracket(  # ruff: ignore[too-many-locals] - one bracket's own loop
    task: str,
    reference: Box,
    knobs: Mapping[str, Knob | Choice],
    plan: SearchPlan,
    pool: Pool,
    sizes: Sequence[int],
    on_cell: Callable[[CellResult], object] | None = None,
) -> tuple[list[CellResult], list[RungReport]]:
    """Measure each rung, promote the best arms, and stop at the budget."""
    import optuna

    from computronium.lab.space import seed_plan

    study = _study(plan, task)
    if plan.warm_start:
        study.enqueue_trial(dict(plan.warm_start))
    seed = seed_plan(plan.seed, 1)[0]
    ruler = _metric(task, plan.metric)
    direction = _direction(task)
    results: list[CellResult] = []
    rungs: list[RungReport] = []
    arms: list[CellSpec] | None = None
    for index, (fidelity, epochs) in enumerate(_rungs(plan)[: len(sizes)]):
        count = sizes[index]
        if arms is None:
            specs, pending = _draw(
                study,
                count,
                reference,
                knobs,
                task,
                seed,
                plan,
                fidelity=fidelity,
                epochs=epochs,
            )
        else:
            specs = [
                _respec(spec, fidelity=fidelity, epochs=epochs) for spec in arms[:count]
            ]
            pending = []
        measured = []
        for result in pool.map(specs):
            measured.append(result)
            if on_cell is not None:
                on_cell(result)
        results.extend(measured)
        by_key = {result.spec.key(): result for result in measured}
        if pending:
            for trial, spec in zip(pending, specs, strict=True):
                result = by_key.get(spec.key())
                score = None if result is None else result.score(ruler)
                if score is None:
                    study.tell(trial, state=optuna.trial.TrialState.FAIL)
                else:
                    study.tell(trial, score)
        ranked = _rank(measured, ruler, direction)
        promoted = ranked[: sizes[index + 1]] if index + 1 < len(sizes) else []
        rungs.append(
            RungReport(
                fidelity=fidelity,
                epochs=epochs,
                cells=len(measured),
                promoted=len(promoted),
            )
        )
        if not promoted:
            break
        arms = [result.spec for result in promoted]
    return results, rungs


def _draw(
    study: optuna.Study,
    count: int,
    reference: Box,
    knobs: Mapping[str, Knob | Choice],
    task: str,
    seed: int,
    plan: SearchPlan,
    *,
    fidelity: str,
    epochs: int,
) -> tuple[list[CellSpec], list[optuna.Trial]]:
    """The legal draws: a refused categorical box costs no cell.

    The composer's rule reads the box before it trains, so an illegal draw
    is refused for free. The trial is told FAIL and a new one is asked;
    only a legal box reaches the pool.
    """
    import optuna

    from computronium.lab.rungs import compatibility_rule

    pending: list[optuna.Trial] = []
    specs: list[CellSpec] = []
    attempts = 0
    while len(specs) < count and attempts < count * 50:
        attempts += 1
        trial = study.ask()
        spec = _spec(
            trial,
            reference,
            knobs,
            task,
            seed,
            plan,
            fidelity=fidelity,
            epochs=epochs,
        )
        if compatibility_rule(spec) is not None:
            study.tell(trial, state=optuna.trial.TrialState.FAIL)
            continue
        specs.append(spec)
        pending.append(trial)
    return specs, pending


def _direction(task: str) -> str:
    from computronium.lab.report import direction_for

    return direction_for(task)


def _best(
    results: Sequence[CellResult], ruler: str, direction: str
) -> CellResult | None:
    """The best cell at the highest rung that measured one."""
    if not results:
        return None
    top = max(result.spec.epochs for result in results)
    ranked = _rank(
        [result for result in results if result.spec.epochs == top], ruler, direction
    )
    return ranked[0] if ranked else None


def search(
    task: str,
    reference: Box,
    knobs: Mapping[str, Knob | Choice],
    plan: SearchPlan | None = None,
    pool: Pool | None = None,
    on_cell: Callable[[CellResult], object] | None = None,
) -> SearchReport:
    """Search the knobs with TPE, then promote through a halving bracket.

    Args:
        task: The task every cell trains on.
        reference: The base box; each trial's knobs are merged onto it.
        knobs: The hyperparameters to search, keyed by their canonical name
            or axis: a numeric :class:`Knob` or a structural :class:`Choice`.
        plan: What the search may spend; the defaults are a 32-cell bracket.
        pool: The cell pool; a fresh one when omitted.
        on_cell: Called with each measured cell as it lands, so a killed
            bracket keeps what it spent instead of losing the whole run.

    Returns:
        A :class:`SearchReport` with every measured cell, the bracket and the
        best box at the highest rung.

    Raises:
        ValueError: No knob or no trial was declared.
    """
    from computronium.lab.pool import Pool

    settings = plan or SearchPlan()
    if not knobs:
        msg = "a search needs at least one knob"
        raise ValueError(msg)
    if settings.trials <= 0:
        msg = f"a search needs at least one trial, got {settings.trials}"
        raise ValueError(msg)
    sizes = _halving_sizes(settings.trials, settings.eta, len(_rungs(settings)))
    owned = pool is None
    cell_pool = pool or Pool(workers=settings.workers, timeout_s=settings.timeout_s)
    try:
        results, rungs = _run_bracket(
            task, reference, knobs, settings, cell_pool, sizes, on_cell
        )
    finally:
        if owned:
            cell_pool.close()
    ruler = _metric(task, settings.metric)
    direction = _direction(task)
    best = _best(results, ruler, direction)
    return SearchReport(
        trials=settings.trials,
        metric=ruler,
        direction=direction,
        results=tuple(results),
        best=None if best is None else best.spec,
        best_score=None if best is None else best.score(ruler),
        rungs=tuple(rungs),
    )
