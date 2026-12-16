"""The digital exercise over tasks, primitives and the experiment system (TODO148).

The exercise reads the current registry, not a stored table:

* every task's legal reference composes at that task's own shape;
* every active digital primitive runs its micro-case on the digital substrate;
* the coverage catalogue names every task and counts the primitives a
  companion repair adds outside the one-axis options.

Measured 2026-12-16: 35 tasks reference-composed; 64 active digital
primitives stepped; 2 declared plasticity gaps and 9 other substrates are
outside the digital exercise; the coverage gate passes with 1,627 legal
pairs, and 8 active digital primitives sit outside the one-axis catalogue.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
from computronium.experiment.schema.coordinate import DEFAULT_AXES

if TYPE_CHECKING:
    from collections.abc import Iterator

    from computronium.primitives.protocol import PrimitiveSpec


@dataclass(frozen=True, slots=True)
class CoverageExercise:
    """The coverage gate's counts and the catalogue's named gaps."""

    gate_passed: bool
    legal_pairs: int
    missing_tasks: tuple[str, ...]
    missing_primitives: tuple[str, ...]


def _digital_specs() -> Iterator[tuple[PrimitiveSpec, str]]:
    from computronium.acceleration.spec import axis_segment
    from computronium.primitives.registry import list_primitives

    for spec in list_primitives():
        segment = axis_segment(spec.axis)
        name = spec.id.rsplit(".", 1)[-1]
        if segment == "substrate" and name != "digital":
            yield spec, "other_substrate"
            continue
        row = AXES_REGISTRIES[StructuralAxis(segment)].get(name)
        if row is not None and not row.available:
            yield spec, "declared_gap"
            continue
        yield spec, "active"


def _task_exercise() -> tuple[Counter[str], list[str]]:
    from computronium.experiment.kernel.compose import compose_cell_system
    from computronium.experiment.kernel.evaluate import (
        _declared_task,
        task_instance,
        task_shape,
    )
    from computronium.experiment.registry.task_registry import get_task_registry
    from computronium.measure.systems import reference_system, refusal_for

    counts: Counter[str] = Counter()
    defects: list[str] = []
    for task in sorted(get_task_registry().task_ids()):
        coordinate = reference_system(task, device="cpu")
        refusal = refusal_for(coordinate, task, device="cpu")
        if refusal is not None:
            counts["refused"] += 1
            defects.append(f"task {task}: {refusal}")
            continue
        shape = task_shape(task, "cpu")
        instance = (
            task_instance(task, "cpu")
            if coordinate.geometry == "graph"
            else _declared_task(task, "cpu")
        )
        try:
            compose_cell_system(
                coordinate=coordinate,
                geometry={},
                input_shape=shape.input_shape,
                output_dim=shape.output_dim,
                param_budget=50_000,
                task=instance,
            )
            counts["composed"] += 1
        except Exception as exc:  # ruff: ignore[blind-except] - one defect is a row
            counts["defect"] += 1
            defects.append(f"task {task}: {type(exc).__name__}: {exc}")
    return counts, defects


def _primitive_exercise() -> tuple[Counter[str], list[str]]:
    from computronium.primitives.cases import (
        PrimitiveImpossibleError,
        build_case,
        cell_config,
    )
    from computronium.primitives.protocol import ReferenceAdapter

    counts: Counter[str] = Counter()
    defects: list[str] = []
    for spec, status in _digital_specs():
        counts[status] += 1
        if status != "active":
            continue
        try:
            config = cell_config(spec, "digits")
        except PrimitiveImpossibleError as exc:
            counts["impossible"] += 1
            defects.append(f"{spec.id}: {exc}")
            continue
        except Exception as exc:  # ruff: ignore[blind-except] - one defect is a row
            counts["compose_defect"] += 1
            defects.append(f"{spec.id}: {type(exc).__name__}: {exc}")
            continue
        if str(config.substrate.substrate_type) != "digital":
            counts["non_digital_cell"] += 1
            continue
        try:
            case = build_case(spec, "digits", seed=0, cell=config, device="cpu")
            ReferenceAdapter(spec).reference_step(case)
            counts["stepped"] += 1
        except Exception as exc:  # ruff: ignore[blind-except] - one defect is a row
            counts["step_defect"] += 1
            defects.append(f"{spec.id}: {type(exc).__name__}: {exc}")
    return counts, defects


def _coverage_exercise(results_dir: Path) -> CoverageExercise:
    from computronium.experiment.registry.task_registry import get_task_registry
    from computronium.measure.batch import scan_batches
    from computronium.measure.report import coverage_entries, coverage_gate

    entries = coverage_entries(scan_batches(results_dir))
    legal = [entry for entry in entries if entry.get("legal")]
    tasks = {str(entry.get("task")) for entry in legal}
    missing_tasks = sorted(set(get_task_registry().task_ids()) - tasks)
    present: set[tuple[str, str]] = set()
    for entry in legal:
        system = entry.get("system")
        if not isinstance(system, Mapping):
            continue
        for axis in DEFAULT_AXES:
            present.add((axis, str(system.get(axis))))
    missing: list[str] = []
    for spec, status in _digital_specs():
        if status != "active":
            continue
        axis = spec.axis.rsplit(".", 1)[-1]
        name = spec.id.rsplit(".", 1)[-1]
        if (axis, name) not in present:
            missing.append(spec.id)
    return CoverageExercise(
        gate_passed=bool(coverage_gate(entries)["passed"]),
        legal_pairs=len(legal),
        missing_tasks=tuple(missing_tasks),
        missing_primitives=tuple(sorted(missing)),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    args = parser.parse_args()
    tasks, task_defects = _task_exercise()
    primitives, primitive_defects = _primitive_exercise()
    coverage = _coverage_exercise(args.results_dir)
    print("tasks: " + ", ".join(f"{name} {tasks[name]}" for name in sorted(tasks)))
    print(
        "primitives: "
        + ", ".join(f"{name} {primitives[name]}" for name in sorted(primitives))
    )
    print(
        "coverage: "
        f"gate {coverage.gate_passed}, legal {coverage.legal_pairs}, "
        f"missing tasks {len(coverage.missing_tasks)}, "
        f"missing digital primitives {len(coverage.missing_primitives)}"
    )
    for defect in [*task_defects, *primitive_defects]:
        print(f"defect: {defect}")
    if coverage.missing_tasks:
        print("missing tasks: " + ", ".join(coverage.missing_tasks))
    if coverage.missing_primitives:
        print("outside one-axis catalogue: " + ", ".join(coverage.missing_primitives))


if __name__ == "__main__":
    main()
