"""Search: the full space, its study inside the ExperimentBatch file.

Every choice on the named axes and every numeric setting the sampled
system accepts, within its declared range. A numeric setting is offered
only when the sampled system's own primitive accepts it (read from the
harvested schema, the one home) — a refused draw costs no result. The
Optuna study lives in the same sqlite file; only this parent process
writes trials. Successive halving promotes the best arms to a longer
rung; the budget counts results.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from computronium.experiment.schema.coordinate import Coordinate, Schedule
from computronium.measure.batch import ExperimentBatch, Result, scan_batches
from computronium.measure.legality import LegalityIndex
from computronium.measure.runner import Job, Pool
from computronium.measure.systems import (
    AXES,
    coordinate_for,
    levels_for_task,
    reference_system,
    refusal_for,
    ruler_for,
)

if TYPE_CHECKING:
    import optuna

    from computronium.experiment.schema.harvest import HyperparameterSpec

__all__ = [
    "SearchOutcome",
    "SearchSpec",
    "accepted_numeric",
    "halving_sizes",
    "parse_choices",
    "parse_numeric",
    "run_search",
    "sample_system",
]

#: Task-shaped settings (derived from the task itself), never offered.
_STRUCTURAL = frozenset({"geometry.input_dim", "geometry.output_dim"})
#: Draws attempted per wanted legal draw before the space is called refused.
_DRAW_CAP_PER_WANT = 50
#: Sampler retries after compose refuses a drawn coordinate.
_SAMPLE_RETRIES = 8


@dataclass(frozen=True, slots=True)
class SearchOutcome:
    """One search run: its batch, new rows, total spend and best arm."""

    batch_id: str
    path: Path
    written: int
    ok: int
    spent: int
    stopped: str
    best: dict[str, object] | None
    draws: int = 0
    refused_draws: int = 0
    refusal_reasons: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SearchSpec:
    """Everything one search declares before its first trial."""

    task: str
    trials: int = 32
    choices: str | None = None
    numeric_settings: str | None = None
    eta: int = 2
    epochs: int = 1
    fidelity: str = "L1"
    batch_limit: int = 0
    batch_size: int = 32
    param_budget: int = 50_000
    workers: int = 1
    device: str = "auto"
    seed: int = 0
    question: str | None = None
    batch_id: str | None = None
    levels_override: Mapping[str, Sequence[str]] | None = None


def parse_choices(raw: str | None) -> tuple[str, ...]:
    """Axes to vary: ``all`` (default) or a comma list of axis names."""
    if raw is None or raw == "all":
        return AXES
    axes = tuple(part.strip() for part in raw.split(",") if part.strip())
    unknown = [axis for axis in axes if axis not in AXES]
    if unknown:
        msg = f"unknown axes {unknown}; the axes are {AXES}"
        raise ValueError(msg)
    return axes or AXES


def parse_numeric(raw: str | None) -> frozenset[str] | None:
    """Numeric settings to offer: ``None`` for all, else the named settings."""
    if raw is None or raw == "all":
        return None
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def _numeric_wanted(key: str, wanted: frozenset[str] | None) -> bool:
    return wanted is None or key in wanted or key.split(".", 1)[-1] in wanted


def accepted_numeric(coordinate: Coordinate) -> dict[str, HyperparameterSpec]:
    """The numeric settings this system accepts, with declared domains.

    Read from the harvested schema's active space for the coordinate's
    own primitives, so a setting the system refuses is never offered.
    """
    from computronium.experiment.schema.harvest import harvest_schema

    active = harvest_schema().active(coordinate)
    offered: dict[str, HyperparameterSpec] = {}
    for spec in active.specs:
        if (
            spec.domain.members is not None
            or spec.domain.lo is None
            or spec.domain.hi is None
        ):
            continue
        key = f"{spec.axis_name}.{spec.name}"
        if key not in _STRUCTURAL:
            offered[key] = spec
    if _dual_beta_pairing(coordinate):
        offered.pop("credit.beta", None)
    return offered


def _dual_beta_pairing(coordinate: Coordinate) -> bool:
    """Whether this pairing names the PC-ALM dual scale twice.

    ``dynamics.beta`` and a dual credit's ``credit.beta`` are one scale
    (``PC_ALM_DUAL_CREDITS`` in ``ontology.system``, which refuses a
    box naming both unequal); search offers the dynamics side only.
    """
    from computronium.ontology.system import PC_ALM_DUAL_CREDITS

    return coordinate.dynamics == "pc_alm" and coordinate.credit in PC_ALM_DUAL_CREDITS


def _sample_value(spec: HyperparameterSpec, rng: random.Random) -> float | int:
    lo, hi = spec.domain.lo, spec.domain.hi
    if lo is None or hi is None:
        return 0.0
    if isinstance(lo, int) and isinstance(hi, int):
        return rng.randint(int(lo), int(hi))
    lo_f, hi_f = float(lo), float(hi)
    if spec.domain.scale.value == "log" and lo_f > 0:
        return math.exp(rng.uniform(math.log(lo_f), math.log(hi_f)))
    return rng.uniform(lo_f, hi_f)


def sample_system(
    task: str,
    *,
    reference: Coordinate,
    choices: Sequence[str] = AXES,
    numeric: frozenset[str] | None = None,
    rng: random.Random,
    levels: Mapping[str, Sequence[str]] | None = None,
    device: str = "auto",
    index: LegalityIndex | None = None,
) -> Coordinate:
    """One legal system: conditional axes, accepted numerics in range.

    Raises:
        ValueError: Every draw was refused by the declared legality index;
            the message carries the last named reason.
    """
    available = levels_for_task(task) if levels is None else levels
    legality = (
        LegalityIndex(task, reference, available, device=device)
        if index is None
        else index
    )
    last: str | None = None
    for _ in range(_SAMPLE_RETRIES):
        drawn, reason = legality.draw(choices, rng)
        if drawn is None:
            last = reason
            continue
        axes: dict[str, str] = {
            axis: drawn.get(axis, str(getattr(reference, axis))) for axis in AXES
        }
        base = coordinate_for(axes, task, device=device)
        params = dict(base.params)
        for key, spec in accepted_numeric(base).items():
            if _numeric_wanted(key, numeric):
                params[key] = _sample_value(spec, rng)
        coordinate = Coordinate(**axes, params=params)  # type: ignore[arg-type]
        refusal = refusal_for(coordinate, task, device=device)
        if refusal is None:
            return coordinate
        last = refusal
    msg = f"no legal {task} coordinate: {last or 'no declared value'}"
    raise ValueError(msg)


def halving_sizes(budget: int, eta: int, rungs: int) -> tuple[int, ...]:
    """The largest successive-halving bracket that spends the whole budget.

    Leftover rows join the first rung: that rung is the exploration rung, and
    a budget with no row left for promotion is a one-rung bracket, never an
    unspent result.
    """
    if budget < 1:
        msg = f"a bracket needs a positive result budget, got {budget}"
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
            rows.append(max(1, math.ceil(rows[-1] / eta)))
        return tuple(rows)

    best = sizes(1)
    for start in range(1, budget + 1):
        candidate = sizes(start)
        if sum(candidate) > budget:
            break
        best = candidate
    if budget < sum(best):
        return (budget,)
    return (best[0] + budget - sum(best), *best[1:])


def _trial_params(
    coordinate: Coordinate,
    reference: Coordinate,
    choices: Sequence[str],
    numeric: frozenset[str] | None,
) -> dict[str, object]:
    """Optuna params naming exactly what ``_ask_system`` would suggest."""
    params: dict[str, object] = {axis: getattr(coordinate, axis) for axis in choices}
    _ = reference
    from computronium.experiment.schema.harvest import harvest_schema

    active = harvest_schema().active(coordinate)
    for spec in active.specs:
        if (
            spec.domain.members is not None
            or spec.domain.lo is None
            or spec.domain.hi is None
        ):
            continue
        key = f"{spec.axis_name}.{spec.name}"
        if key in _STRUCTURAL or not _numeric_wanted(key, numeric):
            continue
        if key == "credit.beta" and _dual_beta_pairing(coordinate):
            continue
        value = active.values.get(key, coordinate.params.get(key))
        lo, hi = spec.domain.lo, spec.domain.hi
        if isinstance(value, int | float) and float(lo) <= float(value) <= float(hi):
            params[key] = value
    return params


def _ask_system(
    study: optuna.Study,
    task: str,
    reference: Coordinate,
    choices: Sequence[str],
    numeric: frozenset[str] | None,
    levels: Mapping[str, Sequence[str]],
    *,
    device: str,
    drawn: Mapping[str, str] | None = None,
) -> tuple[optuna.Trial, Coordinate]:
    """Ask the study for one system; a conditional draw is enqueued first.

    The legality index proposes the named axes, so the study never samples
    a value the declared rules already refuse. The full levels are still
    suggested, because Optuna requires one fixed distribution per parameter
    across trials; the enqueued values are the conditional draw. Numeric
    settings remain the study's own suggestion. A queued trial (warm start or
    promotion) passes ``drawn=None`` and supplies the full parameter set.
    """
    if drawn is not None:
        study.enqueue_trial(dict(drawn))
    trial = study.ask()
    axes = {axis: str(getattr(reference, axis)) for axis in AXES}
    for axis in choices:
        axes[axis] = str(trial.suggest_categorical(axis, list(levels[axis])))
    base = coordinate_for(axes, task, device=device)
    params = dict(base.params)
    for key, spec in accepted_numeric(base).items():
        if not _numeric_wanted(key, numeric):
            continue
        lo, hi = spec.domain.lo, spec.domain.hi
        if lo is None or hi is None:
            continue
        if lo == hi:
            params[key] = lo
        elif isinstance(lo, int) and isinstance(hi, int):
            params[key] = trial.suggest_int(key, int(lo), int(hi))
        elif spec.domain.scale.value == "log" and float(lo) > 0:
            params[key] = trial.suggest_float(key, float(lo), float(hi), log=True)
        else:
            params[key] = trial.suggest_float(key, float(lo), float(hi))
    return trial, Coordinate(**axes, params=params)  # type: ignore[arg-type]


def _warm_params(
    results_dir: Path,
    task: str,
    reference: Coordinate,
    choices: Sequence[str],
    numeric: frozenset[str] | None,
    levels: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, object] | None:
    """The best measured system for the task, or the reference, as a trial."""
    metric, direction, _ = ruler_for(task)
    best_row: Result | None = None
    best_score: float | None = None
    for snap in scan_batches(results_dir):
        for row in snap.results:
            if row.task != task or row.status != "ok" or row.metric != metric:
                continue
            score = row.score()
            if score is None:
                continue
            if (
                best_score is None
                or (direction == "maximize" and score > best_score)
                or (direction != "maximize" and score < best_score)
            ):
                best_row, best_score = row, score
    candidates: list[Coordinate] = []
    if best_row is not None:
        candidates.append(Coordinate.from_dict(dict(best_row.system)))  # type: ignore[arg-type]
    candidates.append(reference)
    available = levels_for_task(task) if levels is None else levels
    for coordinate in candidates:
        if any(
            getattr(coordinate, axis) not in available[axis]
            for axis in choices
            if axis in available
        ):
            continue
        params = _trial_params(coordinate, reference, choices, numeric)
        if params:
            return params
    return None


def _schedule(
    task: str,
    epochs: int,
    *,
    fidelity: str,
    batch_limit: int,
    batch_size: int,
    param_budget: int,
    device: str,
) -> Schedule:
    return Schedule(
        fidelity=fidelity,
        seed=0,
        n_seeds=1,
        epochs=epochs,
        batch_limit=batch_limit,
        budget_id=f"{fidelity}_measure",
        task_id=task,
        batch_size=batch_size,
        param_budget=param_budget,
        device=device,
    )


class _SearchRun:
    """One search run's mutable state: batch, study, pool, spend."""

    def __init__(
        self,
        batch: ExperimentBatch,
        study: optuna.Study,
        pool: Pool,
        spec: SearchSpec,
        reference: Coordinate,
        levels: Mapping[str, Sequence[str]],
        timeout_for: Callable[[Job], float] | None,
        max_new: int | None,
    ) -> None:
        self.batch = batch
        self.study = study
        self.pool = pool
        self.task = spec.task
        self.reference = reference
        self.choices = parse_choices(spec.choices)
        self.numeric = parse_numeric(spec.numeric_settings)
        self.levels = levels
        self.fidelity = spec.fidelity
        self.batch_limit = spec.batch_limit
        self.batch_size = spec.batch_size
        self.param_budget = spec.param_budget
        self.device = spec.device
        self.timeout_for = timeout_for
        self.max_new = max_new
        self.written_new = 0
        self.ok_new = 0
        self.draws = 0
        self.refused_new = 0
        self.refusal_reasons: Counter[str] = Counter()
        self.exhausted = False
        self.warm_pending = False
        self.pending_warm = False
        self.rng = random.Random(spec.seed)  # ruff: ignore[suspicious-non-cryptographic-random-usage] - search proposals, not crypto
        self.index = LegalityIndex(spec.task, reference, levels, device=spec.device)
        self.known_ok = {row.key for row in batch.results() if row.status == "ok"}
        from computronium.experiment.kernel.search_space import compiled_void_rules

        self._void_rules = compiled_void_rules()

    def _refusal_reason(self, coordinate: Coordinate) -> str | None:
        """The named legality reason this draw may not spend a result."""
        from computronium.experiment.kernel.search_space import void_refusal

        refusal = refusal_for(coordinate, self.task, device=self.device)
        if refusal is not None:
            return refusal
        return void_refusal(self._void_rules, coordinate, self.task)

    @property
    def capped(self) -> bool:
        """Whether the caller-imposed new-results cap is reached."""
        return self.max_new is not None and self.written_new >= self.max_new

    def _schedule(self, epochs: int) -> Schedule:
        return _schedule(
            self.task,
            epochs,
            fidelity=self.fidelity,
            batch_limit=self.batch_limit,
            batch_size=self.batch_size,
            param_budget=self.param_budget,
            device=self.device,
        )

    def key(self, coordinate: Coordinate, epochs: int) -> str:
        """The measurement key a stored success at this rung would carry."""
        return coordinate.measurement_key(self._schedule(epochs))

    def measure(
        self, trial: optuna.Trial, coordinate: Coordinate, epochs: int
    ) -> Result:
        """Run one arm; tell its trial; append its row under the trial number."""
        import optuna

        job = Job(coordinate=coordinate, schedule=self._schedule(epochs))
        if self.timeout_for is not None:
            job = replace(job, timeout_s=self.timeout_for(job))
        result = self.pool.run(job)
        row = replace(result, trial=trial.number)
        attempt = self.batch.append(row)
        if attempt is not None:
            row = replace(row, attempt=attempt)
            self.written_new += 1
            if row.status == "ok":
                self.ok_new += 1
                self.known_ok.add(row.key)
        trial.set_user_attr("epochs", epochs)
        score = result.score()
        if score is None:
            self.study.tell(trial, state=optuna.trial.TrialState.FAIL)
        else:
            self.study.tell(trial, score)
        return row

    def _spent(self, coordinate: Coordinate, epochs: int) -> bool:
        """Whether this arm costs no row; count its named refusal reason."""
        reason = self._refusal_reason(coordinate)
        if reason is not None:
            self.refused_new += 1
            self.refusal_reasons[reason] += 1
            return True
        return self.key(coordinate, epochs) in self.known_ok

    def spend(self, count: int, epochs: int) -> list[Result]:
        """Measure new legal draws at one rung until ``count`` rows are stored.

        A refused draw costs no result, and a draw that duplicates a stored
        success is replaced: the rung's declared size is its row count.
        """
        import optuna

        rows: list[Result] = []
        attempts = 0
        cap = max(_DRAW_CAP_PER_WANT, count * _DRAW_CAP_PER_WANT)
        while len(rows) < count and attempts < cap and not self.capped:
            attempts += 1
            self.draws += 1
            if self.pending_warm:
                self.pending_warm = False
                drawn = None
            else:
                drawn, reason = self.index.draw(self.choices, self.rng)
                if drawn is None:
                    self.refused_new += 1
                    self.refusal_reasons[reason or "no declared value"] += 1
                    continue
            trial, coordinate = _ask_system(
                self.study,
                self.task,
                self.reference,
                self.choices,
                self.numeric,
                self.levels,
                device=self.device,
                drawn=drawn,
            )
            if self._spent(coordinate, epochs):
                self.study.tell(trial, state=optuna.trial.TrialState.FAIL)
                continue
            rows.append(self.measure(trial, coordinate, epochs))
        self.exhausted = attempts >= cap and len(rows) < count
        return rows

    def promote(
        self, arms: Sequence[Coordinate], epochs: int
    ) -> list[tuple[Coordinate, Result]]:
        """Re-measure promoted arms at the longer rung, one trial each."""
        measured: list[tuple[Coordinate, Result]] = []
        for coordinate in arms:
            if self.capped:
                break
            self.draws += 1
            self.study.enqueue_trial(
                _trial_params(coordinate, self.reference, self.choices, self.numeric)
            )
            trial, asked = _ask_system(
                self.study,
                self.task,
                self.reference,
                self.choices,
                self.numeric,
                self.levels,
                device=self.device,
            )
            if self._spent(asked, epochs):
                import optuna

                self.study.tell(trial, state=optuna.trial.TrialState.FAIL)
                continue
            measured.append((asked, self.measure(trial, asked, epochs)))
        return measured


def _ranked(rows: Sequence[Result], direction: str) -> list[Result]:
    scored = [row for row in rows if row.score() is not None]
    return sorted(
        scored,
        key=lambda row: row.score() or 0.0,
        reverse=direction == "maximize",
    )


def run_search(
    results_dir: Path,
    spec: SearchSpec,
    *,
    timeout_for: Callable[[Job], float] | None = None,
    supervise: bool = True,
    max_new_results: int | None = None,
) -> SearchOutcome:
    """Search one task into one ExperimentBatch (fresh, or resumed by spec id).

    ``spec.trials`` is the total results budget recorded in the header;
    a resumed search continues its study until that budget is spent.
    """
    from computronium.measure.loop import Supervisor

    root = Path(results_dir)
    supervisor = Supervisor(root) if supervise else None
    if supervisor is not None:
        supervisor.acquire()
    try:
        return _run_search_body(root, spec, timeout_for, max_new_results)
    finally:
        if supervisor is not None:
            supervisor.release()


def _promotion_epochs(spec: SearchSpec) -> int:
    return max(3, spec.epochs + 1)


def _declared_search(
    spec: SearchSpec, metric: str, direction: str
) -> dict[str, object]:
    return {
        "choices": list(parse_choices(spec.choices)),
        "numeric_settings": spec.numeric_settings or "all",
        "eta": spec.eta,
        "budget": spec.trials,
        "epochs": [spec.epochs, _promotion_epochs(spec)],
        "seed": spec.seed,
        "task": spec.task,
        "metric": metric,
        "direction": direction,
    }


def _open_search_batch(
    results_dir: Path, spec: SearchSpec, declared_search: Mapping[str, object]
) -> tuple[ExperimentBatch, Path]:
    header: dict[str, object] = {
        "question": spec.question or f"search {spec.task}",
        "proposed_by": "search",
        "kind": "search",
        "declared": {"search": dict(declared_search)},
        "tasks": [spec.task],
        "seeds": [0],
        "epochs": spec.epochs,
        "fidelity": spec.fidelity,
        "max_results": spec.trials,
    }
    results_dir.mkdir(parents=True, exist_ok=True)
    if spec.batch_id is not None:
        path = results_dir / f"{spec.batch_id}.sqlite3"
        if path.exists():
            batch = ExperimentBatch.open(path)
            recorded = batch.header.get("declared")
            recorded_search = (
                recorded.get("search") if isinstance(recorded, Mapping) else None
            )
            if recorded_search != dict(declared_search):
                msg = f"{path.name} declares a different search; start a new ExperimentBatch"
                raise ValueError(msg)
            return batch, path
        return ExperimentBatch.create(path, header), path
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = results_dir / f"search-{spec.task}-{stamp}.sqlite3"
    counter = 2
    while path.exists():
        path = results_dir / f"search-{spec.task}-{stamp}-{counter}.sqlite3"
        counter += 1
    return ExperimentBatch.create(path, header), path


def _fresh_bracket(
    run: _SearchRun, spec: SearchSpec, results_dir: Path, direction: str
) -> str:
    """Warm start, first rung, promotion: one successive-halving bracket."""
    warm = _warm_params(
        results_dir, spec.task, run.reference, run.choices, run.numeric, run.levels
    )
    if warm:
        run.study.enqueue_trial(warm)
        run.pending_warm = True
    sizes = halving_sizes(spec.trials, spec.eta, 2)
    rung_rows = run.spend(sizes[0], spec.epochs)
    if run.exhausted and not rung_rows:
        return "draws exhausted: the sampled space refuses everything"
    promoted = _ranked(rung_rows, direction)[: sizes[1]] if len(sizes) > 1 else []
    if promoted and not run.capped:
        run.promote(
            [Coordinate.from_dict(dict(row.system)) for row in promoted],  # type: ignore[arg-type]
            _promotion_epochs(spec),
        )
    if run.exhausted and promoted:
        return "draws exhausted after the first rung"
    return "budget spent"


def _resumed_bracket(
    run: _SearchRun, spec: SearchSpec, existing: Sequence[Result], direction: str
) -> str:
    """Finish the bracket a prior run started: fill the first rung, then promote.

    The stored rows are the bracket's state: short-rung rows count toward the
    first rung, and long-rung rows are promotions already spent. A duplicate
    draw is replaced inside ``spend``, so the resumed run cannot under-spend
    because a sampled arm was already stored.
    """
    sizes = halving_sizes(spec.trials, spec.eta, 2)
    long_rung = _promotion_epochs(spec)
    short_rows = [row for row in existing if row.epochs_run == spec.epochs]
    missing = max(0, sizes[0] - len(short_rows))
    grown = run.spend(missing, spec.epochs) if missing else []
    rung_rows = short_rows + grown
    if run.exhausted and not grown:
        return "draws exhausted: the sampled space refuses everything"
    already = {row.key for row in existing if row.epochs_run == long_rung}
    arms: list[Coordinate] = []
    if len(sizes) > 1:
        for row in _ranked(rung_rows, direction):
            coordinate = Coordinate.from_dict(dict(row.system))  # type: ignore[arg-type]
            if run.key(coordinate, long_rung) not in already:
                arms.append(coordinate)
                if len(arms) == sizes[1]:
                    break
    if arms and not run.capped:
        run.promote(arms, long_rung)
    if run.exhausted and arms:
        return "draws exhausted after the first rung"
    return "budget spent"


def _best_payload(rows: Sequence[Result], direction: str) -> dict[str, object] | None:
    """The best result row by the task's primary metric, as outcome data."""
    ranked = _ranked(rows, direction)
    if not ranked:
        return None
    top = ranked[0]
    return {
        "value": top.score(),
        "metric": top.metric,
        "system": dict(top.system),
        "key": top.key,
        "trial": top.trial,
        "seed": top.seed,
    }


def _study_for(path: Path, spec: SearchSpec, direction: str) -> optuna.Study:
    """The Optuna study carried by one search ExperimentBatch file."""
    import optuna

    optuna_direction: Literal["maximize", "minimize"] = (
        "maximize" if direction == "maximize" else "minimize"
    )
    return optuna.create_study(
        direction=optuna_direction,
        sampler=optuna.samplers.TPESampler(seed=spec.seed),
        storage=f"sqlite:///{path.resolve()}",
        study_name=f"measure-{spec.task}",
        load_if_exists=True,
    )


def _run_search_body(
    results_dir: Path,
    spec: SearchSpec,
    timeout_for: Callable[[Job], float] | None,
    max_new_results: int | None,
) -> SearchOutcome:
    import optuna

    from computronium.experiment.registry.task_registry import get_task_registry

    if spec.task not in get_task_registry():
        msg = f"unknown task {spec.task!r}"
        raise ValueError(msg)
    if spec.trials < 1:
        msg = f"a search needs a positive trials budget, got {spec.trials}"
        raise ValueError(msg)
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    reference = reference_system(spec.task, device=spec.device)
    levels = (
        levels_for_task(spec.task)
        if spec.levels_override is None
        else spec.levels_override
    )
    metric, direction, _ = ruler_for(spec.task)
    declared_search = _declared_search(spec, metric, direction)
    batch, path = _open_search_batch(results_dir, spec, declared_search)
    study = _study_for(path, spec, direction)
    stored = batch.results()
    run = _SearchRun(
        batch,
        study,
        Pool(workers=spec.workers),
        spec,
        reference,
        levels,
        timeout_for,
        max_new_results,
    )
    try:
        if not stored:
            stopped = _fresh_bracket(run, spec, results_dir, direction)
        else:
            stopped = _resumed_bracket(run, spec, stored, direction)
    finally:
        run.pool.close()
        batch.close()
    rows = scan_batches(path)[0].results
    best = _best_payload(rows, direction)
    if run.capped:
        stopped = "stopped by the new-results cap"
    return SearchOutcome(
        batch_id=batch.id,
        path=path,
        written=run.written_new,
        ok=run.ok_new,
        spent=len(rows),
        stopped=stopped,
        best=best,
        draws=run.draws,
        refused_draws=run.refused_new,
        refusal_reasons=dict(run.refusal_reasons),
    )
