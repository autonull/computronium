#!/usr/bin/env python3
"""Pre-seed audit of bars, majority baselines, ruler resolution and headroom.

The stratified held-out split of each graph-classification dataset is the single
source of truth for its majority baseline and measurement resolution
(1/n_val). A bar at or below majority, a saturated reference ruler, or a
confirm margin below one resolvable unit is refused before any seed runs.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from computronium.measure.batch import current_code_version
from computronium.measure.claims import margin_for
from computronium.measure.systems import reference_system, ruler_for
from scripts.analyze import _pairs, load

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

CEILING = 0.95


def heldout_stats(task: str) -> dict[str, object]:
    """Majority baseline and resolution of the stratified held-out split."""
    import torch
    from torch_geometric.datasets import TUDataset

    from computronium.domains.factory import (
        GRAPH_CLASSIFICATION_DATASETS,
        _stratified_split,
    )

    if task not in GRAPH_CLASSIFICATION_DATASETS:
        msg = f"{task} has no registered graph-classification split"
        raise KeyError(msg)
    dataset = TUDataset(
        root="/tmp/opencode/tu", name=GRAPH_CLASSIFICATION_DATASETS[task]
    )
    labels = torch.tensor([g.y.item() for g in dataset])
    _, val = _stratified_split(labels)
    counts = torch.bincount(labels[val])
    n_val = int(val.numel())
    majority = int(counts.max().item())
    return {
        "dataset": GRAPH_CLASSIFICATION_DATASETS[task],
        "n_val": n_val,
        "majority_count": majority,
        "majority": majority / n_val,
        "resolution": 1 / n_val,
    }


def n_max_for(
    rows: Sequence[Mapping[str, object]],
    task: str,
    treat: Mapping[str, object],
    ref: Mapping[str, object],
    margin: float,
    *,
    cap: int = 50,
) -> dict[str, object]:
    """Preregistered n_max = clamp(ceil(7.85*(s/m)^2), 5, cap)."""
    diffs = _pairs([dict(r) for r in rows if r["task"] == task], treat, ref)
    sd = statistics.stdev(diffs) if len(diffs) > 1 else 0.01
    n_max = max(5, min(cap, math.ceil(7.85 * (sd / margin) ** 2)))
    return {
        "n_max": n_max,
        "per_list": max(3, math.ceil(n_max / 2)),
        "sd": sd,
        "pairs": len(diffs),
    }


def audit(plan_dir: Path, results_dir: Path) -> dict[str, object]:
    """Audit every graph bar, confirm margin and task ruler in the plan."""
    plan = json.loads((plan_dir / "preregistration.json").read_text(encoding="utf-8"))
    rows = list(load(results_dir, unique=False))
    splits = {
        task: heldout_stats(task) for task in ("graph_classification", "proteins")
    }
    refusals: list[str] = []

    graph_bars: dict[str, object] = {}
    for task, split in splits.items():
        metric, direction, bar = ruler_for(task)
        bar = float(bar or 0.0)
        majority = float(split["majority"])
        resolution = float(split["resolution"])
        above = bar > majority
        gap = bar - majority
        ref = reference_system(task, device="cuda")
        ref_values = [
            float(r["metrics"][metric])
            for r in rows
            if r["task"] == task
            and r["system_hash"] == ref.cell_key()
            and r["status"] == "ok"
            and metric in r["metrics"]
        ]
        ref_score = statistics.median(ref_values) if ref_values else None
        ceiling_ok = bar <= CEILING
        if not above:
            refusals.append(f"{task}: pass_bar {bar} <= majority {majority:.6f}")
        if not ceiling_ok:
            refusals.append(f"{task}: pass_bar {bar} > ceiling {CEILING}")
        graph_bars[task] = {
            "metric": metric,
            "direction": direction,
            "bar": bar,
            "majority": round(majority, 6),
            "resolution": round(resolution, 6),
            "n_val": split["n_val"],
            "majority_count": split["majority_count"],
            "gap_above_majority": round(gap, 6),
            "gap_in_graphs": round(gap * int(split["n_val"]), 3),
            "reference_score": ref_score,
            "reference_in_band": ref_score is not None and bar <= ref_score <= CEILING,
            "bar_above_majority": above,
            "ceiling_ok": ceiling_ok,
        }

    confirm_margins: dict[str, object] = {}
    for stage in plan["stages"]:
        if stage["kind"] != "confirm" or stage.get("margin") is None:
            continue
        task = str(stage["task"])
        margin = float(stage["margin"])  # type: ignore[arg-type]
        split = splits.get(task)
        resolution = float(split["resolution"]) if split else 1.0 / max(1, 100)
        minimum = max(margin_for(task), resolution) if split else margin_for(task)
        passed = margin >= minimum
        if not passed:
            refusals.append(
                f"{stage['id']}: margin {margin:.6f} < minimum {minimum:.6f}"
            )
        systems = stage["systems"]
        treat, ref = systems[0], systems[-1]
        confirm_margins[str(stage["id"])] = {
            "task": task,
            "margin": margin,
            "min_margin": round(minimum, 6),
            "resolution": round(resolution, 6),
            "passed": passed,
            "n_max": n_max_for(rows, task, treat, ref, margin),
        }

    from computronium.experiment.registry.task_registry import get_task_registry

    known = set(get_task_registry().task_ids())
    headroom: dict[str, object] = {}
    for task in sorted(
        ({str(s["task"]) for s in plan["stages"]} | set(splits)) & known
    ):
        metric, direction, bar = ruler_for(task)
        if not metric:
            continue
        bar = float(bar or 0.0)
        vals = [
            float(r["metrics"][metric])
            for r in rows
            if r["task"] == task and r["status"] == "ok" and metric in r["metrics"]
        ]
        if not vals:
            continue
        best = max(vals) if direction == "maximize" else min(vals)
        median = statistics.median(vals)
        span = max(vals) - min(vals)
        has_headroom = (best > bar) if direction == "maximize" else (best < bar)
        saturated = span <= max(1e-9, abs(bar) * 1e-4)
        if saturated and task in splits:
            refusals.append(f"{task}: saturated ruler (span {span})")
        headroom[task] = {
            "metric": metric,
            "direction": direction,
            "bar": bar,
            "best": round(best, 6),
            "median": round(median, 6),
            "span": round(span, 6),
            "has_headroom": has_headroom,
            "saturated": saturated,
        }

    payload = {
        "created": datetime.now(UTC).isoformat(),
        "version": current_code_version(),
        "plan_version": plan.get("code_version"),
        "ceiling": CEILING,
        "graph_bars": graph_bars,
        "confirm_margins": confirm_margins,
        "headroom": headroom,
        "refusals": refusals,
        "passed": not refusals,
    }
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    payload = audit(args.plan, args.results_dir)
    out = args.out or args.plan / "preflight.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"preflight: {'PASS' if payload['passed'] else 'REFUSED'}; "
        f"{len(payload['refusals'])} refusals; {out}"
    )
    for refusal in payload["refusals"]:  # type: ignore[union-attr]
        print(f"  - {refusal}")
    if not payload["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
