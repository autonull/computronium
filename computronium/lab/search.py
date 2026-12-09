"""The lab's search: TPE over the knobs, a promotion pass at higher fidelity.

Optuna owns the sampler. The study is asked in batches of one worker each,
the batch is evaluated by the pool, and each trial is told its score. A
failed cell is a failed trial, never a zero. The best quarter is promoted
to the next fidelity with more epochs: that is the whole adaptive schedule.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from computronium.lab.cell import CellResult, CellSpec
    from computronium.lab.pool import Pool
    from computronium.lab.space import Box

__all__ = ["Knob", "SearchPlan", "SearchReport", "search"]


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
class SearchPlan:
    """What one search spends, before it sees a result."""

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
    promote: int = 4
    promotion_epochs: int = 3
    max_seconds: float | None = None


@dataclass(frozen=True, slots=True)
class SearchReport:
    """What the search spent and what it found."""

    trials: int
    metric: str
    direction: str
    results: tuple[CellResult, ...]
    best: CellSpec | None
    best_score: float | None

    def to_dict(self) -> dict[str, object]:
        return {
            "trials": self.trials,
            "metric": self.metric,
            "direction": self.direction,
            "best": None if self.best is None else self.best.to_dict(),
            "best_score": self.best_score,
        }


def _objective(task: str):
    from computronium.experiment.registry.task_registry import get_task_registry

    spec = get_task_registry().get(task)
    return next((o for o in spec.objectives if o.name == spec.primary_objective), None)


def _metric(task: str, metric: str | None) -> str:
    from computronium.lab.report import metric_for

    return metric or metric_for(task)


def _spec(
    trial: object,
    reference: Box,
    knobs: Mapping[str, Knob],
    task: str,
    seed: int,
    plan: SearchPlan,
) -> CellSpec:
    from computronium.lab.cell import CellSpec

    return CellSpec(
        box=reference.with_(
            params={name: knob.suggest(trial, name) for name, knob in knobs.items()}
        ),
        task=task,
        seed=seed,
        epochs=plan.epochs,
        fidelity=plan.fidelity,
        batch_limit=plan.batch_limit,
        param_budget=plan.param_budget,
        timeout_s=plan.timeout_s,
        threads=plan.threads,
    )


def _rank(
    results: Sequence[CellResult], ruler: str, direction: str
) -> list[CellResult]:
    scored = [result for result in results if result.score(ruler) is not None]
    return sorted(
        scored,
        key=lambda result: result.score(ruler) or 0.0,
        reverse=direction == "maximize",
    )


def _search_knobs(
    task: str,
    reference: Box,
    knobs: Mapping[str, Knob],
    plan: SearchPlan,
    pool: Pool,
) -> tuple[object, list[CellResult]]:
    """Run the L0 trials in worker-sized batches; return the study and rows."""
    import optuna

    from computronium.lab.space import seed_plan

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    from computronium.lab.report import direction_for

    study = optuna.create_study(
        direction=direction_for(task),
        sampler=optuna.samplers.TPESampler(seed=plan.seed),
    )
    seed = seed_plan(plan.seed, 1)[0]
    results: list[CellResult] = []
    spent = 0
    deadline = None if plan.max_seconds is None else time.monotonic() + plan.max_seconds
    while spent < plan.trials:
        if deadline is not None and time.monotonic() >= deadline:
            break
        batch = min(max(1, plan.workers), plan.trials - spent)
        pending = [study.ask() for _ in range(batch)]
        specs = [_spec(trial, reference, knobs, task, seed, plan) for trial in pending]
        measured = list(pool.map(specs))
        results.extend(measured)
        by_key = {result.spec.key(): result for result in measured}
        ruler = _metric(task, plan.metric)
        for trial, spec in zip(pending, specs, strict=True):
            result = by_key.get(spec.key())
            score = None if result is None else result.score(ruler)
            if score is None:
                study.tell(trial, state=optuna.trial.TrialState.FAIL)
            else:
                study.tell(trial, score)
        spent += batch
    return study, results


def _promote(
    ranked: Sequence[CellResult],
    plan: SearchPlan,
    pool: Pool,
    fidelity: str,
) -> list[CellResult]:
    """Re-measure the best distinct boxes at the next fidelity and epoch count."""
    from computronium.lab.cell import CellSpec

    seen: set[str] = set()
    specs: list[CellSpec] = []
    for result in ranked:
        key = result.spec.box.key()
        if key in seen:
            continue
        seen.add(key)
        specs.append(
            CellSpec(
                box=result.spec.box,
                task=result.spec.task,
                seed=result.spec.seed,
                epochs=plan.promotion_epochs,
                fidelity=fidelity,
                param_budget=plan.param_budget,
                timeout_s=plan.timeout_s,
                threads=plan.threads,
            )
        )
        if len(specs) >= plan.promote:
            break
    return list(pool.map(specs))


def search(
    task: str,
    reference: Box,
    knobs: Mapping[str, Knob],
    plan: SearchPlan | None = None,
    pool: Pool | None = None,
) -> SearchReport:
    """Search the knobs with TPE, then promote the best quarter.

    Args:
        task: The task every cell trains on.
        reference: The base box; each trial's knobs are merged onto it.
        knobs: The hyperparameters to search, keyed by their canonical name.
        plan: What the search may spend; the defaults are a 32-trial L0 run.
        pool: The cell pool; a fresh one when omitted.

    Returns:
        A :class:`SearchReport` with every measured cell and the best box.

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
    owned = pool is None
    cell_pool = pool or Pool(workers=settings.workers, timeout_s=settings.timeout_s)
    from computronium.lab.report import direction_for

    try:
        ruler = _metric(task, settings.metric)
        direction = direction_for(task)
        _, results = _search_knobs(task, reference, knobs, settings, cell_pool)
        ranked = _rank(results, ruler, direction)
        if settings.promote > 0 and ranked:
            fidelity = "L1" if settings.fidelity == "L0" else settings.fidelity
            promoted = _promote(ranked, settings, cell_pool, fidelity)
            results.extend(promoted)
            ranked = _rank(results, ruler, direction)
    finally:
        if owned:
            cell_pool.close()
    best = ranked[0] if ranked else None
    return SearchReport(
        trials=settings.trials,
        metric=ruler,
        direction=direction,
        results=tuple(results),
        best=None if best is None else best.spec,
        best_score=None if best is None else best.score(ruler),
    )
