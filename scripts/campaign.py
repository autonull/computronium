#!/usr/bin/env python3
"""Generic Supervisor-owned campaign: one lock, one version, one log.

Consumes ``preregistration.json`` and frozen ``confirm_headers``; skips rows
already ``ok`` at the frozen version; runs ``run_loop(..., supervise=False)``
for whole-store coverage under the campaign's own supervisor lock.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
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

if TYPE_CHECKING:
    from collections.abc import Mapping

LOG = logging.getLogger("campaign")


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
        str(stage["batch"])
        + (f"-cl{stage['continual_tasks']}" if stage.get("continual_tasks") else "")
        + os.environ.get("CAMPAIGN_BATCH_SUFFIX", ""),
        "--question",
        str(stage.get("hypothesis_id", stage["id"])),
        "--proposed-by",
        "campaign",
    ]
    if stage.get("continual_tasks"):
        cmd += ["--continual-tasks", str(stage["continual_tasks"])]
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


def _stage_budget(stage: Mapping[str, object], results_dir: Path) -> float:
    """Watchdog: 2x the measured pilot cost for the planned rows, capped."""
    task = str(stage["task"])
    times = [
        r.walltime_s
        for snap in scan_batches(results_dir)
        for r in snap.results
        if r.task == task and r.status == "ok" and r.walltime_s > 0
    ]
    pilot = sorted(times)[len(times) // 2] if times else 60.0
    planned = max(1, len(_expected_keys(stage)))
    return min(10800.0, max(300.0, 3.0 * pilot * planned))


def run(plan_dir: Path, results_dir: Path, *, cap: int = 550, jobs: int = 4) -> int:
    from concurrent.futures import ThreadPoolExecutor, as_completed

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
        prior = (
            json.loads(state_path.read_text(encoding="utf-8"))
            if state_path.is_file()
            else {}
        )
        completed = (
            list(prior["completed"])
            if prior.get("version") == version
            and isinstance(prior.get("completed"), list)
            else []
        )
        state: dict[str, object] = {
            "started": str(prior.get("started") or datetime.now(UTC).isoformat()),
            "version": version,
            "status": "running",
            "completed": completed,
            "spent": 0,
            "jobs": jobs,
        }
        _save(state, state_path)
        ok_keys = stored_ok_keys(scan_batches(results_dir), version)
        start_rows = _count_rows(results_dir)
        pending = [
            stage
            for stage in plan["stages"]
            if str(stage["id"]) not in completed
            and any(key not in ok_keys for key in _expected_keys(stage))
        ]
        for stage in plan["stages"]:
            sid = str(stage["id"])
            if sid not in completed and all(
                key in ok_keys for key in _expected_keys(stage)
            ):
                print(f"campaign: {sid} already stored; skip", flush=True)
                completed.append(sid)

        def _launch(stage: Mapping[str, object]) -> tuple[str, int]:
            if current_code_version() != version:
                _abort_version_drift(version)
            sid = str(stage["id"])
            argv = _argv(stage, results_dir)
            deadline = _stage_budget(stage, results_dir)
            print(
                f"campaign: {sid} ({stage['task']}, deadline {deadline:.0f}s)",
                flush=True,
            )
            return sid, supervisor.run_child(argv, deadline_s=deadline)

        try:
            with ThreadPoolExecutor(max_workers=jobs) as pool:
                futures = [pool.submit(_launch, stage) for stage in pending]
                for future in as_completed(futures):
                    sid, code = future.result()
                    print(f"campaign: {sid} exit {code}", flush=True)
                    completed.append(sid)
                    state["spent"] = _count_rows(results_dir) - start_rows
                    _save(state, state_path)
                    if state["spent"] > cap:
                        print(f"campaign: row cap {cap} reached; stop", flush=True)
                        break
                for pending_future in futures:
                    pending_future.cancel()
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
                continual_tasks=int(stage.get("continual_tasks") or 0),
            )
        )
        for s in stage["systems"]
        for seed in seeds
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Supervisor-owned campaign")
    parser.add_argument("--plan", type=Path, default=Path("results/plan/todo169"))
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--cap", type=int, default=550)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run(args.plan, args.results_dir, cap=args.cap, jobs=args.jobs)


if __name__ == "__main__":
    main()
