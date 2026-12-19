"""The capability inventory: one row per axis value, generated from the store.

Legality comes from ``refusal_for`` (the one legality index), the stored rows
and the every-option grid. Measured tasks carry a primary-scored success;
viable tasks carry a success above the task's chance floor at the measured
box. Kernel status and the last version travel on the same row, so the
performance ladder is visible next to the primitive. No hand-maintained list:
the axis registries name the population, the primitive registry names the
kernel rung, and ``scan_batches`` supplies the evidence.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from importlib import import_module
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import DEFAULT_AXES
from computronium.measure.batch import scan_batches
from computronium.measure.report import _coordinate_of, coverage_entries

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.measure.batch import BatchSnapshot, Result

__all__ = ["capabilities", "render_capabilities", "render_reference"]


def _axis_values() -> dict[str, list[str]]:
    """Every available axis value, per axis, from the harvested registries."""
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
    from computronium.experiment.schema.seed_registries import seed_all_registries

    seed_all_registries()
    values: dict[str, list[str]] = {}
    for axis in StructuralAxis:
        values[axis.value] = sorted(
            spec.name for spec in AXES_REGISTRIES[axis] if spec.available
        )
    return values


def _unavailable() -> list[str]:
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
    from computronium.experiment.schema.seed_registries import seed_all_registries

    seed_all_registries()
    return sorted(
        f"{axis.value}.{spec.name}"
        for axis in StructuralAxis
        for spec in AXES_REGISTRIES[axis]
        if not spec.available
    )


def _primitive_rows() -> dict[tuple[str, str], object]:
    """Primitive specs by ``(axis, value)``, keyed by the id's own suffix."""
    from computronium.primitives.registry import REGISTRY

    return {(spec.axis, spec.id.rsplit(".", 1)[-1]): spec for spec in REGISTRY.values()}


def _acceleration_status() -> dict[str, str]:
    """The acceleration registry's promotion rung, keyed by primitive id."""
    from computronium.acceleration.registry import primitives

    return {spec.id: spec.status for spec in primitives()}


@cache
def _has_identity_card(ontology_class: str) -> bool:
    """Whether the primitive's public class declares an identity card."""
    module_name, _, class_name = ontology_class.rpartition(".")
    if not module_name or not class_name:
        return False
    return hasattr(getattr(import_module(module_name), class_name), "IDENTITY_CARD")


def _chance_floors(tasks: Sequence[str]) -> dict[str, tuple[str, str, float] | None]:
    """Each task's chance floor, its primary metric and direction."""
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    registry = get_task_registry()
    floors: dict[str, tuple[str, str, float] | None] = {}
    for task in tasks:
        try:
            spec = registry.get(task)
        except Exception:  # ruff: ignore[blind-except] - an unknown task is a gap, not a crash
            floors[task] = None
            continue
        bar = primary_pass_bar(spec)
        floors[task] = (
            None if bar is None else (bar.metric_key, bar.direction, float(bar.floor))
        )
    return floors


def _clears_chance(row: Result, floor: tuple[str, str, float] | None) -> bool:
    """Whether a scored row clears its task's chance rate."""
    score = row.score()
    if score is None or floor is None:
        return False
    _metric, direction, rate = floor
    return score > rate if direction == "maximize" else score < rate


def _legal_rows(
    snapshots: Sequence[BatchSnapshot],
    entries: Sequence[Mapping[str, object]],
    tasks: Sequence[str],
) -> list[tuple[Result, Coordinate, str]]:
    """Every stored row whose coordinate the one legality index allows."""
    from computronium.measure.systems import refusal_for

    wanted = set(tasks)
    star: dict[tuple[str, str], bool] = {
        (str(entry["task"]), str(entry["system_hash"])): bool(entry.get("legal"))
        for entry in entries
    }
    cache: dict[tuple[str, str], bool] = {}
    rows: list[tuple[Result, Coordinate, str]] = []
    for snap in snapshots:
        for row in snap.results:
            if row.task not in wanted:
                continue
            coordinate = _coordinate_of(row)
            if coordinate is None:
                continue
            key = (row.task, row.system_hash)
            legal = star.get(key)
            if legal is None:
                legal = cache.setdefault(
                    key,
                    refusal_for(coordinate, row.task) is None,
                )
            if legal:
                rows.append((row, coordinate, snap.version))
    return rows


@dataclass(frozen=True, slots=True)
class _Aggregate:
    """Legal stored evidence by axis value."""

    legal: dict[tuple[str, str], set[str]] = field(
        default_factory=lambda: defaultdict(set)
    )
    measured: dict[tuple[str, str], set[str]] = field(
        default_factory=lambda: defaultdict(set)
    )
    viable: dict[tuple[str, str], set[str]] = field(
        default_factory=lambda: defaultdict(set)
    )
    times: dict[tuple[str, str], list[float]] = field(
        default_factory=lambda: defaultdict(list)
    )
    last: dict[tuple[str, str], tuple[str, str]] = field(default_factory=dict)
    rows: dict[tuple[str, str], int] = field(default_factory=lambda: defaultdict(int))


def _declared_legal(
    entries: Sequence[Mapping[str, object]],
) -> dict[tuple[str, str], set[str]]:
    """Tasks whose every-option grid has a legal cell carrying each value."""
    legal: dict[tuple[str, str], set[str]] = defaultdict(set)
    for entry in entries:
        system = entry.get("system")
        if not entry.get("legal") or not isinstance(system, Mapping):
            continue
        for axis in DEFAULT_AXES:
            legal[axis, str(system[axis])].add(str(entry["task"]))
    return legal


def _evidence(
    rows: Sequence[tuple[Result, Coordinate, str]],
    floors: Mapping[str, tuple[str, str, float] | None],
) -> _Aggregate:
    """Aggregate legal stored rows by axis value: tasks, price and version."""
    aggregate = _Aggregate()
    for row, coordinate, version in rows:
        created = str(row.created)
        for axis in DEFAULT_AXES:
            key = (axis, str(getattr(coordinate, axis)))
            aggregate.legal[key].add(row.task)
            aggregate.rows[key] += 1
            previous = aggregate.last.get(key)
            if previous is None or created >= previous[0]:
                aggregate.last[key] = (created, version)
            if row.status != "ok" or row.score() is None:
                continue
            aggregate.measured[key].add(row.task)
            if row.walltime_s > 0:
                aggregate.times[key].append(row.walltime_s)
            if _clears_chance(row, floors.get(row.task)):
                aggregate.viable[key].add(row.task)
    return aggregate


def _inventory_rows(
    axes: Mapping[str, list[str]],
    declared: Mapping[tuple[str, str], set[str]],
    aggregate: _Aggregate,
    primitives: Mapping[tuple[str, str], object],
    acceleration: Mapping[str, str],
) -> list[dict[str, object]]:
    """One generated row per available axis value."""
    inventory: list[dict[str, object]] = []
    for axis, values in axes.items():
        for value in values:
            key = (axis, value)
            spec = primitives.get(key)
            times = aggregate.times.get(key, [])
            last = aggregate.last.get(key)
            public_symbol = str(getattr(spec, "ontology_class", "") or "")
            inventory.append({
                "axis": axis,
                "value": value,
                "id": str(getattr(spec, "id", "")),
                "public_symbol": public_symbol,
                "config_factory": str(getattr(spec, "config_factory", "") or ""),
                "capability_card": str(getattr(spec, "capability_card", "") or ""),
                "identity_card": _has_identity_card(public_symbol),
                "legal_tasks": sorted(
                    declared.get(key, set()) | aggregate.legal.get(key, set())
                ),
                "measured_tasks": sorted(aggregate.measured.get(key, ())),
                "viable_tasks": sorted(aggregate.viable.get(key, ())),
                "rows": aggregate.rows.get(key, 0),
                "median_price_s": statistics.median(times) if times else None,
                "last_version": None if last is None else last[1],
                "kernel_status": str(getattr(spec, "kernel_status", "absent")),
                "kernel_rung": acceleration.get(
                    str(getattr(spec, "id", "")), "reference_only"
                ),
                "kernel_entrypoint": (
                    str(getattr(spec, "kernel_entrypoint", "") or "") or None
                ),
                "available": bool(getattr(spec, "available", True)),
            })
    return inventory


def capabilities(
    results_dir: Path,
    *,
    tasks: Sequence[str] | None = None,
    snapshots: Sequence[BatchSnapshot] | None = None,
) -> dict[str, object]:
    """The capability inventory: axes, primitives, evidence and kernel rungs."""
    from computronium.experiment.registry.task_registry import get_task_registry

    chosen = list(get_task_registry().task_ids()) if tasks is None else list(tasks)
    scanned = scan_batches(results_dir) if snapshots is None else list(snapshots)
    entries = coverage_entries(scanned, chosen)
    rows = _legal_rows(scanned, entries, chosen)
    floors = _chance_floors(chosen)
    axes = _axis_values()
    declared = _declared_legal(entries)
    aggregate = _evidence(rows, floors)
    inventory = _inventory_rows(
        axes, declared, aggregate, _primitive_rows(), _acceleration_status()
    )
    return {
        "axes": {axis: len(values) for axis, values in axes.items()},
        "primitives": len(inventory),
        "unavailable": _unavailable(),
        "evidence_rows": len(rows),
        "totals": {
            "legal": sum(1 for row in inventory if row["legal_tasks"]),
            "measured": sum(1 for row in inventory if row["measured_tasks"]),
            "viable": sum(1 for row in inventory if row["viable_tasks"]),
            "kernel_verified": sum(
                1 for row in inventory if row["kernel_status"] == "implemented"
            ),
        },
        "inventory": inventory,
    }


def render_capabilities(data: Mapping[str, object]) -> str:
    """The capability inventory as a text table, wide enough to scan."""
    inventory = data.get("inventory")
    if not isinstance(inventory, list):
        return "capabilities: no inventory\n"
    axes = data.get("axes")
    totals = data.get("totals")
    lines = [
        "# capabilities",
        "",
        f"- axes: {axes}",
        f"- primitives: {data.get('primitives', 0)}",
        f"- unavailable: {data.get('unavailable') or []}",
        f"- legal rows: {data.get('evidence_rows', 0)}",
        f"- totals: {totals}",
        "",
        "| axis | value | legal | measured | viable | median s | kernel | last |",
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for row in inventory:
        if not isinstance(row, Mapping):
            continue
        legal = row.get("legal_tasks")
        measured = row.get("measured_tasks")
        viable = row.get("viable_tasks")
        legal = legal if isinstance(legal, list) else []
        measured = measured if isinstance(measured, list) else []
        viable = viable if isinstance(viable, list) else []
        price = row.get("median_price_s")
        price_text = "-" if price is None else f"{float(price):.2f}"
        last = row.get("last_version")
        lines.append(
            f"| {row['axis']} | {row['value']} | {len(legal)} "
            f"| {len(measured)} | {len(viable)} | {price_text} "
            f"| {row['kernel_status']} | {'-' if last is None else str(last)[:12]} |"
        )
    return "\n".join(lines) + "\n"


def render_reference(data: Mapping[str, object]) -> str:
    """The generated primitive reference: one row per available primitive.

    Registry columns are the primitive's axis, public symbol, config factory,
    kernel status and generated page. The legal-task count is the capability
    inventory's count for the same row, so the reference and the map cannot
    disagree about which tasks the primitive can serve.
    """
    inventory = data.get("inventory")
    if not isinstance(inventory, list):
        return "# Primitive reference\n\nno inventory\n"
    rows = sorted(
        (row for row in inventory if isinstance(row, Mapping)),
        key=lambda row: (str(row.get("axis")), str(row.get("value"))),
    )
    unavailable = data.get("unavailable")
    unavailable = unavailable if isinstance(unavailable, list) else []
    totals = data.get("totals")
    totals = totals if isinstance(totals, Mapping) else {}
    axes = data.get("axes")
    axes = axes if isinstance(axes, Mapping) else {}
    lines = [
        "# Primitive reference",
        "",
        "Generated from `computronium.primitives.registry` by",
        "`scripts/generate_reference.py`. Do not edit by hand.",
        "",
        f"- axes: {len(axes)}",
        f"- available primitives: {data.get('primitives', 0)}",
        f"- unavailable (named): {', '.join(str(name) for name in unavailable) or '-'}",
        f"- kernel verified: {totals.get('kernel_verified', 0)}",
        f"- legal primitives: {totals.get('legal', 0)}",
        "",
        "| axis | primitive | public symbol | config factory "
        "| identity card / page | kernel | legal tasks |",
        "|---|---|---|---|---|---|---:|",
    ]
    for row in rows:
        primitive_id = str(row.get("id") or "")
        segment = primitive_id.split(".")[1] if primitive_id.count(".") >= 1 else ""
        page = f"../generated/primitives/{segment}/{primitive_id.replace('.', '_')}.md"
        card = "[card](../IDENTITY_CARDS.md)" if row.get("identity_card") else "-"
        kernel = str(row.get("kernel_status") or "absent")
        rung = str(row.get("kernel_rung") or "")
        if kernel == "implemented" and rung and rung != "reference_only":
            kernel = f"implemented ({rung})"
        legal = row.get("legal_tasks")
        count = len(legal) if isinstance(legal, list) else 0
        lines.append(
            f"| {row.get('axis')} | {row.get('value')} "
            f"| `{row.get('public_symbol')}` | `{row.get('config_factory')}` "
            f"| {card} / [page]({page}) | {kernel} | {count} |"
        )
    return "\n".join(lines) + "\n"
