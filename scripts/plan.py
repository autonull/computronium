#!/usr/bin/env python3
"""Generic spec-driven preregistration generator.

A spec module in ``scripts/plan_specs`` declares stages, contrasts, budget and
defect queue; this module owns store scanning, disjoint fresh seed allocation,
legality filtering and preregistration serialization. Every box comes from
``reference_system`` / ``coordinate_for`` / ``arm``; every confirm seed list
comes from ``fresh_seed_lists``.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from computronium.measure.batch import current_code_version, scan_batches
from computronium.measure.claims import fresh_seed_lists
from computronium.measure.systems import refusal_for

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from types import ModuleType

    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.measure.batch import BatchSnapshot


@dataclass(frozen=True, slots=True)
class _VirtualRow:
    task: str
    system_hash: str
    seed: int


@dataclass(frozen=True, slots=True)
class _VirtualRows:
    results: Sequence[_VirtualRow]


class _SeedAllocator:
    """Disjoint fresh seed lists across passes, using ``fresh_seed_lists``."""

    def __init__(self, snapshots: Sequence[BatchSnapshot]) -> None:
        self._base = list(snapshots)
        self._virtual: list[_VirtualRow] = []

    def allocate(
        self,
        task: str,
        hashes: Sequence[str],
        *,
        per_list: int = 5,
        n_lists: int = 2,
    ) -> list[list[int]]:
        snapshots = [*self._base, _VirtualRows(self._virtual)]
        lists = fresh_seed_lists(
            snapshots,  # type: ignore[arg-type]
            hashes,
            task,
            n_lists=n_lists,
            per_list=per_list,
        )
        for h in hashes:
            for one in lists:
                self._virtual.extend(_VirtualRow(task, h, seed) for seed in one)
        return lists


def _as_dict(system: Coordinate) -> dict[str, object]:
    return dict(system.to_dict())


class PlanBuilder:
    """Shared stage/seed/legality services for a declarative plan spec."""

    def __init__(
        self,
        out: Path,
        results_dir: Path,
        rows: Sequence[Mapping[str, object]],
        snapshots: Sequence[BatchSnapshot],
        *,
        phase: str = "pass0",
        fresh_confirm: Sequence[str] = (),
        plan_id: str = "plan",
    ) -> None:
        self.plan_id = plan_id
        self.out = out
        self.results_dir = results_dir
        self.rows = list(rows)
        self.snapshots = list(snapshots)
        self.version = current_code_version()
        self.phase = phase
        self.fresh_confirm = tuple(fresh_confirm)
        self.stages: list[dict[str, object]] = []
        self.skipped: list[dict[str, object]] = []
        prior = out / "preregistration.json"
        previous: dict[str, object] = (
            json.loads(prior.read_text(encoding="utf-8")) if prior.exists() else {}
        )
        self.prior_stages: dict[str, Mapping[str, object]] = {
            str(s["id"]): s
            for s in previous.get("stages", [])  # type: ignore[union-attr]
        }
        self.prior_confirms: list[str] = [
            str(c)
            for c in previous.get("confirm_stages", [])  # type: ignore[union-attr]
        ]
        self._allocator = _SeedAllocator(snapshots)

    def allocate(
        self,
        task: str,
        hashes: Sequence[str],
        *,
        per_list: int = 5,
        n_lists: int = 2,
    ) -> list[list[int]]:
        return self._allocator.allocate(
            task, hashes, per_list=per_list, n_lists=n_lists
        )

    def seeds(
        self,
        stage_id: str,
        task: str,
        hashes: Sequence[str],
        per_list: int = 5,
        *,
        n_lists: int = 2,
    ) -> list[list[int]]:
        """Reuse a prior frozen list unless the stage is marked fresh."""
        if any(stage_id.startswith(prefix) for prefix in self.fresh_confirm):
            return self.allocate(task, hashes, per_list=per_list, n_lists=n_lists)
        if stage_id in self.prior_stages:
            frozen = self.prior_stages[stage_id].get("confirm_seeds")
            if frozen:
                return [list(one) for one in frozen]  # type: ignore[union-attr]
        return self.allocate(task, hashes, per_list=per_list, n_lists=n_lists)

    def add(
        self,
        stage_id: str,
        task: str,
        systems: Sequence[Coordinate],
        *,
        kind: str = "explore",
        seeds: Sequence[int] = (0, 1),
        confirm_seeds: Sequence[Sequence[int]] | None = None,
        margin: float | None = None,
        hypothesis: str = "",
        note: str = "",
        epochs: int = 10,
        continual_tasks: int = 0,
        requires: Mapping[str, object] | None = None,
    ) -> dict[str, object] | None:
        legal: list[Coordinate] = []
        for s in systems:
            if refusal_for(s, task, device="cuda") is not None:
                self.skipped.append({
                    "stage": stage_id,
                    "task": task,
                    "system": _as_dict(s),
                })
            else:
                legal.append(s)
        if not legal:
            return None
        path = self.out / "systems" / f"{stage_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {"systems": [_as_dict(s) for s in legal], "task": task}, indent=2
            )
            + "\n",
            encoding="utf-8",
        )
        stage: dict[str, object] = {
            "id": stage_id,
            "task": task,
            "kind": kind,
            "systems": [_as_dict(s) for s in legal],
            "systems_file": str(path),
            "seeds": list(seeds),
            "confirm_seeds": [list(one) for one in confirm_seeds]
            if confirm_seeds
            else None,
            "margin": margin,
            "hypothesis_id": hypothesis or stage_id,
            "note": note,
            "epochs": epochs,
            "continual_tasks": continual_tasks,
            "fidelity": "L1",
            "device": "cuda",
            "batch": f"{self.plan_id}-{stage_id}",
        }
        if requires is not None:
            stage["requires"] = dict(requires)
        self.stages.append(stage)
        return stage


def build(
    spec: str | ModuleType,
    out: Path,
    results_dir: Path,
    *,
    phase: str = "pass0",
    fresh_confirm: Sequence[str] = (),
) -> dict[str, object]:
    """Generate ``preregistration.json`` and ``defect_queue.json`` from a spec."""
    module = (
        importlib.import_module(f"scripts.plan_specs.{spec}")
        if isinstance(spec, str)
        else spec
    )
    snapshots = scan_batches(results_dir)
    from scripts.analyze import load

    rows = list(load(results_dir, unique=False))
    builder = PlanBuilder(
        out,
        results_dir,
        rows,
        snapshots,
        phase=phase,
        fresh_confirm=fresh_confirm,
        plan_id=getattr(module, "PLAN_ID", spec if isinstance(spec, str) else "plan"),
    )
    extras = module.build(builder)
    confirms = [s["id"] for s in builder.stages if s["kind"] == "confirm"]
    preregistration: dict[str, object] = {
        "created": datetime.now(UTC).isoformat(),
        "phase": phase,
        "code_version": builder.version,
        "results_dir": str(results_dir),
        "epochs": 10,
        "fidelity": "L1",
        "device": "cuda",
        "budget": extras["budget"],
        "preregistered_contrasts": extras["preregistered_contrasts"],
        "stages": builder.stages,
        "confirm_stages": confirms,
        "carried_confirm_stages": [c for c in builder.prior_confirms if c in confirms],
        "skipped_illegal": builder.skipped,
        "coverage": extras["coverage"],
        "defect_queue": extras["defect_queue"],
        "prior_phase_confirms": list(builder.prior_confirms),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "preregistration.json").write_text(
        json.dumps(preregistration, indent=2) + "\n", encoding="utf-8"
    )
    (out / "defect_queue.json").write_text(
        json.dumps({"suspects": extras["defect_queue"]}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"plan[{phase}]: {len(builder.stages)} stages ({len(confirms)} confirms), "
        f"{len(builder.skipped)} illegal skipped, version {builder.version[:12]}"
    )
    return preregistration


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a preregistration plan")
    parser.add_argument("--spec", required=True, help="module in scripts/plan_specs")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--phase", choices=("pass0", "pass1"), default="pass0")
    parser.add_argument("--fresh-confirm", default="", help="comma stage-id prefixes")
    args = parser.parse_args()
    prefixes = tuple(p for p in args.fresh_confirm.split(",") if p)
    build(
        args.spec,
        args.out,
        args.results_dir,
        phase=args.phase,
        fresh_confirm=prefixes,
    )


if __name__ == "__main__":
    main()
