#!/usr/bin/env python3
"""Supervisor-owned TODO168 Pass 1 campaign: one lock, one version, one log.

Consumes ``preregistration.json`` and frozen ``confirm_headers``; skips rows
already ``ok`` at the frozen version; runs ``run_loop(..., supervise=False)``
for whole-store coverage under the campaign's own supervisor lock.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from computronium.measure.batch import (
    current_code_version,
    scan_batches,
    stored_ok_keys,
)
from computronium.measure.loop import Supervisor, doctor_failures, run_loop
from computronium.measure.systems import ruler_for

if TYPE_CHECKING:
    from collections.abc import Mapping

LOG = logging.getLogger("todo168.campaign")


def _save(state: Mapping[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(state), indent=2) + "\n", encoding="utf-8")


def _argv(stage: Mapping[str, object], results_dir: Path) -> list[str]:
    cmd = [
        "uv",
        "run",
        "comp",
        "measure",
        "--task",
        str(stage["task"]),
        "--systems",
        str(stage["systems_file"]),
        "--epochs",
        str(stage["epochs"]),
        "--fidelity",
        str(stage["fidelity"]),
        "--device",
        str(stage["device"]),
        "--no-reference",
        "--batch",
        str(stage["batch"]),
        "--question",
        str(stage.get("hypothesis_id", stage["id"])),
        "--proposed-by",
        "todo168",
    ]
    if stage["kind"] == "confirm":
        lists = ";".join(
            ",".join(str(s) for s in one) for one in stage["confirm_seeds"] or []
        )
        cmd += [
            "--kind",
            "confirm",
            "--confirm-seeds",
            lists,
            "--margin",
            str(stage["margin"]),
        ]
    else:
        cmd += ["--seeds", str(max(int(s) for s in stage["seeds"]) + 1)]
    _ = results_dir
    return cmd


def _abort_version_drift(version: str) -> None:
    raise SystemExit(f"code version changed mid-campaign; frozen {version[:12]}")


def _count_rows(results_dir: Path) -> int:
    return sum(len(snap.results) for snap in scan_batches(results_dir))


def _ladder_best_step(results_dir: Path, plan: Mapping[str, object]) -> dict[str, str]:
    """Pick each F1 task's best step size from the ladder direction pilot."""
    from computronium.measure.claims import paired_stats
    from computronium.measure.systems import reference_system
    from scripts.todo168_analyze import _pairs, load

    rows = load(results_dir, version=str(plan["code_version"]))
    selected: dict[str, str] = {}
    for task in ("pubmed", "cora"):
        group = [
            r
            for r in rows
            if r["task"] == task and r["status"] == "ok" and r["score"] is not None
        ]
        ref = reference_system(task, device="cuda")
        metric, direction, _bar = ruler_for(task)
        _ = metric, direction
        best_step, best_effect = None, float("-inf")
        for step in (0.001, 0.00316, 0.01):
            from dataclasses import replace

            sf = replace(
                ref,
                update="schedule_free",
                params={**ref.params, "update.step_size": step},
            )
            eu = replace(ref, params={**ref.params, "update.step_size": step})
            stats = paired_stats(_pairs(group, sf.to_dict(), eu.to_dict()))
            effect = stats["effect"] or float("-inf")
            if effect > best_effect:
                best_effect, best_step = effect, step
        if best_step is not None:
            selected[task] = f"f1_best_{best_step}_{task}"
    return selected


def _stage_budget(stage: Mapping[str, object], results_dir: Path) -> float:
    """Watchdog: 2x the measured pilot cost for this task, capped."""
    from computronium.measure.batch import scan_batches

    task = str(stage["task"])
    times = [
        r.walltime_s
        for snap in scan_batches(results_dir)
        for r in snap.results
        if r.task == task and r.status == "ok" and r.walltime_s > 0
    ]
    pilot = sorted(times)[len(times) // 2] if times else 60.0
    return min(1800.0, max(300.0, 2.0 * pilot * 4.0))


def _select_candidates(
    state: dict[str, object],
    stages: list[dict[str, object]],
    results_dir: Path,
    plan: Mapping[str, object],
    state_path: Path,
) -> None:
    if state.get("selected"):
        return
    selected = _ladder_best_step(results_dir, plan)
    state["selected"] = selected
    _save(state, state_path)
    print(f"campaign: F1 best-point candidates {selected}", flush=True)
    wanted = [
        stage
        for stage in stages
        if stage.get("candidate") and stage["id"] in selected.values()
    ]
    stages.extend(wanted)


def run(plan_dir: Path, results_dir: Path, *, cap: int = 1550) -> int:
    plan = json.loads((plan_dir / "preregistration.json").read_text(encoding="utf-8"))
    version = str(plan["code_version"])
    state_path = plan_dir / "campaign_state.json"
    failures = doctor_failures(results_dir)
    if failures:
        raise SystemExit("doctor preflight refused: " + "; ".join(failures))
    supervisor = Supervisor(results_dir)
    with supervisor:
        if current_code_version() != version:
            msg = f"code version drifted from frozen {version[:12]}; refuse to launch"
            raise SystemExit(msg)
        state: dict[str, object] = {
            "started": datetime.now(UTC).isoformat(),
            "version": version,
            "status": "running",
            "completed": [],
            "selected": {},
            "spent": 0,
        }
        _save(state, state_path)
        ok_keys = stored_ok_keys(scan_batches(results_dir), version)
        start_rows = _count_rows(results_dir)
        stages = list(plan["stages"])
        try:
            for stage in stages:
                sid = str(stage["id"])
                if stage.get("candidate"):
                    continue
                if sid in state["completed"]:
                    continue
                if current_code_version() != version:
                    _abort_version_drift(version)
                argv = _argv(stage, results_dir)
                if not any(job_key not in ok_keys for job_key in _expected_keys(stage)):
                    print(f"campaign: {sid} already stored; skip", flush=True)
                    state["completed"].append(sid)  # type: ignore[union-attr]
                    _save(state, state_path)
                    if (
                        sid in {"f1_ladder_pubmed", "f1_ladder_cora"}
                        and "f1_ladder_cora" in state["completed"]
                    ):
                        _select_candidates(state, stages, results_dir, plan, state_path)
                    continue
                deadline = _stage_budget(stage, results_dir)
                print(
                    f"campaign: {sid} ({stage['task']}, deadline {deadline:.0f}s)",
                    flush=True,
                )
                code = supervisor.run_child(argv, deadline_s=deadline)
                print(f"campaign: {sid} exit {code}", flush=True)
                state["completed"].append(sid)  # type: ignore[union-attr]
                ok_keys = stored_ok_keys(scan_batches(results_dir), version)
                state["spent"] = _count_rows(results_dir) - start_rows
                _save(state, state_path)
                if state["spent"] > cap:
                    print(f"campaign: row cap {cap} reached; stop", flush=True)
                    break
                if (
                    sid in {"f1_ladder_pubmed", "f1_ladder_cora"}
                    and "f1_ladder_cora" in state["completed"]
                ):
                    _select_candidates(state, stages, results_dir, plan, state_path)
            if state["spent"] <= cap:
                print("campaign: whole-store coverage stage", flush=True)
                coverage = run_loop(
                    results_dir=results_dir,
                    budget_results=max(0, cap - int(state["spent"])),
                    workers=4,
                    device="cuda",
                    supervise=False,
                )
                state["coverage"] = {
                    "spent": coverage.spent,
                    "stopped": coverage.stopped,
                    "gate": coverage.gate,
                }
                state["status"] = (
                    "complete" if coverage.gate.get("passed") else "coverage_incomplete"
                )
            else:
                state["status"] = "cap_reached"
            state["finished"] = datetime.now(UTC).isoformat()
            state["spent"] = _count_rows(results_dir) - start_rows
            _save(state, state_path)
            print(
                f"campaign: {state['status']}; spent {state['spent']} rows", flush=True
            )
            return 0
        except Exception as exc:
            state["status"] = f"error: {exc}"
            state["finished"] = datetime.now(UTC).isoformat()
            _save(state, state_path)
            raise


def _expected_keys(stage: Mapping[str, object]) -> list[str]:
    from computronium.experiment.schema.coordinate import Coordinate, Schedule

    seeds = (
        [s for one in stage["confirm_seeds"] or [] for s in one]
        if stage["confirm_seeds"]
        else list(stage["seeds"])
    )
    return [
        Coordinate.from_dict(dict(s)).measurement_key(
            Schedule(
                fidelity=str(stage["fidelity"]),
                seed=int(seed),
                n_seeds=1,
                epochs=int(stage["epochs"]),
                batch_limit=0,
                budget_id="L1_measure",
                task_id=str(stage["task"]),
                batch_size=32,
                param_budget=50_000,
                device=str(stage["device"]),
            )
        )
        for s in stage["systems"]
        for seed in seeds
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="TODO168 Supervisor-owned campaign")
    parser.add_argument("--plan", type=Path, default=Path("results/plan/todo168"))
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--cap", type=int, default=1550)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run(args.plan, args.results_dir, cap=args.cap)


if __name__ == "__main__":
    main()
