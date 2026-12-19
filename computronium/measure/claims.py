"""Claims: whether a comparison may be called a claim, computed from the files.

A ``confirm`` ExperimentBatch freezes its metric, margin, error rate, systems
and disjoint seed lists in its header before anything runs. This module reads
that header back against every ExperimentBatch file — freshness by scanning
earlier files, starts-up results under the same code version, a direction
check that predates the batch, matched tuning amounts — and combines the
confirmation lists with the frozen schedule's boundary (``sequential``:
one look per pair, ``looks=1`` for a fixed-n claim), a sign-flip
permutation p and MDE, so the verdict, the power gate and the early stop
read one interval. Exploratory comparisons (scans and
``report --compare``) are descriptive only and always carry q-values.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, cast

if TYPE_CHECKING:
    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.measure.batch import BatchSnapshot, Result
    from computronium.validation.preregistration import SequentialComparison

__all__ = [
    "compare_pair",
    "evaluate_claims",
    "exploratory_comparisons",
    "freeze_confirm",
    "fresh_seed_lists",
    "margin_for",
    "paired_stats",
    "pool_effects",
    "sequential_step",
    "tuning_within_factor",
]

#: The house floor of seeds per confirmation list (a rule, not statistics).
CONFIRM_PER_LIST = 5
_CONFIRM_LISTS = 2


def margin_for(task: str) -> float:
    """The smallest effect worth claiming on ``task`` (one resolvable unit)."""
    try:
        from computronium.experiment.registry.task_registry import get_task_registry

        resolution = get_task_registry().get(task).resolution
    except Exception:  # ruff: ignore[blind-except] - an unknown task keeps the point margin
        resolution = None
    return max(0.01, 1.0 / resolution) if resolution else 0.01


def tuning_within_factor(amounts: Sequence[int], factor: float) -> bool:
    """Whether every declared tuning budget is within ``factor`` of the rest.

    ``factor`` is at least 1: the largest budget may exceed the smallest by
    that ratio, and no further. Budgets of zero must all be zero.
    """
    if factor < 1.0:
        return False
    low, high = min(amounts), max(amounts)
    return high == low if low == 0 else high <= factor * low


def freeze_confirm(
    task: str,
    systems: Sequence[Coordinate],
    confirm_seeds: Sequence[Sequence[int]],
    *,
    margin: float | None = None,
    alpha: float = 0.05,
    tuning_factor: float = 1.0,
    tuning_results: Sequence[int] | None = None,
) -> dict[str, object]:
    """The frozen ``confirm`` header block for one comparison set.

    ``systems`` are in comparison order: treatments first, the reference
    last. The lists must be at least two and disjoint, before anything runs.
    The declared tuning budgets must match within ``tuning_factor``; a batch
    whose arms spent different effort is refused here, not argued about after
    it runs.
    """
    from computronium.measure.systems import ruler_for

    lists = [[int(seed) for seed in one] for one in confirm_seeds]
    flat = [seed for one in lists for seed in one]
    if len(lists) < 2 or any(not one for one in lists) or len(flat) != len(set(flat)):
        msg = "a confirm batch freezes at least two disjoint, non-empty seed lists"
        raise ValueError(msg)
    metric, direction, _bar = ruler_for(task)
    amounts = list(tuning_results or [0] * len(systems))
    if not tuning_within_factor(amounts, tuning_factor):
        msg = (
            f"unequal tuning budgets {amounts} exceed factor {tuning_factor}; "
            "every comparison arm declares the same effort"
        )
        raise ValueError(msg)
    block: dict[str, object] = {
        "metric": metric,
        "direction": direction,
        "margin": margin_for(task) if margin is None else float(margin),
        "alpha": float(alpha),
        "tuning_factor": float(tuning_factor),
        "confirm_seeds": lists,
        "systems": [
            {
                "system": system.to_dict(),
                "system_hash": system.cell_key(),
                "tuning_file": None,
                "tuning_results": int(amounts[i]) if i < len(amounts) else 0,
            }
            for i, system in enumerate(systems)
        ],
        "replicate_families": [],
    }
    return block


def fresh_seed_lists(
    snapshots: Sequence[BatchSnapshot],
    system_hashes: Sequence[str],
    task: str,
    *,
    n_lists: int = _CONFIRM_LISTS,
    per_list: int = CONFIRM_PER_LIST,
) -> list[list[int]]:
    """Disjoint seed lists unused by these systems on this task in any file."""
    wanted = set(system_hashes)
    used = {
        row.seed
        for snap in snapshots
        for row in snap.results
        if row.task == task and row.system_hash in wanted
    }
    start = max(used) + 1 if used else 0
    return [
        list(range(start + i * per_list, start + (i + 1) * per_list))
        for i in range(n_lists)
    ]


def paired_stats(
    diffs: Sequence[float], *, alpha: float = 0.05, seed: int = 0
) -> dict[str, object]:
    """Effect, interval, p-value and MDE for signed paired differences.

    Positive means the treatment is better (the caller signs the diffs).
    """
    values = [float(d) for d in diffs]
    n = len(values)
    if n == 0:
        return {
            "n": 0,
            "effect": None,
            "lo": None,
            "hi": None,
            "p_value": None,
            "mde": None,
            "var_mean": None,
        }
    effect = statistics.fmean(values)
    if n == 1:
        return {
            "n": 1,
            "effect": effect,
            "lo": None,
            "hi": None,
            "p_value": None,
            "mde": float("inf"),
            "var_mean": None,
        }
    from computronium.validation.preregistration import minimum_detectable_effect
    from computronium.validation.statistics import bootstrap_percentile_ci, sign_flip_p

    lo, hi = bootstrap_percentile_ci(values, alpha=alpha, n_boot=10_000, seed=seed)
    return {
        "n": n,
        "effect": effect,
        "lo": float(lo),
        "hi": float(hi),
        "p_value": sign_flip_p(values),
        "mde": float(minimum_detectable_effect(lo, hi, n, alpha=alpha)),
        "var_mean": statistics.variance(values) / n,
    }


def pool_effects(per_task: Sequence[Mapping[str, object]]) -> dict[str, object] | None:
    """Fixed-effect pool over per-task effects, with Cochran's Q and I²."""
    usable = [
        (float(cast("float", e["effect"])), float(cast("float", e["var_mean"])))
        for e in per_task
        if e.get("effect") is not None
        and isinstance(e.get("var_mean"), int | float)
        and float(cast("float", e["var_mean"])) > 0
    ]
    if len(usable) < 2:
        return None
    weights = [1.0 / var for _, var in usable]
    total_w = sum(weights)
    pooled = sum(w * effect for w, (effect, _) in zip(weights, usable, strict=True))
    pooled /= total_w
    q_stat = sum(
        w * (effect - pooled) ** 2
        for w, (effect, _) in zip(weights, usable, strict=True)
    )
    df = len(usable) - 1
    i2 = max(0.0, (q_stat - df) / q_stat) if q_stat > 0 else 0.0
    return {
        "effect": pooled,
        "q": q_stat,
        "df": df,
        "i2": i2,
        "n_tasks": len(usable),
        "depends_on_task": i2 > 0.5,
    }


def _first_ok(
    snapshots: Sequence[BatchSnapshot],
) -> dict[tuple[str, str, int], Result]:
    """The first successful row per (task, system, seed), in scan order."""
    found: dict[tuple[str, str, int], Result] = {}
    for snap in snapshots:
        for row in snap.results:
            key = (row.task, row.system_hash, row.seed)
            if row.status == "ok" and row.score() is not None and key not in found:
                found[key] = row
    return found


def _signed(treatment: float, control: float, direction: str) -> float:
    """A paired difference signed so positive means the treatment is better."""
    return treatment - control if direction != "minimize" else control - treatment


def _diffs_for(
    first_ok: Mapping[tuple[str, str, int], Result],
    task: str,
    treatment_hash: str,
    control_hash: str,
    seeds: Sequence[int],
    *,
    metric: str | None = None,
) -> list[float]:
    diffs: list[float] = []
    for seed in seeds:
        treated = first_ok.get((task, treatment_hash, seed))
        control = first_ok.get((task, control_hash, seed))
        if treated is None or control is None:
            continue
        name = metric or treated.metric
        t_val, c_val = treated.metrics.get(name), control.metrics.get(name)
        if t_val is None or c_val is None:
            continue
        diffs.append(_signed(t_val, c_val, treated.direction))
    return diffs


def _seeds_for(
    first_ok: Mapping[tuple[str, str, int], Result], task: str, system_hash: str
) -> list[int]:
    return sorted(
        seed
        for (row_task, row_hash, seed) in first_ok
        if row_task == task and row_hash == system_hash
    )


def compare_pair(
    snapshots: Sequence[BatchSnapshot],
    treatment_hash: str,
    control_hash: str,
    *,
    alpha: float = 0.05,
) -> dict[str, object]:
    """A requested comparison over all files: per-task effects plus pooling.

    Descriptive only — spanning batches or code versions cannot be a claim.
    """
    first_ok = _first_ok(snapshots)
    tasks = sorted({
        task
        for (task, row_hash, _) in first_ok
        if row_hash in {treatment_hash, control_hash}
    })
    per_task: list[dict[str, object]] = []
    for task in tasks:
        common = sorted(
            set(_seeds_for(first_ok, task, treatment_hash))
            & set(_seeds_for(first_ok, task, control_hash))
        )
        if len(common) < 2:
            continue
        diffs = _diffs_for(first_ok, task, treatment_hash, control_hash, common)
        if len(diffs) < 2:
            continue
        stats = paired_stats(diffs, alpha=alpha)
        per_task.append({"task": task, "metric": metric_of(first_ok, task), **stats})
    pooled = pool_effects(per_task)
    verdict = "descriptive"
    label = (
        "the effect depends on the task"
        if pooled is not None and bool(pooled["depends_on_task"])
        else None
    )
    return {
        "treatment": treatment_hash,
        "control": control_hash,
        "kind": "exploratory",
        "verdict": verdict,
        "label": label,
        "tasks": per_task,
        "pooled": pooled,
    }


def metric_of(first_ok: Mapping[tuple[str, str, int], Result], task: str) -> str | None:
    """The primary metric recorded for one task's rows, if any."""
    for (row_task, _, _), row in first_ok.items():
        if row_task == task:
            return row.metric or None
    return None


def exploratory_comparisons(
    snapshots: Sequence[BatchSnapshot], *, alpha: float = 0.05
) -> list[dict[str, object]]:
    """Every system against its task's reference, with BH q-values."""
    from computronium.measure.systems import reference_system

    first_ok = _first_ok(snapshots)
    entries: list[dict[str, object]] = []
    measured: dict[tuple[float, ...], dict[str, object]] = {}
    for task in sorted({t for (t, _, _) in first_ok}):
        reference_hash = reference_system(task).cell_key()
        hashes = sorted({h for (t, h, _) in first_ok if t == task} - {reference_hash})
        ref_seeds = set(_seeds_for(first_ok, task, reference_hash))
        metric = metric_of(first_ok, task)
        for system_hash in hashes:
            common = sorted(ref_seeds & set(_seeds_for(first_ok, task, system_hash)))
            if len(common) < 2:
                continue
            diffs = _diffs_for(first_ok, task, system_hash, reference_hash, common)
            if len(diffs) < 2:
                continue
            key = tuple(diffs)
            if key not in measured:
                measured[key] = paired_stats(diffs, alpha=alpha)
            entries.append({
                "task": task,
                "treatment": system_hash,
                "reference": reference_hash,
                "metric": metric,
                **measured[key],
            })
    if entries:
        from computronium.validation.statistics import benjamini_hochberg

        p_values = [
            float(cast("float", e["p_value"])) if e["p_value"] is not None else 1.0
            for e in entries
        ]
        for entry, q_value in zip(entries, benjamini_hochberg(p_values), strict=True):
            entry["q_value"] = q_value
    entries.sort(
        key=lambda e: (
            float(cast("float", e.get("q_value", 1.0))),
            float(cast("float", e.get("p_value", 1.0))),
            str(e["task"]),
            str(e["treatment"]),
        )
    )
    return entries


def _meta_hash(meta: Mapping[str, object]) -> str:
    """A declared system's hash, from its frozen entry."""
    held = meta.get("system_hash")
    if isinstance(held, str) and held:
        return held
    raw = meta.get("system")
    if isinstance(raw, Mapping):
        try:
            from computronium.experiment.schema.coordinate import Coordinate

            return Coordinate.from_dict(dict(raw)).cell_key()
        except Exception:  # ruff: ignore[blind-except] - an unreadable system hashes by its JSON
            import hashlib
            import json

            return hashlib.sha256(
                json.dumps(dict(raw), sort_keys=True, default=str).encode()
            ).hexdigest()
    return ""


def _check(name: str, passed: bool, detail: str) -> dict[str, object]:
    return {"name": name, "passed": passed, "detail": detail}


def _row_starts_up(row: Result) -> bool:
    """Whether one row passes the starts-up check for its own system."""
    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.measure.runner import starts_up

    try:
        passed, _failures = starts_up(row, Coordinate.from_dict(dict(row.system)))
    except Exception:  # ruff: ignore[blind-except] - an unreadable system does not start up here
        return False
    return passed


def _starts_up_same_version(
    ordered: Sequence[BatchSnapshot], snap: BatchSnapshot, task: str, system_hash: str
) -> bool:
    """A same-version starts-up pass, or a successful confirm row here."""
    for other in ordered:
        if other.version != snap.version:
            continue
        for row in other.results:
            if row.task != task or row.system_hash != system_hash or row.status != "ok":
                continue
            if other.id == snap.id and row.epochs_run >= 1:
                return True
            if _row_starts_up(row):
                return True
    return False


def _task_families(task: str) -> set[str]:
    try:
        from computronium.experiment.registry.task_registry import get_task_registry

        return {str(f) for f in get_task_registry().get(task).task_families}
    except Exception:  # ruff: ignore[blind-except] - an unknown task is its own family
        return {task}


def _freshness_check(
    earlier: Sequence[BatchSnapshot],
    tasks: Sequence[str],
    hashes: tuple[str, str],
    seed_lists: Sequence[Sequence[int]],
) -> dict[str, object]:
    flat = [seed for one in seed_lists for seed in one]
    disjoint = len(seed_lists) >= 2 and len(flat) == len(set(flat))
    used_before: dict[tuple[str, str], set[int]] = {}
    for other in earlier:
        for row in other.results:
            used_before.setdefault((row.system_hash, row.task), set()).add(row.seed)
    overlaps = [
        f"{seed} on {task} ({system_hash[:12]}…)"
        for one in seed_lists
        for task in tasks
        for system_hash in hashes
        for seed in one
        if seed in used_before.get((system_hash, task), set())
    ]
    if overlaps:
        detail = "confirmation seeds were already used earlier: " + ", ".join(
            overlaps[:5]
        )
    elif not disjoint:
        detail = "the header does not freeze at least two disjoint seed lists"
    else:
        detail = "seed lists are disjoint and fresh against every earlier batch"
    return _check("two_fresh_disjoint_lists", disjoint and not overlaps, detail)


def _completeness(
    snap: BatchSnapshot,
    tasks: Sequence[str],
    hashes: tuple[str, str],
    seed_lists: Sequence[list[int]],
) -> tuple[bool, int, int]:
    reached = 0
    expected = 0
    for task in tasks:
        for system_hash in hashes:
            for one in seed_lists:
                expected += len(one)
                reached += sum(
                    1
                    for seed in one
                    if any(
                        row.task == task
                        and row.system_hash == system_hash
                        and row.seed == seed
                        and row.status == "ok"
                        for row in snap.results
                    )
                )
    return expected > 0 and reached == expected, reached, expected


def _per_task_stats(
    snap: BatchSnapshot,
    tasks: Sequence[str],
    hashes: tuple[str, str],
    seed_lists: Sequence[list[int]],
    metric: str,
    alpha: float,
) -> tuple[list[dict[str, object]], list[dict[str, object]], str | None]:
    first_ok = _first_ok([snap])
    per_task: list[dict[str, object]] = []
    per_list: list[dict[str, object]] = []
    identical_task: str | None = None
    for task in tasks:
        diffs: list[float] = []
        for one in seed_lists:
            list_diffs = _diffs_for(
                first_ok, task, hashes[0], hashes[1], one, metric=metric or None
            )
            diffs.extend(list_diffs)
            if list_diffs:
                per_list.append({
                    "task": task,
                    "seeds": list(one),
                    "effect": statistics.fmean(list_diffs),
                })
        if len(diffs) >= 2 and len(set(diffs)) == 1:
            identical_task = task
        per_task.append({
            "task": task,
            "metric": metric,
            **paired_stats(diffs, alpha=alpha),
        })
    return per_task, per_list, identical_task


def _reference_check(
    snap: BatchSnapshot,
    tasks: Sequence[str],
    reference_hash: str,
    metric: str,
    direction: str,
) -> tuple[dict[str, object], bool]:
    ok = True
    at_chance = False
    detail = "reference beat its pass mark on every task"
    for task in tasks:
        rows = [
            row
            for row in snap.results
            if row.task == task and row.system_hash == reference_hash
        ]
        values = [
            float(row.metrics[metric])
            for row in rows
            if row.status == "ok" and metric in row.metrics
        ]
        bars = [row.bar for row in rows if row.bar is not None]
        if not values or not bars:
            ok = False
            detail = f"reference has no pass-mark result on {task}"
            continue
        mean = statistics.fmean(values)
        clears = (
            mean > float(bars[0]) if direction != "minimize" else mean < float(bars[0])
        )
        if not clears:
            ok = False
            at_chance = True
            detail = f"reference mean {mean} is at or below its pass mark on {task}"
    return _check("reference_above_pass_mark", ok, detail), at_chance


def _direction_check(
    earlier: Sequence[BatchSnapshot],
    tasks: Sequence[str],
    hashes: tuple[str, str],
    metric: str,
) -> dict[str, object]:
    first_ok = _first_ok(earlier)
    for task in tasks:
        common = sorted(
            set(_seeds_for(first_ok, task, hashes[0]))
            & set(_seeds_for(first_ok, task, hashes[1]))
        )
        diffs = _diffs_for(
            first_ok, task, hashes[0], hashes[1], common, metric=metric or None
        )
        if not diffs or statistics.fmean(diffs) <= 0:
            return _check(
                "direction_check_before",
                False,
                f"no earlier paired direction check favours the treatment on {task}",
            )
    return _check(
        "direction_check_before",
        bool(tasks),
        "a pre-confirm direction check pointed the same way",
    )


def _tuning_check(
    treatment_meta: Mapping[str, object],
    reference_meta: Mapping[str, object],
    factor: float,
) -> dict[str, object]:
    t_tuning = int(cast("int", treatment_meta.get("tuning_results") or 0))
    r_tuning = int(cast("int", reference_meta.get("tuning_results") or 0))
    ok = tuning_within_factor([t_tuning, r_tuning], factor)
    detail = (
        f"tuning results {t_tuning} vs {r_tuning} within factor {factor}"
        if ok
        else f"tuning amounts {t_tuning} vs {r_tuning} are unmatched within factor {factor}"
    )
    return _check("tuning_matched", ok, detail)


@dataclass(frozen=True, slots=True)
class _PairContext:
    """One compared pair's frozen header plus its scanned statistics."""

    snap: BatchSnapshot
    ordered: tuple[BatchSnapshot, ...]
    earlier: tuple[BatchSnapshot, ...]
    tasks: tuple[str, ...]
    hashes: tuple[str, str]
    seed_lists: tuple[tuple[int, ...], ...]
    treatment_meta: Mapping[str, object]
    reference_meta: Mapping[str, object]
    factor: float
    metric: str
    direction: str
    per_task: tuple[dict[str, object], ...]
    per_list: tuple[dict[str, object], ...]
    identical_task: str | None
    complete: bool
    reached: int
    expected: int
    alpha: float
    margin: float
    #: The frozen look count: 1 for a fixed-n claim, `n_max` for a sequential one.
    looks: int


def _pair_checks(
    ctx: _PairContext,
) -> tuple[list[dict[str, object]], bool, dict[str, object] | None]:
    """All claim checks for one pair: (checks, at_chance, pooled)."""
    reference_check, at_chance = _reference_check(
        ctx.snap, ctx.tasks, ctx.hashes[1], ctx.metric, ctx.direction
    )
    list_effects = [float(cast("float", e["effect"])) for e in ctx.per_list]
    agree = len(list_effects) >= 2 and all(effect > 0 for effect in list_effects)
    pooled = pool_effects(ctx.per_task) if len(ctx.tasks) >= 2 else None
    checks: list[dict[str, object]] = [
        _freshness_check(ctx.earlier, ctx.tasks, ctx.hashes, ctx.seed_lists),
        _check(
            "complete_no_peeking",
            ctx.complete,
            f"{ctx.reached}/{ctx.expected} declared confirm results present",
        ),
        _check(
            "identical_results_carry_no_information",
            ctx.identical_task is None,
            "paired differences vary by seed"
            if ctx.identical_task is None
            else f"every paired difference on {ctx.identical_task} is identical",
        ),
        reference_check,
        _check(
            "starts_up_same_version",
            all(
                _starts_up_same_version(ctx.ordered, ctx.snap, task, system_hash)
                for task in ctx.tasks
                for system_hash in ctx.hashes
            ),
            "each system starts up under this code version (or confirmed ≥1 epoch)",
        ),
        _direction_check(ctx.earlier, ctx.tasks, ctx.hashes, ctx.metric),
        _tuning_check(ctx.treatment_meta, ctx.reference_meta, ctx.factor),
        _check(
            "lists_agree",
            agree,
            "every confirmation list favours the treatment"
            if agree
            else f"confirmation lists disagree or are missing: {list_effects}",
        ),
    ]
    if pooled is not None:
        depends = bool(pooled["depends_on_task"])
        checks.append(
            _check(
                "tasks_agree",
                not depends,
                "tasks agree (I² ≤ 0.5)"
                if not depends
                else f"the effect depends on the task (I²={float(cast('float', pooled['i2'])):.2f})",
            )
        )
    return checks, at_chance, pooled


def sequential_step(
    rows: Sequence[Result],
    hashes: tuple[str, str],
    seed_lists: Sequence[Sequence[int]],
    task: str,
    *,
    metric: str,
    alpha: float,
    margin: float,
    looks: int,
) -> SequentialComparison | None:
    """The boundary after the seeds a confirm batch has spent so far.

    The loop reads it between looks: a boundary that has already decided
    stops the batch, so the pairs after the stop are never built.
    """
    from computronium.validation.preregistration import sequential_comparison

    first_ok = {
        (row.task, row.system_hash, row.seed): row for row in rows if row.status == "ok"
    }
    diffs: list[float] = []
    for one in seed_lists:
        diffs.extend(
            _diffs_for(first_ok, task, hashes[0], hashes[1], one, metric=metric)
        )
    if len(diffs) < 2:
        return None
    return sequential_comparison(diffs, alpha=alpha, looks=looks, margin=margin)


def _combined(ctx: _PairContext) -> dict[str, object]:
    """Paired statistics over every confirm seed in the batch, all tasks.

    The interval is the frozen schedule's boundary, not a second estimate:
    the verdict, the power gate and the early stop all read this object.
    """
    from computronium.validation.preregistration import sequential_comparison

    first_ok = _first_ok([ctx.snap])
    diffs: list[float] = []
    for task in ctx.tasks:
        for one in ctx.seed_lists:
            diffs.extend(
                _diffs_for(
                    first_ok,
                    task,
                    ctx.hashes[0],
                    ctx.hashes[1],
                    one,
                    metric=ctx.metric or None,
                )
            )
    if not diffs:
        return {
            **paired_stats([], alpha=ctx.alpha),
            "comparison": None,
            "stop_reason": None,
        }
    comparison = sequential_comparison(
        diffs, alpha=ctx.alpha, looks=ctx.looks, margin=ctx.margin
    )
    return {
        "n": comparison.n,
        "effect": comparison.mean_diff,
        "lo": comparison.ci_lower,
        "hi": comparison.ci_upper,
        "p_value": comparison.p_value,
        "mde": comparison.mde,
        "stop_reason": comparison.stop_reason,
        "comparison": comparison,
    }


def _evaluate_pair(
    snap: BatchSnapshot,
    ordered: Sequence[BatchSnapshot],
    treatment_meta: Mapping[str, object],
    reference_meta: Mapping[str, object],
    confirm: Mapping[str, object],
    *,
    alpha: float,
) -> dict[str, object]:
    raw_lists = confirm.get("confirm_seeds")
    seed_lists = (
        [[int(s) for s in one] for one in raw_lists if isinstance(one, list)]
        if isinstance(raw_lists, list)
        else []
    )
    header_tasks = snap.header.get("tasks")
    tasks = sorted(
        {row.task for row in snap.results}
        or (
            {str(t_) for t_ in header_tasks}
            if isinstance(header_tasks, list)
            else set()
        )
    )
    hashes = (_meta_hash(treatment_meta), _meta_hash(reference_meta))
    metric = str(confirm.get("metric") or "")
    stats = _per_task_stats(snap, tasks, hashes, seed_lists, metric, alpha)
    comp = _completeness(snap, tasks, hashes, seed_lists)
    ctx = _PairContext(
        snap=snap,
        ordered=tuple(ordered),
        earlier=tuple(
            s for s in ordered if (s.created, s.id) < (snap.created, snap.id)
        ),
        tasks=tuple(tasks),
        hashes=hashes,
        seed_lists=tuple(tuple(one) for one in seed_lists),
        treatment_meta=treatment_meta,
        reference_meta=reference_meta,
        factor=float(cast("float", confirm.get("tuning_factor") or 1.0)),
        metric=metric,
        direction=str(confirm.get("direction") or "maximize"),
        per_task=tuple(stats[0]),
        per_list=tuple(stats[1]),
        identical_task=stats[2],
        complete=comp[0],
        reached=comp[1],
        expected=comp[2],
        alpha=alpha,
        margin=float(cast("float", confirm.get("margin") or 0.01)),
        looks=int(cast("int", confirm.get("looks") or 1)),
    )
    checks, at_chance, pooled = _pair_checks(ctx)
    combined = _combined(ctx)
    outcome = _verdict_for(
        complete=ctx.complete,
        checks=checks,
        combined=combined,
        margin=ctx.margin,
        alpha=ctx.alpha,
        tasks=ctx.tasks,
        pooled=pooled,
        pooled_ok=_pooled_ok(ctx, pooled),
    )
    return _claim_row(ctx, snap, combined, checks, at_chance, pooled, outcome)


def _pooled_ok(ctx: _PairContext, pooled: Mapping[str, object] | None) -> bool:
    """Whether a pooled effect may carry the claim: three tasks, two families."""
    return (
        pooled is not None
        and int(cast("int", pooled["n_tasks"])) >= 3
        and len(set().union(*(_task_families(t_) for t_ in ctx.tasks))) >= 2
        and not bool(pooled["depends_on_task"])
    )


def _claim_row(
    ctx: _PairContext,
    snap: BatchSnapshot,
    combined: Mapping[str, object],
    checks: Sequence[Mapping[str, object]],
    at_chance: bool,
    pooled: Mapping[str, object] | None,
    outcome: tuple[str, str | None, object],
) -> dict[str, object]:
    """The claim row: the verdict, its interval, the look it stopped at."""
    decision = _decided_side(combined, ctx.margin)
    return {
        "batch": snap.id,
        "tasks": list(ctx.tasks),
        "treatment": ctx.hashes[0],
        "reference": ctx.hashes[1],
        "metric": ctx.metric,
        "direction": ctx.direction,
        "margin": ctx.margin,
        "alpha": ctx.alpha,
        "effect": outcome[2],
        "lo": combined["lo"],
        "hi": combined["hi"],
        "p_value": combined["p_value"],
        "mde": combined["mde"],
        "n": combined["n"],
        "looks": ctx.looks,
        "stop_reason": combined["stop_reason"],
        "decided": decision is not None,
        "side": decision[1] if decision is not None else None,
        "per_task": list(ctx.per_task),
        "per_list": list(ctx.per_list),
        "pooled": pooled,
        "checks": checks,
        "verdict": outcome[0],
        "coverage": outcome[1],
        "label": "[at chance]" if at_chance else None,
        "version": snap.version,
    }


def _decided_side(
    combined: Mapping[str, object], margin: float
) -> tuple[int, Literal["claim", "negative"]] | None:
    """The first look whose interval clears ``margin``, and which side.

    The verdict, the power gate and the early stop read this one boundary.
    """
    from computronium.validation.preregistration import SequentialComparison

    comparison = combined["comparison"]
    return (
        comparison.decided(margin)
        if isinstance(comparison, SequentialComparison)
        else None
    )


def _verdict_for(
    *,
    complete: bool,
    checks: Sequence[Mapping[str, object]],
    combined: Mapping[str, object],
    margin: float,
    alpha: float,
    tasks: Sequence[str],
    pooled: Mapping[str, object] | None,
    pooled_ok: bool,
) -> tuple[str, str | None, object]:
    from computronium.validation.preregistration import SequentialComparison

    if not complete:
        return "incomplete", None, combined["effect"]
    if not all(bool(c["passed"]) for c in checks):
        return "descriptive", None, combined["effect"]
    hi = combined["hi"]
    comparison = combined["comparison"]
    decision = _decided_side(combined, margin)
    clears = (
        decision is not None
        and decision[1] == "claim"
        and combined["p_value"] is not None
        and float(cast("float", combined["p_value"])) < alpha
    )
    powered_null = (
        isinstance(comparison, SequentialComparison)
        and comparison.resolves(margin)
        and isinstance(hi, float)
        and hi < margin
    )

    if len(tasks) >= 2 and not pooled_ok:
        return "descriptive", None, combined["effect"]
    if clears:
        effect = pooled["effect"] if pooled is not None else combined["effect"]
        coverage = (
            f"pooled over {', '.join(tasks)}"
            if len(tasks) >= 2
            else f"one task: {tasks[0] if tasks else '?'}"
        )
        return "claim", coverage, effect
    if powered_null:
        return "negative", None, combined["effect"]
    return "descriptive", None, combined["effect"]


def evaluate_claims(
    snapshots: Sequence[BatchSnapshot],
) -> list[dict[str, object]]:
    """Every confirm batch's claim checks, computed by scanning all files."""
    ordered = sorted(snapshots, key=lambda s: (s.created, s.id))
    claims: list[dict[str, object]] = []
    for snap in ordered:
        if snap.header.get("kind") != "confirm":
            continue
        confirm = snap.header.get("confirm")
        metas = confirm.get("systems") if isinstance(confirm, Mapping) else None
        if (
            not isinstance(confirm, Mapping)
            or not isinstance(metas, list)
            or len(metas) < 2
        ):
            claims.append({
                "batch": snap.id,
                "verdict": "descriptive",
                "label": "malformed confirm header",
                "checks": [_check("confirm_header", False, "no frozen comparison")],
            })
            continue
        alpha_total = float(cast("float", confirm.get("alpha") or 0.05))
        alpha = alpha_total / max(1, len(metas) - 1)
        for meta in metas[:-1]:
            if isinstance(meta, Mapping):
                claims.append(
                    _evaluate_pair(
                        snap,
                        ordered,
                        meta,
                        cast("Mapping[str, object]", metas[-1]),
                        confirm,
                        alpha=alpha,
                    )
                )
    return claims
