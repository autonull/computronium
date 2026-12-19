"""Reports: counts, coverage, failures and tests, scanned from the files.

One data structure (``build_report``) is rendered as markdown, JSON or
HTML and served live as the dashboard; the formats differ only in
rendering. There is no index to go stale and no rebuild step: every
render rescans the ExperimentBatch files.
"""

from __future__ import annotations

import html
import json
from collections import Counter
from collections.abc import Mapping
from typing import TYPE_CHECKING, cast

from computronium.measure.claims import (
    compare_pair,
    evaluate_claims,
    exploratory_comparisons,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.measure.batch import BatchSnapshot, Result

__all__ = [
    "build_report",
    "counts",
    "coverage_entries",
    "coverage_gate",
    "dashboard_page",
    "digital_gate",
    "gate_report",
    "order_entries",
    "plan_entries",
    "plan_gate",
    "render_counts",
    "render_gate_md",
    "render_report_html",
    "render_report_md",
]

#: Classifications that fail the coverage gate while they remain. A legal
#: refusal is stale; a legal blocked/unattributed entry is a failed attempt,
#: not a measurement (TODO145).
_UNFINISHED: frozenset[str] = frozenset({
    "not_measured",
    "thin",
    "refused",
    "blocked",
    "unattributed",
})

#: Failure-map display order: live legal failures first, history after.
_FAILURE_STATE_ORDER: dict[str, int] = {
    "live": 0,
    "resolved": 1,
    "expected": 2,
}


def counts(snapshots: Sequence[BatchSnapshot]) -> dict[str, object]:
    """Outcome counts over every result row in the scanned files."""
    by_status: Counter[str] = Counter()
    by_cause: Counter[str] = Counter()
    by_task: dict[str, Counter[str]] = {}
    epochs_run = 0
    walltime_s = 0.0
    ok_keys: set[str] = set()
    total = 0
    for snap in snapshots:
        for row in snap.results:
            total += 1
            by_status[row.status] += 1
            if row.status != "ok":
                by_cause[row.cause or row.status] += 1
            by_task.setdefault(row.task, Counter())[row.status] += 1
            epochs_run += row.epochs_run
            walltime_s += row.walltime_s
            if row.status == "ok":
                ok_keys.add(row.key)
    return {
        "batches": len(snapshots),
        "results": total,
        "experiments_ok": len(ok_keys),
        "by_status": dict(sorted(by_status.items())),
        "by_cause": dict(sorted(by_cause.items())),
        "by_task": {
            task: dict(sorted(task_counts.items()))
            for task, task_counts in sorted(by_task.items())
        },
        "epochs_run": epochs_run,
        "walltime_s": walltime_s,
    }


def _table(title: str, rows: Sequence[tuple[str, object]]) -> list[str]:
    lines = [f"## {title}", "", "| | count |", "|---|---|"]
    lines.extend(f"| {name} | {value} |" for name, value in rows)
    return lines


def render_counts(data: dict[str, object]) -> str:
    """The counts report as markdown: state first, every failure grouped."""
    by_status = cast("dict[str, int]", data.get("by_status") or {})
    by_cause = cast("dict[str, int]", data.get("by_cause") or {})
    by_task = cast("dict[str, dict[str, int]]", data.get("by_task") or {})
    lines = [
        "# measure report (counts)",
        "",
        f"- ExperimentBatches: {data.get('batches', 0)}",
        f"- result rows: {data.get('results', 0)}",
        f"- experiments with a successful row: {data.get('experiments_ok', 0)}",
        f"- epochs run: {data.get('epochs_run', 0)}",
        f"- walltime spent: {float(cast('float', data.get('walltime_s', 0.0))):.1f} s",
        "",
    ]
    lines.extend(_table("by status", sorted(by_status.items())))
    lines.append("")
    lines.extend(_table("failures by cause", sorted(by_cause.items())))
    lines.append("")
    lines.extend(
        _table(
            "by task",
            [
                (t, ", ".join(f"{k}={v}" for k, v in sorted(c.items())))
                for t, c in sorted(by_task.items())
            ],
        )
    )
    return "\n".join(lines) + "\n"


def _classify(
    rows: Sequence[Result], *, legal: bool = True
) -> tuple[str, str | None, frozenset[int], str | None]:
    """One entry's classification from its rows: class, cause, ok seeds, error.

    Only ok rows carrying their primary metric count: a row whose
    ``score()`` is ``None`` ran but produced no quality signal, so it
    cannot make the entry read measured/thin (TODO136 F8 — regression
    rows once read measured on a hollow ``val_acc = 0.0`` sentinel).

    A stale refused row from a retired rule does not outrank a later
    attempt: when the live legality code allows the pair, the refused
    rows are history and the newer error/timeout decides the class. The
    seeds themselves are returned, not only their count: a stage that
    needs one more seed asks for the one the entry lacks instead of
    re-running the one it holds.

    An illegal cell is always ``refused``, whatever rows it carries: a
    stored success or an unscored run cannot make a cell the declared
    space rejects look measured or unattributed (TODO159 pass 0).
    """
    if not legal:
        refused = next((row for row in rows if row.status == "refused"), None)
        cause = refused.cause if refused is not None else "illegal"
        error = refused.error if refused is not None else None
        return "refused", cause, frozenset(), error
    ok_rows = [row for row in rows if row.status == "ok" and row.score() is not None]
    if ok_rows:
        seeds = frozenset(row.seed for row in ok_rows)
        return ("measured" if len(seeds) >= 2 else "thin"), None, seeds, None
    if any(row.status == "ok" for row in rows):
        return "unattributed", None, frozenset(), None
    refused = [row for row in rows if row.status == "refused"]
    non_refused = [row for row in rows if row.status != "refused"]
    if refused and not non_refused:
        return "refused", refused[0].cause, frozenset(), refused[0].error
    if non_refused:
        causes = Counter(
            row.cause or row.status for row in non_refused if row.status != "ok"
        )
        cause = causes.most_common(1)[0][0] if causes else None
        classification = "blocked" if cause == "instrument" else "unattributed"
        return classification, cause, frozenset(), non_refused[-1].error
    return "not_measured", None, frozenset(), None


def _index_rows(
    snapshots: Sequence[BatchSnapshot],
) -> tuple[
    dict[tuple[str, str], list[Result]],
    dict[str, list[float]],
    dict[str, list[float]],
    dict[tuple[str, str], str],
    dict[tuple[str, str], set[str]],
]:
    """Rows by (task, system), wall times for pricing, and code versions.

    ``ok_versions`` is the set of code versions that produced a
    primary-scored success for the pair; the latest version names whatever
    the newest attempt was, which may be a failure.
    """
    indexed: dict[tuple[str, str], list[Result]] = {}
    task_ok_times: dict[str, list[float]] = {}
    task_times: dict[str, list[float]] = {}
    latest: dict[tuple[str, str], tuple[str, str]] = {}
    ok_versions: dict[tuple[str, str], set[str]] = {}
    for snap in snapshots:
        for row in snap.results:
            key = (row.task, row.system_hash)
            indexed.setdefault(key, []).append(row)
            task_times.setdefault(row.task, []).append(row.walltime_s)
            if row.status == "ok":
                if row.score() is not None:
                    ok_versions.setdefault(key, set()).add(snap.version)
                if row.walltime_s > 0:
                    task_ok_times.setdefault(row.task, []).append(row.walltime_s)
            created = str(getattr(row, "created", ""))
            previous = latest.get(key)
            if previous is None or created >= previous[0]:
                latest[key] = (created, snap.version)
    versions = {key: version for key, (_, version) in latest.items()}
    return indexed, task_ok_times, task_times, versions, ok_versions


def coverage_entries(
    snapshots: Sequence[BatchSnapshot], tasks: Sequence[str] | None = None
) -> list[dict[str, object]]:
    """Every-option entries per task, classified from the scanned rows.

    Legal systems come from the harvested registries via the starting
    system; a classification counts whatever code version produced it,
    and the latest attempt's batch version travels on the entry so the
    loop retries an old failure once without requeueing a current one.
    """
    if tasks is None:
        from computronium.experiment.registry.task_registry import get_task_registry

        chosen = list(get_task_registry().task_ids())
    else:
        chosen = list(tasks)
    indexed, task_ok_times, task_times, versions, ok_versions = _index_rows(snapshots)
    entries: list[dict[str, object]] = []
    for task in chosen:
        entries.extend(
            _task_entries(
                task,
                indexed,
                task_ok_times.get(task, []),
                task_times.get(task, []),
                versions,
                ok_versions,
            )
        )
    return entries


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _task_entries(
    task: str,
    indexed: Mapping[tuple[str, str], Sequence[Result]],
    task_ok_times: Sequence[float],
    task_times: Sequence[float],
    versions: Mapping[tuple[str, str], str],
    ok_versions: Mapping[tuple[str, str], set[str]],
) -> list[dict[str, object]]:
    """One task's every-option entries, classified and priced."""
    from computronium.measure.systems import every_option_systems, refusal_for

    systems = every_option_systems(task)
    reference = systems[0]
    entries: list[dict[str, object]] = []
    for system in systems:
        axis = ""
        value = ""
        for name in (
            "substrate",
            "geometry",
            "dynamics",
            "plasticity",
            "credit",
            "update",
        ):
            if getattr(system, name) != getattr(reference, name):
                axis, value = name, str(getattr(system, name))
                break
        key = (task, system.cell_key())
        rows = indexed.get(key, [])
        refusal = refusal_for(system, task)
        classification, cause, seeds, error = _classify(rows, legal=refusal is None)
        own_times = [
            r.walltime_s for r in rows if r.status == "ok" and r.walltime_s > 0
        ]
        entries.append({
            "task": task,
            "axis": axis,
            "value": value,
            "system": system.to_dict(),
            "system_hash": system.cell_key(),
            "classification": classification,
            "legal": refusal is None,
            "refusal": refusal,
            "cause": cause,
            "ok_seeds": len(seeds),
            "seeds": sorted(seeds),
            "latest_version": versions.get(key),
            "ok_versions": sorted(ok_versions.get(key, ())),
            "price_s": _mean(own_times) or _mean(task_ok_times) or _mean(task_times),
            "error": error,
            "rows": len(rows),
        })
    return entries


def order_entries(
    entries: Sequence[Mapping[str, object]],
) -> list[dict[str, object]]:
    """Coverage order: unblock first, untouched tasks, thin last, cheapest first."""
    failing_tasks: dict[tuple[str, str], set[str]] = {}
    touched: set[str] = set()
    for entry in entries:
        if str(entry.get("classification")) in {"measured", "thin"}:
            touched.add(str(entry.get("task")))
        if str(entry.get("classification")) in {"blocked", "unattributed"}:
            key = (str(entry.get("axis")), str(entry.get("value")))
            failing_tasks.setdefault(key, set()).add(str(entry.get("task")))

    def _key(entry: Mapping[str, object]) -> tuple[object, ...]:
        option = (str(entry.get("axis")), str(entry.get("value")))
        price = entry.get("price_s")
        return (
            -len(failing_tasks.get(option, set())),
            0 if str(entry.get("task")) not in touched else 1,
            0 if entry.get("classification") in _UNFINISHED else 1,
            float(price) if isinstance(price, int | float) else float("inf"),
            str(entry.get("task")),
            str(entry.get("axis")),
            str(entry.get("value")),
        )

    return sorted((dict(e) for e in entries), key=_key)


def coverage_gate(entries: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Whether every legal pair is classified finished; unfinished fail.

    Legal pairs are counted from the legality code (each entry's ``legal``
    flag, set by ``refusal_for``); a legal ``refused`` entry is a stale
    refusal from a retired rule and fails until retried. An illegal pair
    needs no measurement to be finished, though a refused row may still
    record why.
    """
    legal = [e for e in entries if e.get("legal", True)]
    legal_by_class = Counter(str(e.get("classification")) for e in legal)
    by_class = Counter(str(e.get("classification")) for e in entries)
    reasons = [
        f"{legal_by_class[name]} legal entr{'ies' if legal_by_class[name] != 1 else 'y'} {name}"
        for name in sorted(_UNFINISHED)
        if legal_by_class.get(name)
    ]
    return {
        "passed": not reasons,
        "reasons": reasons,
        "by_classification": dict(sorted(by_class.items())),
        "legal_pairs": len(legal),
        "illegal_pairs": len(entries) - len(legal),
    }


def plan_entries(
    snapshots: Sequence[BatchSnapshot], plan: Mapping[str, object]
) -> list[dict[str, object]]:
    """The declared cell plan classified from stored rows, cell by cell.

    A plan cell is a coordinate the campaign asks to keep measured: the
    scope is the plan file's own cells, not the every-option star, so
    companion cells are first-class entries here. Legality still comes
    from ``refusal_for``, the one index.
    """
    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.measure.systems import refusal_for

    indexed, *_ = _index_rows(snapshots)
    cells = plan.get("cells")
    if not isinstance(cells, list):
        msg = "a cell plan needs a cells list"
        raise TypeError(msg)
    entries: list[dict[str, object]] = []
    for cell in cells:
        if not isinstance(cell, Mapping):
            continue
        task = str(cell["task"])
        system = Coordinate.from_dict(
            dict(cast("Mapping[str, object]", cell["system"]))
        )  # type: ignore[arg-type]
        key = str(cell.get("cell_key") or system.cell_key())
        rows = indexed.get((task, key), [])
        refusal = refusal_for(system, task)
        classification, cause, seeds, error = _classify(rows, legal=refusal is None)
        entries.append({
            "task": task,
            "system": system.to_dict(),
            "system_hash": key,
            "legal": refusal is None,
            "refusal": refusal,
            "classification": classification,
            "cause": cause,
            "ok_seeds": len(seeds),
            "seeds": sorted(seeds),
            "error": error,
            "rows": len(rows),
        })
    return entries


def plan_gate(
    entries: Sequence[Mapping[str, object]], *, min_seeds: int = 1
) -> dict[str, object]:
    """Whether every planned cell is legal and carries enough ok seeds.

    The live store is scoped to the plan's cells, one ok seed by default,
    instead of the whole every-option grid at two seeds.
    """
    missing = [
        f"{entry['task']} {str(entry['system_hash'])[:12]}"
        for entry in entries
        if not entry.get("legal")
        or int(cast("int", entry.get("ok_seeds", 0))) < min_seeds
    ]
    by_class = Counter(str(entry.get("classification")) for entry in entries)
    reasons = (
        [f"{len(missing)} plan cell(s) lack {min_seeds} legal ok seed(s)"]
        if missing
        else []
    )
    return {
        "passed": not missing,
        "cells": len(entries),
        "qualified": len(entries) - len(missing),
        "min_seeds": min_seeds,
        "missing": missing,
        "by_classification": dict(sorted(by_class.items())),
        "reasons": reasons,
    }


def _coordinate_of(row: Result) -> Coordinate | None:
    """A stored row's coordinate, or ``None`` when the JSON is unreadable."""
    from computronium.experiment.schema.coordinate import Coordinate

    try:
        return Coordinate.from_dict(dict(row.system))
    except Exception:  # ruff: ignore[blind-except] - an unreadable system is not evidence
        return None


def digital_gate(
    snapshots: Sequence[BatchSnapshot],
    version: str,
    *,
    active: Sequence[tuple[str, str]] | None = None,
) -> dict[str, object]:
    """Whether every active digital primitive has current, legal evidence.

    One seed qualifies. A row counts only when its code version is ``version``,
    its status is ``ok`` with its primary metric, its cell is legal at HEAD and
    it runs on the digital substrate. Rows from another version are inventory.
    """
    from computronium.experiment.schema.coordinate import DEFAULT_AXES
    from computronium.measure.systems import refusal_for
    from computronium.primitives.population import active_digital_values

    wanted = set(active_digital_values()) if active is None else set(active)
    qualified: set[tuple[str, str]] = set()
    for snap in snapshots:
        if snap.version != version:
            continue
        for row in snap.results:
            if row.status != "ok" or row.score() is None:
                continue
            coordinate = _coordinate_of(row)
            if coordinate is None or coordinate.substrate != "digital":
                continue
            if refusal_for(coordinate, row.task) is not None:
                continue
            values = {(axis, str(getattr(coordinate, axis))) for axis in DEFAULT_AXES}
            qualified |= values & wanted
    missing = sorted(f"{axis}.{name}" for axis, name in wanted - qualified)
    return {
        "passed": not missing,
        "version": version,
        "active": len(wanted),
        "qualified": len(qualified & wanted),
        "missing": missing,
        "reasons": (
            [
                f"{len(missing)} active digital primitive(s) lack evidence at {version[:12]}"
            ]
            if missing
            else []
        ),
    }


def gate_report(
    snapshots: Sequence[BatchSnapshot],
    *,
    tasks: Sequence[str],
    version: str | None = None,
    plan: Mapping[str, object] | None = None,
    coverage: bool = True,
) -> dict[str, object]:
    """The fast gate path: the same gate blocks, no claims or exploration."""
    entries = coverage_entries(snapshots, list(tasks)) if coverage else []
    return {
        "coverage": {"gate": coverage_gate(entries)} if coverage else None,
        "digital": None if version is None else digital_gate(snapshots, version),
        "plan": None if plan is None else plan_gate(plan_entries(snapshots, plan)),
    }


def render_gate_md(report: Mapping[str, object]) -> str:
    """The fast gate path as markdown: gate blocks only."""
    lines = ["# measure gate", ""]
    coverage = report.get("coverage")
    if isinstance(coverage, Mapping):
        gate = cast("Mapping[str, object]", coverage.get("gate") or {})
        lines.extend([
            f"## Coverage gate: {'PASS' if gate.get('passed') else 'FAIL'}",
            "",
            f"- legal pairs: {gate.get('legal_pairs', 0)}",
            f"- illegal pairs: {gate.get('illegal_pairs', 0)}",
        ])
        for reason in cast("list[str]", gate.get("reasons") or []):
            lines.append(f"- {reason}")
    digital = report.get("digital")
    if isinstance(digital, Mapping):
        lines.extend([
            "",
            f"## Digital gate: {'PASS' if digital.get('passed') else 'FAIL'}",
            "",
            f"- version: {str(digital.get('version'))[:12]}",
            f"- qualified: {digital.get('qualified', 0)} / {digital.get('active', 0)}",
        ])
        for reason in cast("list[str]", digital.get("reasons") or []):
            lines.append(f"- {reason}")
        for primitive in cast("list[str]", digital.get("missing") or []):
            lines.append(f"- missing: {primitive}")
    plan = report.get("plan")
    if isinstance(plan, Mapping):
        lines.extend([
            "",
            f"## Plan gate: {'PASS' if plan.get('passed') else 'FAIL'}",
            "",
            f"- cells: {plan.get('cells', 0)}",
            f"- qualified: {plan.get('qualified', 0)}",
            f"- ok seeds required: {plan.get('min_seeds', 0)}",
        ])
        for reason in cast("list[str]", plan.get("reasons") or []):
            lines.append(f"- {reason}")
        for cell in cast("list[str]", plan.get("missing") or []):
            lines.append(f"- missing: {cell}")
    return "\n".join(lines) + "\n"


def _failure_index(
    entries: Sequence[Mapping[str, object]] | None,
) -> dict[tuple[str, str], Mapping[str, object]] | None:
    if entries is None:
        return None
    return {
        (str(entry.get("task")), str(entry.get("system_hash"))): entry
        for entry in entries
    }


def _failure_legal(
    task: str,
    system_key: tuple[str, str],
    system: Mapping[str, object],
    index: Mapping[tuple[str, str], Mapping[str, object]] | None,
) -> bool:
    if index is None:
        return True
    entry = index.get(system_key)
    if entry is not None:
        return bool(entry.get("legal", True))
    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.measure.systems import refusal_for

    return refusal_for(Coordinate.from_dict(dict(system)), task) is None


def _record_failure(
    clusters: dict[tuple[str, str, str], dict[str, object]],
    systems: dict[tuple[str, str, str], Mapping[str, object]],
    snap: BatchSnapshot,
    row: Result,
) -> None:
    from computronium.experiment.schema.coordinate import DEFAULT_AXES

    key = (row.cause or row.status, row.task, row.system_hash)
    cluster = clusters.get(key)
    if cluster is None:
        option = ";".join(
            f"{axis}={row.system.get(axis)}"
            for axis in DEFAULT_AXES
            if row.system.get(axis) not in {None, DEFAULT_AXES[axis]}
        )
        cluster = {
            "cause": key[0],
            "task": row.task,
            "option": option or "reference",
            "system_hash": row.system_hash,
            "count": 0,
            "error": row.error,
            "batches": [],
            "versions": [],
            "state": "live",
        }
        clusters[key] = cluster
        systems[key] = row.system
    cluster["count"] = int(cast("int", cluster["count"])) + 1
    batches = cast("list[str]", cluster["batches"])
    if snap.id not in batches:
        batches.append(snap.id)
    versions = cast("list[str]", cluster["versions"])
    if snap.version not in versions:
        versions.append(snap.version)


def _failure_map(
    snapshots: Sequence[BatchSnapshot],
    entries: Sequence[Mapping[str, object]] | None = None,
) -> list[dict[str, object]]:
    index = _failure_index(entries)
    clusters: dict[tuple[str, str, str], dict[str, object]] = {}
    systems: dict[tuple[str, str, str], Mapping[str, object]] = {}
    latest_ok: dict[tuple[str, str], str] = {}
    latest_failed: dict[tuple[str, str], str] = {}
    for snap in snapshots:
        for row in snap.results:
            created = str(getattr(row, "created", ""))
            system_key = (row.task, row.system_hash)
            if row.status == "ok":
                if created >= latest_ok.get(system_key, ""):
                    latest_ok[system_key] = created
                continue
            if created >= latest_failed.get(system_key, ""):
                latest_failed[system_key] = created
            _record_failure(clusters, systems, snap, row)
    for key, cluster in clusters.items():
        task = str(cluster["task"])
        system_key = (task, str(cluster["system_hash"]))
        resolved = system_key in latest_ok and latest_ok[
            system_key
        ] >= latest_failed.get(system_key, "")
        legal = _failure_legal(task, system_key, systems[key], index)
        if resolved:
            cluster["state"] = "resolved"
        elif legal:
            cluster["state"] = "live"
        else:
            cluster["state"] = "expected"
    return sorted(
        clusters.values(),
        key=lambda c: (
            _FAILURE_STATE_ORDER.get(str(c.get("state")), 3),
            -int(cast("int", c["count"])),
            str(c["cause"]),
            str(c["task"]),
            str(c["system_hash"]),
        ),
    )


def _test_map(
    snapshots: Sequence[BatchSnapshot], current_version: str
) -> list[dict[str, object]]:
    tests: dict[str, dict[str, object]] = {}
    for snap in snapshots:
        raw = snap.header.get("test")
        if not isinstance(raw, Mapping):
            continue
        path = str(raw.get("path", ""))
        entry = tests.setdefault(path, {"path": path, "history": []})
        history = cast("list[dict[str, object]]", entry["history"])
        history.append({
            "passed": bool(raw.get("passed")),
            "version": snap.version,
            "batch": snap.id,
        })
        entry["passed"] = bool(raw.get("passed"))
        entry["version"] = snap.version
        entry["batch"] = snap.id
        entry["outcome"] = (
            ("passed" if entry["passed"] else "failed")
            if snap.version == current_version
            else "unknown"
        )
    return [tests[k] for k in sorted(tests)]


def _best_per_task(snapshots: Sequence[BatchSnapshot]) -> dict[str, dict[str, object]]:
    best: dict[str, tuple[float, dict[str, object]]] = {}
    for snap in snapshots:
        for row in snap.results:
            score = row.score()
            if score is None:
                continue
            held = best.get(row.task)
            better = (
                held is None
                or (row.direction == "maximize" and score > held[0])
                or (row.direction != "maximize" and score < held[0])
            )
            if better:
                best[row.task] = (
                    score,
                    {
                        "value": score,
                        "metric": row.metric,
                        "system_hash": row.system_hash,
                        "batch": snap.id,
                        "key": row.key,
                        "seed": row.seed,
                    },
                )
    return {task: payload for task, (_, payload) in sorted(best.items())}


def _disagreements(snapshots: Sequence[BatchSnapshot]) -> list[dict[str, object]]:
    """Same experiment, same code version, different primary metrics."""
    from computronium.experiment.schema.registries import REPLAY_METRIC_TOLERANCE

    grouped: dict[tuple[str, str], list[tuple[BatchSnapshot, Result]]] = {}
    for snap in snapshots:
        for row in snap.results:
            if row.status == "ok" and row.score() is not None:
                grouped.setdefault((row.key, snap.version), []).append((snap, row))
    flagged: list[dict[str, object]] = []
    for (key, version), pairs in sorted(grouped.items()):
        if len(pairs) < 2:
            continue
        values = [cast("float", row.score()) for _, row in pairs]
        deterministic = any(
            bool(row.conditions.get("deterministic")) for _, row in pairs
        )
        if deterministic:
            differs = len(set(values)) > 1
        else:
            span = max(values) - min(values)
            scale = max((abs(v) for v in values), default=0.0)
            differs = scale > 0 and span / scale > REPLAY_METRIC_TOLERANCE
        if differs:
            flagged.append({
                "key": key,
                "version": version,
                "values": values,
                "batches": [snap.id for snap, _ in pairs],
            })
    return flagged


def _best_tradeoffs(snapshots: Sequence[BatchSnapshot]) -> list[dict[str, object]]:
    """Best per task against what measuring that system cost (results, time)."""
    best = _best_per_task(snapshots)
    tradeoffs: list[dict[str, object]] = []
    for task, payload in sorted(best.items()):
        rows = [
            row
            for snap in snapshots
            for row in snap.results
            if row.task == task and row.system_hash == payload["system_hash"]
        ]
        tradeoffs.append({
            **payload,
            "task": task,
            "results_spent": len(rows),
            "walltime_s": sum(row.walltime_s for row in rows),
        })
    return tradeoffs


def _tuning_label(value: object) -> str:
    """The declared tuning budgets, as ``8/8``; empty when none were declared."""
    if not isinstance(value, list) or not value:
        return ""
    return "tuning " + "/".join(str(v) for v in value)


def _batch_rows(
    snapshots: Sequence[BatchSnapshot], claims: object
) -> list[dict[str, object]]:
    """One row per ExperimentBatch: what it wrote and how it stopped."""
    stopped_at = {
        str(claim["batch"])
        for claim in cast("list[dict[str, object]]", claims or [])
        if claim.get("stop_reason") == "sequential"
    }
    rows: list[dict[str, object]] = []
    for snap in snapshots:
        max_results = snap.header.get("max_results")
        non_ok = any(r.status != "ok" for r in snap.results)
        if isinstance(max_results, int) and len(snap.results) >= max_results:
            stopped = "budget spent"
        elif snap.id in stopped_at:
            stopped = "stopped at a decided look"
        elif non_ok:
            stopped = "stopped with failures"
        elif snap.results:
            stopped = "completed"
        else:
            stopped = "no results"
        confirm = snap.header.get("confirm")
        members = confirm.get("systems") if isinstance(confirm, Mapping) else None
        tuning = (
            [
                int(cast("int", member.get("tuning_results") or 0))
                for member in members
                if isinstance(member, Mapping)
            ]
            if isinstance(members, list)
            else []
        )
        rows.append({
            "id": snap.id,
            "question": snap.header.get("question"),
            "kind": snap.header.get("kind"),
            "version": snap.version,
            "created": snap.created,
            "results": len(snap.results),
            "max_results": max_results,
            "stopped": stopped,
            "tuning": tuning,
        })
    return rows


def build_report(
    snapshots: Sequence[BatchSnapshot],
    *,
    tasks: Sequence[str] | None = None,
    previous: Mapping[str, object] | None = None,
    compare: tuple[str, str] | None = None,
    version: str | None = None,
) -> dict[str, object]:
    """The one report data structure: state first, then progress."""
    chosen = (
        list(tasks)
        if tasks is not None
        else sorted({r.task for s in snapshots for r in s.results})
    )
    entries = coverage_entries(snapshots, chosen) if chosen else []
    gate = coverage_gate(entries)
    failures = _failure_map(snapshots, entries)
    best = _best_per_task(snapshots)
    classified = sum(
        int(n)
        for name, n in cast("dict[str, int]", gate["by_classification"]).items()
        if name not in _UNFINISHED
    )
    prev_classified = 0
    if previous is not None:
        prev_gate = previous.get("coverage")
        if isinstance(prev_gate, Mapping):
            prev_by = prev_gate.get("by_classification")
            if isinstance(prev_by, Mapping):
                prev_classified = sum(
                    int(n) for name, n in prev_by.items() if name not in _UNFINISHED
                )
    claims_section = {
        "claims": evaluate_claims(snapshots),
        "exploratory": exploratory_comparisons(snapshots),
        "best_tradeoffs": _best_tradeoffs(snapshots),
        "requested_comparison": (
            compare_pair(snapshots, compare[0], compare[1])
            if compare is not None
            else None
        ),
    }
    findings = [
        f"best on {task}: {payload['value']} ({payload['metric']}) in {payload['batch']}"
        for task, payload in best.items()
    ]
    findings.extend(
        f"claim check {claim['batch']}: {claim['verdict']}"
        + (f" effect {claim['effect']}" if claim.get("effect") is not None else "")
        for claim in cast("list[dict[str, object]]", claims_section["claims"])
    )
    live_failures = [failure for failure in failures if failure.get("state") == "live"]
    if live_failures:
        findings.append(
            f"{len(live_failures)} live failure cluster(s); "
            f"largest: {live_failures[0]['cause']}"
        )
    from computronium.measure.batch import current_code_version

    return {
        "counts": counts(snapshots),
        "coverage": {"entries": entries, "gate": gate},
        "best_per_task": best,
        "claims": claims_section["claims"],
        "exploratory": claims_section["exploratory"],
        "failures": failures,
        "tests": _test_map(snapshots, current_code_version()),
        "digital": None if version is None else digital_gate(snapshots, version),
        "batches": _batch_rows(snapshots, claims_section["claims"]),
        "disagreements": _disagreements(snapshots),
        "progress": {
            "newly_classified": classified - prev_classified,
            "findings": findings,
            "claims": claims_section["claims"],
            "best_tradeoffs": claims_section["best_tradeoffs"],
            "requested_comparison": claims_section["requested_comparison"],
        },
    }


def _md_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_report_md(report: Mapping[str, object]) -> str:
    """The full report as markdown: state first, then progress, then the gate."""
    gate = cast("dict[str, object]", report.get("coverage", {}).get("gate", {}))  # type: ignore[attr-defined]
    verdict = "PASS" if gate.get("passed") else "FAIL"
    lines = [
        "# measure report",
        "",
        f"## Coverage gate: {verdict}",
        "",
    ]
    for reason in cast("list[str]", gate.get("reasons") or []):
        lines.append(f"- {reason}")
    lines.append("")
    digital = report.get("digital")
    if isinstance(digital, Mapping):
        lines.extend([
            f"## Digital gate: {'PASS' if digital.get('passed') else 'FAIL'}",
            "",
            f"- version: {str(digital.get('version'))[:12]}",
            f"- qualified: {digital.get('qualified', 0)} / {digital.get('active', 0)}",
        ])
        for reason in cast("list[str]", digital.get("reasons") or []):
            lines.append(f"- {reason}")
        lines.append("")
    lines.append(
        render_counts(cast("dict[str, object]", report.get("counts") or {})).rstrip()
    )
    lines.append("")
    by_class = cast("dict[str, int]", gate.get("by_classification") or {})
    lines.extend(_table("coverage by classification", sorted(by_class.items())))
    lines.append("")
    best = cast("dict[str, dict[str, object]]", report.get("best_per_task") or {})
    lines.extend(
        _table(
            "best per task",
            [
                (task, f"{p.get('value')} ({p.get('metric')}) — {p.get('batch')}")
                for task, p in sorted(best.items())
            ],
        )
    )
    lines.append("")
    failures = cast("list[dict[str, object]]", report.get("failures") or [])
    lines.extend(
        _table(
            "failures by cause × task",
            [
                (
                    f"{f.get('cause')} × {f.get('task')} × {f.get('option', '')}"
                    + (
                        f" — {f.get('state')}"
                        if f.get("state") not in {None, "live"}
                        else ""
                    ),
                    f"x{f.get('count')} — {_md_cell(str(f.get('error') or '')[:80])}",
                )
                for f in failures
            ],
        )
    )
    lines.append("")
    tests = cast("list[dict[str, object]]", report.get("tests") or [])
    lines.extend(
        _table(
            "tests (fix headers)",
            [
                (
                    str(t.get("path")),
                    f"{t.get('outcome') or ('passed' if t.get('passed') else 'failed')}"
                    f" ({t.get('version')})",
                )
                for t in tests
            ],
        )
    )
    lines.append("")
    batches = cast("list[dict[str, object]]", report.get("batches") or [])
    lines.extend(
        _table(
            "ExperimentBatches",
            [
                (
                    str(b.get("id")),
                    f"{b.get('kind')} — {b.get('stopped')} — {b.get('results')} row(s)"
                    + (
                        f" — {_tuning_label(b.get('tuning'))}"
                        if _tuning_label(b.get("tuning"))
                        else ""
                    ),
                )
                for b in batches
            ],
        )
    )
    claims = cast("list[dict[str, object]]", report.get("claims") or [])
    lines.append("")
    lines.extend(
        _table(
            "claims (confirm ExperimentBatches)",
            [
                (
                    str(c.get("batch")),
                    f"{c.get('verdict')} — effect {c.get('effect')} "
                    f"[{c.get('lo')}, {c.get('hi')}] p={c.get('p_value')} "
                    f"n={c.get('n')} stop={c.get('stop_reason')}"
                    + (
                        " — failed: "
                        + ", ".join(
                            str(ch.get("name"))
                            for ch in cast(
                                "list[dict[str, object]]", c.get("checks") or []
                            )
                            if not ch.get("passed")
                        )
                        if any(
                            not ch.get("passed")
                            for ch in cast(
                                "list[dict[str, object]]", c.get("checks") or []
                            )
                        )
                        else ""
                    ),
                )
                for c in claims
            ],
        )
    )
    exploratory = cast("list[dict[str, object]]", report.get("exploratory") or [])
    lines.append("")
    lines.extend(
        _table(
            "exploratory comparisons vs reference (q-values)",
            [
                (
                    f"{e.get('task')} × {str(e.get('treatment'))[:12]}",
                    f"effect {e.get('effect')} p={e.get('p_value')} "
                    f"q={e.get('q_value')} n={e.get('n')}",
                )
                for e in exploratory
            ],
        )
    )
    lines.append("")
    progress = cast("dict[str, object]", report.get("progress") or {})
    requested = progress.get("requested_comparison")
    if isinstance(requested, Mapping):
        lines.append(
            f"- requested comparison: {requested.get('verdict')} "
            f"(pooled {cast('dict[str, object]', requested.get('pooled') or {}).get('effect')})"
        )
        lines.append("")
    lines.extend([
        "",
        "## Progress",
        "",
        f"- newly classified since previous report: {progress.get('newly_classified', 0)}",
    ])
    for finding in cast("list[str]", progress.get("findings") or []):
        lines.append(f"- {finding}")
    disagreements = cast("list[dict[str, object]]", report.get("disagreements") or [])
    if disagreements:
        lines.append(f"- {len(disagreements)} cross-batch disagreement(s) to explain")
    return "\n".join(lines) + "\n"


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _page(title: str, body: str) -> str:
    return (
        '<!DOCTYPE html>\n<html><head><meta charset="utf-8">'
        f"<title>measure — {_esc(title)}</title></head><body>"
        '<nav><a href="/">overview</a> · <a href="/state">state</a> · '
        '<a href="/failures">failures</a> · <a href="/tests">tests</a> · '
        '<a href="/progress">progress</a></nav>'
        f"<h1>{_esc(title)}</h1>{body}</body></html>\n"
    )


def _html_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    head = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def render_report_html(report: Mapping[str, object]) -> str:
    """The same report data as a static HTML snapshot (no live rescan)."""
    gate = cast("dict[str, object]", report.get("coverage", {}).get("gate", {}))  # type: ignore[attr-defined]
    by_class = cast("dict[str, int]", gate.get("by_classification") or {})
    claims = cast("list[dict[str, object]]", report.get("claims") or [])
    best = cast("dict[str, dict[str, object]]", report.get("best_per_task") or {})
    failures = cast("list[dict[str, object]]", report.get("failures") or [])
    tests = cast("list[dict[str, object]]", report.get("tests") or [])
    batches = cast("list[dict[str, object]]", report.get("batches") or [])
    body = (
        f"<p>Coverage gate: <strong>{'PASS' if gate.get('passed') else 'FAIL'}</strong> "
        f"({gate.get('legal_pairs')} legal pairs, {gate.get('illegal_pairs')} illegal)</p>"
        + _html_table(
            ["classification", "count"],
            [(_esc(k), _esc(v)) for k, v in sorted(by_class.items())],
        )
        + _html_table(
            ["task", "best"],
            [
                (_esc(task), f"{_esc(p.get('value'))} ({_esc(p.get('metric'))})")
                for task, p in sorted(best.items())
            ],
        )
        + _html_table(
            ["cause", "task", "option", "state", "count", "representative error"],
            [
                (
                    _esc(f.get("cause")),
                    _esc(f.get("task")),
                    _esc(f.get("option")),
                    _esc(f.get("state", "live")),
                    _esc(f.get("count")),
                    _esc(str(f.get("error") or "")[:160]),
                )
                for f in failures
            ],
        )
        + _html_table(
            ["test", "latest outcome", "code version", "batch"],
            [
                (
                    _esc(t.get("path")),
                    _esc(
                        str(
                            t.get("outcome")
                            or ("passed" if t.get("passed") else "failed")
                        )
                    ),
                    _esc(t.get("version")),
                    _esc(t.get("batch")),
                )
                for t in tests
            ],
        )
        + _html_table(
            ["claim batch", "verdict", "effect"],
            [
                (_esc(c.get("batch")), _esc(c.get("verdict")), _esc(c.get("effect")))
                for c in claims
            ],
        )
        + _html_table(
            ["ExperimentBatch", "kind", "stopped", "results", "tuning"],
            [
                (
                    _esc(b.get("id")),
                    _esc(b.get("kind")),
                    _esc(b.get("stopped")),
                    _esc(b.get("results")),
                    _esc(_tuning_label(b.get("tuning"))),
                )
                for b in batches
            ],
        )
        + "<p>Serve live with <code>report --serve</code> for drilldown.</p>"
    )
    return _page("report snapshot", body)


def _evidence_link(
    snapshots: Sequence[BatchSnapshot], task: str, system_hash: str
) -> str:
    for snap in snapshots:
        for row in snap.results:
            if row.task == task and row.system_hash == system_hash:
                return (
                    f'<a href="/result?batch={_esc(snap.id)}&amp;key={_esc(row.key)}'
                    f'&amp;attempt={row.attempt}">evidence</a>'
                )
    return ""


def _result_page(snapshots: Sequence[BatchSnapshot], query: Mapping[str, str]) -> str:
    for snap in snapshots:
        if snap.id != query.get("batch"):
            continue
        for row in snap.results:
            if row.key == query.get("key") and str(row.attempt) == query.get(
                "attempt", "0"
            ):
                body = (
                    _html_table(
                        ["field", "value"],
                        [
                            ("batch", _esc(snap.id)),
                            ("code_version", _esc(snap.version)),
                            ("task", _esc(row.task)),
                            ("seed", _esc(row.seed)),
                            ("attempt", _esc(row.attempt)),
                            ("system_hash", _esc(row.system_hash)),
                            ("status", _esc(row.status)),
                            ("cause", _esc(row.cause or "")),
                            ("error", _esc(row.error or "")),
                            ("metric", f"{_esc(row.metric)}={_esc(row.score())}"),
                            ("bar", _esc(row.bar)),
                            ("direction", _esc(row.direction)),
                            ("epochs_run", _esc(row.epochs_run)),
                            ("param_count", _esc(row.param_count)),
                            ("walltime_s", _esc(row.walltime_s)),
                            (
                                "system",
                                _esc(
                                    json.dumps(
                                        dict(row.system), sort_keys=True, default=str
                                    )
                                ),
                            ),
                            (
                                "curve",
                                _esc(
                                    json.dumps(
                                        [dict(c) for c in row.curve], default=str
                                    )
                                ),
                            ),
                            (
                                "conditions",
                                _esc(
                                    json.dumps(
                                        dict(row.conditions),
                                        sort_keys=True,
                                        default=str,
                                    )
                                ),
                            ),
                        ],
                    )
                    + '<p><a href="/failures">back to failures</a></p>'
                )
                return _page("result", body)
    return _page("result", "<p>No such result row.</p>")


def _failures_page(
    snapshots: Sequence[BatchSnapshot], report: Mapping[str, object]
) -> str:
    rows = []
    for failure in cast("list[dict[str, object]]", report["failures"]):
        rows.append((
            _esc(failure["cause"]),
            _esc(failure["task"]),
            _esc(failure.get("option", "")),
            _esc(failure.get("state", "live")),
            _esc(failure["count"]),
            _esc(str(failure["error"] or "")[:160]),
            _evidence_link(
                snapshots, str(failure["task"]), str(failure["system_hash"])
            ),
        ))
    return _page(
        "failures",
        _html_table(
            [
                "cause",
                "task",
                "option",
                "state",
                "count",
                "representative error",
                "evidence",
            ],
            rows,
        ),
    )


def _tests_page(report: Mapping[str, object]) -> str:
    rows = [
        (
            _esc(t["path"]),
            _esc(str(t.get("outcome") or ("passed" if t["passed"] else "failed"))),
            _esc(str(t.get("version", ""))),
            _esc(str(t.get("batch", ""))),
        )
        for t in cast("list[dict[str, object]]", report["tests"])
    ]
    return _page(
        "tests",
        _html_table(["test", "latest outcome", "code version", "batch"], rows),
    )


def _progress_page(query: Mapping[str, str], reports_dir: Path | None) -> str:
    listing = ""
    if reports_dir is not None and reports_dir.exists():
        links = []
        for path in sorted(reports_dir.glob("*.json")):
            links.append(
                f'<li><a href="/progress?pass={_esc(path.stem)}">{_esc(path.stem)}</a></li>'
            )
        listing = "<ul>" + "".join(links) + "</ul>"
    detail = ""
    chosen = query.get("pass")
    if chosen and reports_dir is not None:
        path = reports_dir / f"{chosen}.json"
        if path.exists():
            try:
                past = json.loads(path.read_text(encoding="utf-8"))
                past_gate = cast(
                    "dict[str, object]", past.get("coverage", {}).get("gate", {})
                )
                detail = (
                    f"<p>Pass {_esc(chosen)}: gate "
                    f"{'PASS' if past_gate.get('passed') else 'FAIL'}; counts "
                    f"{_esc(past.get('counts', {}).get('results'))} row(s).</p>"
                )
                past_claims = cast("list[dict[str, object]]", past.get("claims") or [])
                if past_claims:
                    detail += _html_table(
                        ["claim batch", "verdict", "effect"],
                        [
                            (
                                _esc(c.get("batch")),
                                _esc(c.get("verdict")),
                                _esc(c.get("effect")),
                            )
                            for c in past_claims
                        ],
                    )
            except OSError, json.JSONDecodeError:
                detail = "<p>Unreadable archived report.</p>"
    return _page("progress", listing + detail)


def _state_page(
    snapshots: Sequence[BatchSnapshot],
    report: Mapping[str, object],
    query: Mapping[str, str],
) -> str:
    entries = cast("list[dict[str, object]]", report["coverage"]["entries"])  # type: ignore[index]
    rows = []
    for entry in entries:
        if query.get("task") and entry["task"] != query["task"]:
            continue
        if query.get("axis") and entry["axis"] != query["axis"]:
            continue
        if query.get("value") and entry["value"] != query["value"]:
            continue
        price = entry.get("price_s")
        rows.append((
            _esc(entry["task"]),
            _esc(entry["axis"]),
            _esc(entry["value"]),
            _esc(entry["classification"]),
            _esc(entry["cause"] or ""),
            _esc(str(entry.get("error") or "")[:120]),
            _esc(entry.get("refusal") or ""),
            _esc(f"{price:.3f}" if isinstance(price, (int, float)) else ""),
            _evidence_link(snapshots, str(entry["task"]), str(entry["system_hash"])),
        ))
    return _page(
        "state",
        _html_table(
            [
                "task",
                "axis",
                "value",
                "classification",
                "cause",
                "error",
                "refusal",
                "price s",
                "evidence",
            ],
            rows,
        ),
    )


def _overview_page(report: Mapping[str, object]) -> str:
    gate = cast("dict[str, object]", report["coverage"]["gate"])  # type: ignore[index]
    by_class = cast("dict[str, int]", gate.get("by_classification") or {})
    highlights = (
        cast("dict[str, object]", report.get("progress") or {}).get("findings") or []
    )
    reasons = "".join(
        f"<li>{_esc(r)}</li>" for r in cast("list[str]", gate.get("reasons") or [])
    )
    body = (
        f"<p>Coverage gate: <strong>{'PASS' if gate.get('passed') else 'FAIL'}</strong> "
        f"({gate.get('legal_pairs')} legal pairs, {gate.get('illegal_pairs')} illegal)</p>"
        + (f"<ul>{reasons}</ul>" if reasons else "")
        + _html_table(
            ["classification", "count"],
            [(_esc(k), _esc(v)) for k, v in sorted(by_class.items())],
        )
        + "<h2>Latest highlights</h2><ul>"
        + "".join(f"<li>{_esc(h)}</li>" for h in cast("list[str]", highlights))
        + "</ul>"
        + _html_table(
            ["task", "best"],
            [
                (
                    f'<a href="/state?task={_esc(task)}">{_esc(task)}</a>',
                    f"{_esc(p.get('value'))} ({_esc(p.get('metric'))})",
                )
                for task, p in cast(
                    "dict[str, dict[str, object]]", report.get("best_per_task") or {}
                ).items()
            ],
        )
    )
    return _page("overview", body)


def dashboard_page(
    snapshots: Sequence[BatchSnapshot],
    view: str,
    query: Mapping[str, str],
    *,
    reports_dir: Path | None = None,
) -> str:
    """One dashboard page; the caller rescans the files on every request."""
    if view == "result":
        return _result_page(snapshots, query)
    tasks = sorted({r.task for s in snapshots for r in s.results})
    report = build_report(snapshots, tasks=tasks)
    if view == "failures":
        return _failures_page(snapshots, report)
    if view == "tests":
        return _tests_page(report)
    if view == "progress":
        return _progress_page(query, reports_dir)
    if view == "state":
        return _state_page(snapshots, report, query)
    return _overview_page(report)
