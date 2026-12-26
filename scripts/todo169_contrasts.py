#!/usr/bin/env python3
"""Evaluate TODO169 frozen confirm headers on paired fresh seeds.

Pairing respects the frozen schedule: a continual confirm (whose stage declares
``continual_tasks``) is compared only on rows carrying ``avg_forgetting``, so
single-task rows of the same coordinate never enter a forgetting contrast.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from computronium.measure.claims import paired_stats
from scripts.analyze import load

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


def _signed_diffs(
    rows: Sequence[Mapping[str, object]],
    treat: Mapping[str, object],
    ref: Mapping[str, object],
    metric: str,
    direction: str,
    seeds: Sequence[int],
) -> list[float]:
    def _by_seed(system: Mapping[str, object]) -> dict[int, float]:
        from computronium.experiment.schema.coordinate import Coordinate

        h = Coordinate.from_dict(dict(system)).cell_key()
        return {
            int(r["seed"]): float(r["metrics"][metric])  # type: ignore[index]
            for r in rows
            if r["system_hash"] == h
            and r["status"] == "ok"
            and metric in r["metrics"]
            and int(r["seed"]) in seeds
        }

    t, c = _by_seed(treat), _by_seed(ref)
    sign = 1.0 if direction == "maximize" else -1.0
    return [sign * (t[s] - c[s]) for s in sorted(set(t) & set(c))]


def evaluate(plan_dir: Path, results_dir: Path, *, version: str) -> dict[str, object]:
    plan = json.loads((plan_dir / "preregistration.json").read_text(encoding="utf-8"))
    stages = {s["id"]: s for s in plan["stages"]}
    rows = load(results_dir, version=version)
    out: dict[str, object] = {}
    for header_path in sorted((plan_dir / "confirm_headers").glob("*.json")):
        sid = header_path.stem
        header = json.loads(header_path.read_text(encoding="utf-8"))
        stage = stages[sid]
        task = str(stage["task"])
        block = header["confirm"]
        metric = str(block["metric"])
        direction = str(block["direction"])
        margin = float(block["margin"])
        continual = bool(stage.get("continual_tasks"))
        seeds = [int(s) for one in block["confirm_seeds"] for s in one]
        group = [
            r
            for r in rows
            if r["task"] == task and ("avg_forgetting" in r["metrics"]) == continual  # type: ignore[operator]
        ]
        systems = [x["system"] for x in block["systems"]]
        ref = systems[-1]
        arms: dict[str, object] = {}
        for system in systems[:-1]:
            label = (
                f"{system.get('plasticity')}/{system.get('update')}/"
                f"{system.get('params', {}).get('update.si_lambda', 'default')}"
            )
            if continual:
                metrics_rulers = (
                    ("avg_forgetting", "minimize"),
                    ("mean_final_acc", "maximize"),
                )
            else:
                metrics_rulers = ((metric, direction),)
            per_ruler: dict[str, object] = {}
            for m, d in metrics_rulers:
                diffs = _signed_diffs(group, system, ref, m, d, seeds)
                stats = paired_stats(diffs)
                effect = stats["effect"]
                mde = stats["mde"]
                powered = mde is not None and mde <= margin
                clears = effect is not None and effect > margin and powered
                per_ruler[m] = {
                    "n": stats["n"],
                    "effect": effect,
                    "lo": stats["lo"],
                    "hi": stats["hi"],
                    "mde": mde,
                    "powered": powered,
                    "clears_margin": clears,
                }
            verdict = (
                "PASS"
                if all(bool(v["clears_margin"]) for v in per_ruler.values())
                else "POWERED-NEGATIVE"
                if all(bool(v["powered"]) for v in per_ruler.values())
                else "UNATTRIBUTED"
            )
            arms[label] = {"rulers": per_ruler, "verdict": verdict}
        out[sid] = {
            "task": task,
            "continual": continual,
            "margin": margin,
            "n_seeds": len(seeds),
            "arms": arms,
            "stage_note": stage.get("note"),
        }
    return {"version": version, "contrasts": out}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=Path("results/plan/todo169"))
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--version", required=True)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    payload = evaluate(args.plan, args.results_dir, version=args.version)
    text = json.dumps(payload, indent=2, default=str)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(
        "\n".join(
            f"{sid}: "
            + "; ".join(
                f"{label}={arm['verdict']}" for label, arm in entry["arms"].items()
            )
            for sid, entry in payload["contrasts"].items()  # type: ignore[union-attr]
        )
    )


if __name__ == "__main__":
    main()
