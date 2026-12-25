#!/usr/bin/env python3
"""Generate the TODO168 preregistration, frozen confirm specs and system boxes.

Single source of truth for Pass 1: every box comes from ``reference_system``,
``arm``, ``coordinate_for`` and ``refusal_for``; every confirm seed list is
fresh against ``results/exp`` and disjoint between the two lists.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.measure.batch import current_code_version, scan_batches
from computronium.measure.claims import margin_for
from computronium.measure.systems import (
    arm,
    coordinate_for,
    reference_system,
    refusal_for,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from computronium.experiment.schema.coordinate import Coordinate

F1_TASKS = ("pubmed", "cora", "citeseer")
F1_STEP_POINTS = (0.001, 0.00316, 0.01)
PARAM_TASKS = ("wine", "digits", "pubmed")
PARAM_KNOBS: tuple[tuple[str, str, str | None, float, float], ...] = (
    ("update.step_size", "update", None, 1e-4, 0.1),
    ("geometry.hidden_dim", "geometry", None, 8.0, 512.0),
    ("geometry.num_layers", "geometry", None, 1.0, 8.0),
    ("dynamics.convergence_threshold", "dynamics", "lazy", 1e-6, 1e-2),
    ("substrate.noise_level", "substrate", "noisy", 0.0, 0.5),
    ("update.ewc_lambda", "update", "elastic_consolidation", 10.0, 10000.0),
)
TIER_D: tuple[tuple[str, str, str, float | None], ...] = (
    ("D1", "adafactor", "update", None),
    ("D2", "pepita", "credit", 1.35),
    ("D3", "muon", "update", None),
    ("D3", "ortho_adam", "update", None),
)
TIER_D_TASKS: dict[tuple[str, str], tuple[str, ...]] = {
    ("D1", "adafactor"): ("digits", "breast_cancer"),
    ("D2", "pepita"): ("char_ngram",),
    ("D3", "muon"): ("usps",),
    ("D3", "ortho_adam"): ("spiking_mnist",),
}
DEFECT_SEED: tuple[dict[str, object], ...] = (
    {
        "id": "SEC-01",
        "task": "graph_classification",
        "system": None,
        "symptom": "whole-store coverage_entries crashes on a graph task",
        "named_mechanism": "torch.jit.script removed in torch 2.15 on torch_geometric import path",
        "failing_test_path": "tests/integration/test_todo168_sec01.py",
        "fix_plan": "guard/lazy-import the torch_geometric path in coverage enumeration",
        "verification_criterion": "all 36 tasks enumerate in coverage_entries",
    },
    {
        "id": "SEC-02",
        "task": "permuted_mnist",
        "system": "update=synaptic_intelligence",
        "symptom": "non-finite SI loss at small parameter delta (2/2 seeds)",
        "named_mechanism": "Omega = W/(delta^2 + eps) with fixed eps=1e-3 explodes when delta ~ 0",
        "failing_test_path": "tests/integration/test_si_importance_bounded_at_small_delta.py",
        "fix_plan": "adaptive damping eps + rho*mean(delta^2) or clamped Omega",
        "verification_criterion": "loss finite; affected cell moves at the new version",
    },
    {
        "id": "SEC-03",
        "task": "graph_classification",
        "system": "every_option_systems(graph_classification)",
        "symptom": "no legal cell clears the task pass bar",
        "named_mechanism": "unattributed until rung 0-2: label channel / pseudo-grad norm / shape / bar",
        "failing_test_path": "tests/integration/test_todo168_sec03.py",
        "fix_plan": "rung 0 wired check + comp fix; park as capability gap if clean",
        "verification_criterion": "rung 0-2 clean and either cell moves or gap named with cost",
    },
    {
        "id": "SEC-04",
        "task": "multiple",
        "system": "tile,energy_minimization,ntm,forward_tangent,local_goodness,random_projections",
        "symptom": "low primitives with ~0 positive tasks",
        "named_mechanism": "unattributed until triage: dispatch, shape, label-channel or knob defect",
        "failing_test_path": "tests/integration/test_todo168_sec04.py",
        "fix_plan": "rung 0 wired check -> rung 1 -> rung 2 3-point ladder + confirmation seed",
        "verification_criterion": "classified defect with failing test or coordinate result with box",
    },
    {
        "id": "SEC-05",
        "task": "multiple",
        "system": "status={timeout,error,crash}",
        "symptom": "36 timeout + 30 error + 4 crash rows in the starting store",
        "named_mechanism": "instrument kill or runtime defect, named per status.cause census",
        "failing_test_path": "tests/integration/test_todo168_sec05.py",
        "fix_plan": "census by axis value and task; retry once at current version",
        "verification_criterion": "every live failure retried under current code or named with cause",
    },
    {
        "id": "SEC-06",
        "task": "multiple",
        "system": "plasticity.rule_state,plasticity.substrate_coupled",
        "symptom": "declared plasticity capabilities unavailable",
        "named_mechanism": "missing capability (declared feature absent)",
        "failing_test_path": "tests/integration/test_todo168_sec06.py",
        "fix_plan": "park as capability gap with cost and unlocked task family",
        "verification_criterion": "gap recorded with cost and task family",
    },
    {
        "id": "SEC-07",
        "task": "split_mnist,permuted_mnist",
        "system": "LwF,replay",
        "symptom": "LwF/replay absent from the 6-axis continual path",
        "named_mechanism": "trainer-level distillation loss and replay buffer hooks missing",
        "failing_test_path": "tests/integration/test_todo168_sec07.py",
        "fix_plan": "declared capability flags + LwFLoss/ReplayBuffer hooks + wiring/export locks",
        "verification_criterion": "hooks live, declared flags, locks green, continual compare decided",
    },
    {
        "id": "SEC-08",
        "task": "spiral",
        "system": "credit=noisy",
        "symptom": "+0.131 effect was seed 0 repeated 8 times",
        "named_mechanism": "pseudo-replication in row-level mining",
        "failing_test_path": "tests/integration/test_todo168_dedup.py",
        "fix_plan": "unique (task,version,epochs,fidelity,seed,system_hash) design points",
        "verification_criterion": "deduplicated n=1 on noisy/spiral",
    },
)


def _as_dict(system: Coordinate) -> dict[str, object]:
    return dict(system.to_dict())


def _legal(system: Coordinate, task: str) -> Coordinate | None:
    return None if refusal_for(system, task, device="cuda") is not None else system


def _log_points(lo: float, hi: float, default: float, count: int = 5) -> list[float]:
    low, high = max(lo, default / 10), min(hi, default * 10)
    if low <= 0:
        low = max(lo, default / 5)
        return [round(low + (high - low) * i / (count - 1), 6) for i in range(count)]
    return [
        round(
            math.exp(
                math.log(low) + (math.log(high) - math.log(low)) * i / (count - 1)
            ),
            6,
        )
        for i in range(count)
    ]


def _default_of(key: str, system: Coordinate) -> float:
    return float(system.params.get(key, 0.01))


class _SeedAllocator:
    """Frozen fresh seed lists for every confirm pair, in plan order."""

    def __init__(self, snapshots: Sequence[object]) -> None:
        self._used: dict[tuple[str, str], set[int]] = {}
        for snap in snapshots:
            for row in snap.results:  # type: ignore[attr-defined]
                self._used.setdefault((row.task, row.system_hash), set()).add(row.seed)

    def allocate(
        self, task: str, hashes: Sequence[str], per_list: int = 5
    ) -> list[list[int]]:
        taken = set().union(*(self._used.get((task, h), set()) for h in hashes))
        start = max(taken) + 1 if taken else 0
        lists = [
            list(range(start, start + per_list)),
            list(range(start + per_list, start + 2 * per_list)),
        ]
        for h in hashes:
            self._used.setdefault((task, h), set()).update(lists[0] + lists[1])
        return lists


def _stage(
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
) -> dict[str, object]:
    return {
        "id": stage_id,
        "task": task,
        "kind": kind,
        "systems": [_as_dict(s) for s in systems],
        "seeds": list(seeds),
        "confirm_seeds": [list(one) for one in confirm_seeds]
        if confirm_seeds
        else None,
        "margin": margin,
        "hypothesis_id": hypothesis or stage_id,
        "note": note,
        "epochs": 10,
        "fidelity": "L1",
        "device": "cuda",
        "batch": f"todo168-{stage_id}",
    }


def _system_file(out: Path, stage: Mapping[str, object]) -> Path:
    path = out / "systems" / f"{stage['id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"systems": stage["systems"], "task": stage["task"]}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    return path


def build(out: Path, results_dir: Path) -> dict[str, object]:
    snapshots = scan_batches(results_dir)
    allocator = _SeedAllocator(snapshots)
    stages: list[dict[str, object]] = []
    confirms: list[dict[str, object]] = []
    skipped: list[dict[str, object]] = []
    version = current_code_version()

    def _add(
        stage_id: str,
        task: str,
        systems: Sequence[Coordinate],
        **kwargs: object,
    ) -> None:
        legal = [s for s in systems if _legal(s, task) is not None]
        for s in systems:
            if _legal(s, task) is None:
                skipped.append({"stage": stage_id, "task": task, "system": _as_dict(s)})
        if not legal:
            return
        stage = _stage(stage_id, task, legal, **kwargs)  # type: ignore[arg-type]
        stage["systems_file"] = str(_system_file(out, stage))
        stages.append(stage)
        if stage["kind"] == "confirm":
            confirms.append(stage)

    # 1. F1 matched LR ladder: direction pilot and first parameter-sensitivity map.
    for task in ("pubmed", "cora"):
        ref = reference_system(task, device="cuda")
        ladder: list[Coordinate] = [ref]
        for step in F1_STEP_POINTS:
            for update in ("euclidean", "schedule_free"):
                cand = arm(ref, "update", update)
                cand = replace(cand, params={**cand.params, "update.step_size": step})
                ladder.append(cand)
        _add(
            f"f1_ladder_{task}",
            task,
            ladder,
            seeds=(0, 1),
            hypothesis="F1-pilot",
            note="3x2 step_size x update ladder, 2 paired seeds",
        )

    # 2. F1 frozen confirms: matched step size, plus all 3 best-point candidates.
    for task in (*F1_TASKS, "char_ngram"):
        ref = reference_system(task, device="cuda")
        sf = replace(
            arm(ref, "update", "schedule_free"),
            params={**ref.params, "update.step_size": ref.params["update.step_size"]},
        )
        margin = 1.35 if task == "char_ngram" else margin_for(task)
        seeds = allocator.allocate(task, [sf.cell_key(), ref.cell_key()])
        label = (
            "f1_reversal"
            if task == "char_ngram"
            else ("f1_generalization" if task == "citeseer" else "f1_matched")
        )
        _add(
            f"{label}_{task}",
            task,
            [sf, ref],
            kind="confirm",
            confirm_seeds=seeds,
            margin=margin,
            hypothesis=f"F1-{label}-{task}",
            note="schedule_free vs euclidean, matched step_size, 10 paired seeds",
        )

    for task in ("pubmed", "cora"):
        ref = reference_system(task, device="cuda")
        for step in F1_STEP_POINTS:
            sf = replace(
                arm(ref, "update", "schedule_free"),
                params={**ref.params, "update.step_size": step},
            )
            eu = replace(ref, params={**ref.params, "update.step_size": step})
            _add(
                f"f1_best_{step}_{task}",
                task,
                [sf, eu],
                kind="explore",
                seeds=tuple(range(10)),
                hypothesis=f"F1-best-{step}-{task}",
                note="frozen best-point candidate; campaign selects by ladder direction",
            )
            stages[-1]["candidate"] = True

    # 3. Credit gate: forward_tangent control on the same graph box (10 paired seeds).
    for task in ("pubmed", "cora"):
        ref = reference_system(task, device="cuda")
        eu_ft = arm(ref, "credit", "forward_tangent")
        sf_ft = replace(
            arm(eu_ft, "update", "schedule_free"),
            params={
                **eu_ft.params,
                "update.step_size": eu_ft.params["update.step_size"],
            },
        )
        seeds = [list(range(5)), list(range(5, 10))]
        _add(
            f"f1_credit_{task}",
            task,
            [ref, eu_ft, sf_ft],
            seeds=seeds[0] + seeds[1],
            hypothesis=f"F1-credit-{task}",
            note="credit gate: forward_tangent abolishes the schedule_free gain",
        )

    # 4. Six parameter ladders, 5 log-spaced points x 2 paired seeds x 3 tasks.
    for key, axis, value, lo, hi in PARAM_KNOBS:
        for task in (
            ("split_mnist", "permuted_mnist")
            if key == "update.ewc_lambda"
            else PARAM_TASKS
        ):
            ref = reference_system(task, device="cuda")
            base = arm(ref, axis, value) if value is not None else ref
            default = _default_of(key, base)
            points = _log_points(lo, hi, default)
            systems = [base]
            for point in points:
                cand = replace(base, params={**base.params, key: point})
                if all(cand.cell_key() != s.cell_key() for s in systems):
                    systems.append(cand)
            _add(
                f"param_{key.replace('.', '_')}_{task}",
                task,
                systems,
                seeds=(0, 1),
                hypothesis=f"PARAM-{key}-{task}",
                note=f"5-point robustness ladder on {key}; base {axis}={value}",
            )

    # 5. Two 2-D interaction maps, 3x3 x 2 paired seeds.
    for name, task, axes_points, base_axes in (
        (
            "step_size_x_hidden_dim",
            "pubmed",
            (
                ("update.step_size", (0.001, 0.00316, 0.01)),
                ("geometry.hidden_dim", (32.0, 64.0, 128.0)),
            ),
            {},
        ),
        (
            "noise_level_x_step_size",
            "wine",
            (
                ("substrate.noise_level", (0.0, 0.1, 0.3)),
                ("update.step_size", (0.001, 0.01, 0.05)),
            ),
            {"substrate": "noisy"},
        ),
    ):
        ref = reference_system(task, device="cuda")
        base = coordinate_for({**ref.to_dict(), **base_axes}, task, device="cuda")
        systems = [base]
        (k1, p1), (k2, p2) = axes_points
        for v1 in p1:
            for v2 in p2:
                cand = replace(base, params={**base.params, k1: v1, k2: v2})
                if all(cand.cell_key() != s.cell_key() for s in systems):
                    systems.append(cand)
        _add(
            f"map_{name}_{task}",
            task,
            systems,
            seeds=(0, 1),
            hypothesis=f"MAP-{name}",
            note=f"2-D interaction map on {task}",
        )

    # 6. Tier D frozen confirms (fresh disjoint seeds, n_max = 5 per list).
    for lead, value, axis_name, custom_margin in TIER_D:
        for task in TIER_D_TASKS[lead, value]:
            ref = reference_system(task, device="cuda")
            treat = arm(ref, axis_name, value)
            seeds = allocator.allocate(task, [treat.cell_key(), ref.cell_key()])
            margin = custom_margin or margin_for(task)
            _add(
                f"tierd_{lead}_{value}_{task}",
                task,
                [treat, ref],
                kind="confirm",
                confirm_seeds=seeds,
                margin=margin,
                hypothesis=f"{lead}-{value}-{task}",
                note="Tier D confirm, 5+5 fresh paired seeds",
            )

    preregistration: dict[str, object] = {
        "created": datetime.now(UTC).isoformat(),
        "code_version": version,
        "results_dir": str(results_dir),
        "epochs": 10,
        "fidelity": "L1",
        "device": "cuda",
        "f1_clauses": {
            "mean": "schedule_free + gradient beats euclidean + gradient beyond margin_for(task) at matched step size",
            "variance": "log(sd_euclidean / sd_schedule_free) > 0 with bootstrap 95% CI excluding 0 on >=10 distinct paired seeds",
            "credit": "replacing gradient with forward_tangent abolishes both clauses on the same task and box",
            "task_family": "clause 1 reverses on char_ngram (val_ppl, margin 1.35) and generalizes to citeseer",
        },
        "seed_budget_rule": "seeds per arm to clear the frozen margin at 95% confidence",
        "robustness_band_rule": "contiguous log-spaced values within 1 practical margin of the best cell",
        "stages": stages,
        "confirm_stages": [c["id"] for c in confirms],
        "candidate_confirm_stages": [s["id"] for s in stages if s.get("candidate")],
        "skipped_illegal": skipped,
        "coverage": {"gate": "coverage", "results_budget": 5000, "workers": 1},
        "defect_queue": list(DEFECT_SEED),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "preregistration.json").write_text(
        json.dumps(preregistration, indent=2) + "\n", encoding="utf-8"
    )
    (out / "defect_queue.json").write_text(
        json.dumps({"suspects": list(DEFECT_SEED)}, indent=2) + "\n", encoding="utf-8"
    )
    cell_plan = {
        "cells": [
            {"task": s["task"], "system": sys, "kind": s["kind"]}
            for s in stages
            if s["kind"] == "confirm"
            for sys in s["systems"]
        ]
    }
    (out / "cell_plan.json").write_text(
        json.dumps(cell_plan, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"plan: {len(stages)} stages ({len(confirms)} frozen confirm specs), "
        f"{len(skipped)} illegal boxes skipped, version {version[:12]}"
    )
    return preregistration


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the TODO168 plan")
    parser.add_argument("--out", type=Path, default=Path("results/plan/todo168"))
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    args = parser.parse_args()
    build(args.out, args.results_dir)


if __name__ == "__main__":
    main()
