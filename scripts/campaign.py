#!/usr/bin/env python3
"""Generic Supervisor-owned campaign: one lock, one version, one log.

Consumes ``preregistration.json`` and frozen ``confirm_headers``; skips rows
already ``ok`` at the frozen version; evaluates declarative ``requires`` gates
on stages (pilot effect / measured pilot cost) before launching gated stages,
and runs ``run_loop(..., supervise=False)`` for whole-store coverage under the
campaign's own supervisor lock.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import statistics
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
from computronium.measure.claims import paired_stats
from computronium.measure.loop import Supervisor, doctor_failures, run_loop
from computronium.measure.systems import ruler_for
from scripts.analyze import load
from scripts.contrasts import _signed_diffs

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

LOG = logging.getLogger("campaign")


def _save(state: Mapping[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(state), indent=2) + "\n", encoding="utf-8")


def _argv(stage: Mapping[str, object], results_dir: Path) -> list[str]:
    _ = results_dir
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
    if stage.get("timeout_s"):
        cmd += ["--timeout-s", str(stage["timeout_s"])]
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
    return cmd


def _abort_version_drift(version: str) -> None:
    raise SystemExit(f"code version changed mid-campaign; frozen {version[:12]}")


def _count_rows(results_dir: Path) -> int:
    return sum(len(snap.results) for snap in scan_batches(results_dir))


def _pilot_cost(
    task: str, results_dir: Path, *, version: str | None = None
) -> float | None:
    """Median measured walltime of an ok row for ``task`` at the given version."""
    times = [
        r.walltime_s
        for snap in scan_batches(results_dir)
        for r in snap.results
        if r.task == task
        and r.status == "ok"
        and r.walltime_s > 0
        and (version is None or r.version == version)
    ]
    return statistics.median(times) if times else None


def _pilot_walltime(
    pilot: Mapping[str, object], results_dir: Path, *, version: str
) -> float | None:
    """Measured walltime of a one-row walltime pilot stage at ``version``."""
    from computronium.experiment.schema.coordinate import Coordinate

    hashes = {Coordinate.from_dict(dict(s)).cell_key() for s in pilot["systems"]}
    seeds = {int(s) for s in pilot["seeds"]}
    times = [
        r.walltime_s
        for snap in scan_batches(results_dir)
        for r in snap.results
        if r.version == version
        and r.task == pilot["task"]
        and r.system_hash in hashes
        and r.seed in seeds
        and r.status == "ok"
        and r.walltime_s > 0
    ]
    return max(times) if times else None


def _measured_pilot(
    stage: Mapping[str, object],
    results_dir: Path,
    *,
    plan: Mapping[str, object],
    version: str,
) -> float | None:
    """Walltime of a declared walltime pilot, else the task's median row cost."""
    pilot_id = dict(stage.get("requires") or {}).get("pilot_walltime")
    if pilot_id:
        pilot = next((s for s in plan["stages"] if s["id"] == pilot_id), None)
        if pilot is not None:
            cost = _pilot_walltime(pilot, results_dir, version=version)
            if cost is not None:
                return cost
    return _pilot_cost(str(stage["task"]), results_dir, version=version)


def _stage_budget(
    stage: Mapping[str, object],
    results_dir: Path,
    *,
    plan: Mapping[str, object],
    version: str,
) -> float:
    """Watchdog: 2x measured pilot cost for the planned rows, capped."""
    pilot = (
        _measured_pilot(stage, results_dir, plan=plan, version=version)
        or _pilot_cost(str(stage["task"]), results_dir)
        or 60.0
    )
    planned = max(1, len(_expected_keys(stage)))
    return min(10800.0, max(300.0, 2.0 * pilot * planned))


def _pilot_effect(
    pilot: Mapping[str, object],
    requires: Mapping[str, object],
    rows: Sequence[Mapping[str, object]],
) -> float | None:
    """Signed effect of the pilot's first system against its reference."""
    task = str(pilot["task"])
    metric = str(requires.get("metric") or ruler_for(task)[0])
    direction = str(requires.get("direction") or ruler_for(task)[1])
    systems = pilot["systems"]
    treat, ref = systems[0], systems[-1]
    group = [
        dict(r)
        for r in rows
        if r["task"] == task
        and r["epochs"] == int(pilot["epochs"])
        and ("avg_forgetting" in r["metrics"]) == bool(pilot.get("continual_tasks"))
    ]
    seeds = sorted({int(r["seed"]) for r in group})
    diffs = _signed_diffs(group, treat, ref, metric, direction, seeds)
    stats = paired_stats(diffs)
    effect = stats["effect"]
    return None if effect is None else float(effect)


def _gate_passes(
    stage: Mapping[str, object],
    plan: Mapping[str, object],
    results_dir: Path,
    *,
    version: str,
) -> tuple[bool, str]:
    """Evaluate a stage's declarative ``requires`` predicate on stored rows."""
    requires = stage.get("requires")
    if not requires:
        return True, "ungated"
    req = dict(requires)  # type: ignore[arg-type]
    rows = list(load(results_dir, version=version))
    if "pilot" in req:
        pilot = next(
            (s for s in plan["stages"] if s["id"] == req["pilot"]),  # type: ignore[union-attr]
            None,
        )
        if pilot is None:
            return False, f"unknown pilot {req['pilot']}"
        effect = _pilot_effect(pilot, req, rows)
        minimum = float(req.get("min_effect", 0.0))  # type: ignore[arg-type]
        if effect is None:
            return False, f"pilot {req['pilot']} has no paired rows"
        if effect < minimum:
            return False, f"pilot effect {effect:.5f} < {minimum:.5f}"
    if "max_pilot_s" in req:
        cost = _measured_pilot(stage, results_dir, plan=plan, version=version)
        cap = float(req["max_pilot_s"])  # type: ignore[arg-type]
        if cost is None or cost > cap:
            shown = "none" if cost is None else f"{cost:.1f}s"
            return False, f"pilot cost {shown} > {cap:.1f}s"
    return True, "gate passed"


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
        skipped = (
            list(prior["skipped"])
            if prior.get("version") == version
            and isinstance(prior.get("skipped"), list)
            else []
        )
        state: dict[str, object] = {
            "started": str(prior.get("started") or datetime.now(UTC).isoformat()),
            "version": version,
            "status": "running",
            "completed": completed,
            "skipped": skipped,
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
            prepared = dict(stage)
            pilot = _measured_pilot(
                prepared, results_dir, plan=plan, version=version
            ) or _pilot_cost(str(stage["task"]), results_dir)
            if pilot is not None:
                prepared["timeout_s"] = round(
                    max(60.0, 2.0 * pilot * (float(stage.get("timeout_factor", 1.0)))),
                    1,
                )
            argv = _argv(prepared, results_dir)
            deadline = _stage_budget(prepared, results_dir, plan=plan, version=version)
            print(
                f"campaign: {sid} ({stage['task']}, deadline {deadline:.0f}s, "
                f"timeout {prepared.get('timeout_s', 'default')}s)",
                flush=True,
            )
            return sid, supervisor.run_child(argv, deadline_s=deadline)

        def _wave(stages: Sequence[Mapping[str, object]]) -> None:
            if not stages:
                return
            with ThreadPoolExecutor(max_workers=jobs) as pool:
                futures = [pool.submit(_launch, stage) for stage in stages]
                for future in as_completed(futures):
                    sid, code = future.result()
                    print(f"campaign: {sid} exit {code}", flush=True)
                    completed.append(sid)
                    state["spent"] = _count_rows(results_dir) - start_rows
                    _save(state, state_path)
                for pending_future in futures:
                    pending_future.cancel()

        try:
            ungated = [s for s in pending if not s.get("requires")]
            gated = [s for s in pending if s.get("requires")]
            _wave(ungated)
            while gated:
                ready: list[Mapping[str, object]] = []
                remaining: list[Mapping[str, object]] = []
                for stage in gated:
                    pilot = stage.get("requires", {}).get("pilot")  # type: ignore[union-attr]
                    if pilot is not None and pilot not in completed:
                        remaining.append(stage)
                        continue
                    passed, detail = _gate_passes(
                        stage, plan, results_dir, version=version
                    )
                    if passed:
                        ready.append(stage)
                    else:
                        sid = str(stage["id"])
                        print(f"campaign: {sid} pilot-gate skip ({detail})", flush=True)
                        skipped.append({
                            "id": sid,
                            "reason": "pilot-gate skip",
                            "detail": detail,
                        })
                        completed.append(sid)
                        _save(state, state_path)
                if not ready:
                    if remaining:
                        for stage in remaining:
                            sid = str(stage["id"])
                            skipped.append({
                                "id": sid,
                                "reason": "pilot-gate skip",
                                "detail": "pilot stage did not complete",
                            })
                            completed.append(sid)
                    break
                gated = remaining
                _wave(ready)
            if int(state["spent"]) <= cap:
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
