#!/usr/bin/env python3
"""Analyze the TODO168 experiment store over unique design points.

Every inference command deduplicates raw rows on
``(task, version, epochs, fidelity, seed, system_hash)`` first: repeated
seeds are pseudo-replication, never independent evidence.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from computronium.measure.batch import scan_batches
from computronium.measure.claims import margin_for, paired_stats
from computronium.measure.systems import ruler_for

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from computronium.measure.batch import BatchSnapshot


DESIGN_FIELDS = ("task", "version", "epochs", "fidelity", "seed", "system_hash")


def load(
    results_dir: Path,
    *,
    version: str | None = None,
    epochs: int | None = None,
    fidelity: str | None = None,
    unique: bool = True,
    snapshots: Sequence[BatchSnapshot] | None = None,
) -> list[dict[str, Any]]:
    """Read batches into rows, deduplicating design points when ``unique``."""
    rows: list[dict[str, Any]] = []
    seen: set[tuple[object, ...]] = set()
    for snap in snapshots if snapshots is not None else scan_batches(results_dir):
        snap_epochs = snap.header.get("epochs", 10)
        snap_fidelity = snap.header.get("fidelity", "L1")
        if version and snap.version != version:
            continue
        if epochs is not None and snap_epochs != epochs:
            continue
        if fidelity is not None and snap_fidelity != fidelity:
            continue
        for result in snap.results:
            key = (
                result.task,
                snap.version,
                snap_epochs,
                snap_fidelity,
                result.seed,
                result.system_hash,
            )
            if unique:
                if key in seen:
                    continue
                seen.add(key)
            elif result.status != "ok" and any(
                r["task"] == result.task
                and r["seed"] == result.seed
                and r["system_hash"] == result.system_hash
                and r["status"] == "ok"
                for r in rows
            ):
                continue
            rows.append({
                **result.to_dict(),
                "version": snap.version,
                "epochs": snap_epochs,
                "fidelity": snap_fidelity,
                "batch": snap.id,
                "design_key": key,
                "score": result.score(),
            })
    return rows


def _signed_diff(treat: float, control: float, direction: str) -> float:
    return control - treat if direction == "minimize" else treat - control


def _pairs(
    rows: Sequence[Mapping[str, Any]],
    treatment: Mapping[str, Any],
    control: Mapping[str, Any],
) -> list[float]:
    """Signed paired differences for two system dicts on one task, deduplicated."""
    from computronium.experiment.schema.coordinate import Coordinate

    th, ch = (
        Coordinate.from_dict(dict(treatment)).cell_key(),
        Coordinate.from_dict(dict(control)).cell_key(),
    )
    metric, direction, _bar = (
        ruler_for(str(rows[0]["task"])) if rows else ("val_acc", "maximize", None)
    )
    t = {
        int(r["seed"]): float(r["score"])
        for r in rows
        if r["system_hash"] == th and r["score"] is not None and metric in r["metrics"]
    }
    c = {
        int(r["seed"]): float(r["score"])
        for r in rows
        if r["system_hash"] == ch and r["score"] is not None and metric in r["metrics"]
    }
    return [_signed_diff(t[s], c[s], direction) for s in sorted(set(t) & set(c))]


def _axis_of(treatment: Mapping[str, Any], control: Mapping[str, Any]) -> str:
    for axis in ("substrate", "geometry", "dynamics", "plasticity", "credit", "update"):
        if treatment.get(axis) != control.get(axis):
            return f"{axis}={treatment.get(axis)}"
    params_t = treatment.get("params", {})
    params_c = control.get("params", {})
    for key in sorted(set(params_t) | set(params_c)):
        if params_t.get(key) != params_c.get(key):
            return f"{key}={params_t.get(key)} vs {params_c.get(key)}"
    return "reference"


def census(
    results_dir: Path,
    *,
    out: Path | None = None,
    snapshots: Sequence[BatchSnapshot] | None = None,
) -> dict[str, object]:
    """The six-part raw-data census, in the binding order."""
    raw = load(results_dir, unique=False, snapshots=snapshots)
    rows = load(results_dir, unique=True, snapshots=snapshots)
    ok = [r for r in rows if r["status"] == "ok" and r["score"] is not None]
    failures = [r for r in rows if r["status"] != "ok"]

    # 1. Outcome census.
    outcomes = {
        "status": dict(Counter(r["status"] for r in rows)),
        "cause": dict(Counter(r["cause"] or r["status"] for r in failures)),
        "defect": dict(
            Counter(r["error"] or r["cause"] or r["status"] for r in failures)
        ),
    }
    # 2. Did it run at all.
    ran = {
        "epochs_run": dict(Counter(r["epochs_run"] for r in failures)),
        "zero_walltime": sum(1 for r in failures if r["walltime_s"] <= 0),
        "median_walltime_ok_s": statistics.median([r["walltime_s"] for r in ok])
        if ok
        else None,
        "heartbeat_missing": sum(1 for r in failures if r["heartbeat_age_s"] is None),
    }
    # 3. Per-task distribution on the task's own ruler.
    by_task: dict[str, list[float]] = defaultdict(list)
    for r in ok:
        by_task[r["task"]].append(float(r["score"]))
    distribution = {
        task: {
            "metric": ruler_for(task)[0],
            "direction": ruler_for(task)[1],
            "bar": ruler_for(task)[2],
            "n": len(vals),
            "best": round(
                max(vals) if ruler_for(task)[1] == "maximize" else min(vals), 6
            ),
            "worst": round(
                min(vals) if ruler_for(task)[1] == "maximize" else max(vals), 6
            ),
            "median": round(statistics.median(vals), 6),
        }
        for task, vals in sorted(by_task.items())
    }
    # 4. Clustering of failures by axis value.
    clusters: dict[str, Counter[str]] = defaultdict(Counter)
    for r in failures:
        for axis in (
            "substrate",
            "geometry",
            "dynamics",
            "plasticity",
            "credit",
            "update",
        ):
            clusters[f"{axis}={r['system'].get(axis)}"][r["status"]] += 1
    clustering = {
        k: dict(v)
        for k, v in sorted(clusters.items(), key=lambda kv: -sum(kv[1].values()))[:30]
    }

    # 5. Extreme cells, named with their box.
    def _extreme(
        items: Sequence[Mapping[str, Any]], best: bool
    ) -> dict[str, object] | None:
        if not items:
            return None
        direction = ruler_for(str(items[0]["task"]))[1]
        key = (
            (lambda r: float(r["score"]))
            if (best == (direction == "maximize"))
            else (lambda r: -float(r["score"]))
        )
        row = max(items, key=key)
        return {
            "task": row["task"],
            "score": row["score"],
            "metric": row["metric"],
            "system": row["system"],
            "seed": row["seed"],
            "batch": row["batch"],
        }

    extremes = {
        "best_cell": _extreme(ok, True),
        "worst_cell": _extreme(ok, False),
        "worst_failure": (
            {
                "task": failures[-1]["task"],
                "status": failures[-1]["status"],
                "cause": failures[-1]["cause"],
                "system": failures[-1]["system"],
            }
            if failures
            else None
        ),
    }
    # 6. Missing instrument and cost.
    gaps = {
        "distinct_design_points": len(rows),
        "raw_rows": len(raw),
        "pseudo_replicated_rows": len(raw) - len(rows),
        "unique_pairs_with_n_ge_3": sum(1 for v in _pair_counts(ok).values() if v >= 3),
        "margin_by_task": {t: margin_for(t) for t in sorted(by_task)},
    }
    result = {
        "outcome_census": outcomes,
        "did_it_run": ran,
        "per_task_distribution": distribution,
        "failure_clustering": clustering,
        "extreme_cells": extremes,
        "missing_instrument": gaps,
    }
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def _pair_counts(ok: Sequence[Mapping[str, Any]]) -> Counter[tuple[str, str]]:
    return Counter((r["task"], r["system_hash"]) for r in ok)


def effects(
    rows: Sequence[Mapping[str, Any]], *, min_n: int = 2, task: str | None = None
) -> list[dict[str, object]]:
    """One-axis paired effects on unique design points, bucketed by task and box."""
    by_task: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for r in rows:
        if (
            r["status"] == "ok"
            and r["score"] is not None
            and (task is None or r["task"] == task)
        ):
            by_task[r["task"]].append(r)
    out: dict[tuple[str, str], dict[str, object]] = {}
    for t, group in sorted(by_task.items()):
        refs = [r for r in group if _is_reference(r)]
        if not refs:
            continue
        ref = dict(refs[0]["system"])
        for r in group:
            if _is_reference(r):
                continue
            treat = dict(r["system"])
            changed = [
                a
                for a in (
                    "substrate",
                    "geometry",
                    "dynamics",
                    "plasticity",
                    "credit",
                    "update",
                )
                if treat.get(a) != ref.get(a)
            ]
            if len(changed) > 1:
                continue
            diffs = _pairs(group, treat, ref)
            if len(diffs) < min_n:
                continue
            contrast = _axis_of(treat, ref)
            stats = paired_stats(diffs)
            key = (t, contrast)
            previous = out.get(key)
            if previous is None or (stats["effect"] or 0) > (previous["effect"] or 0):
                out[key] = {
                    "task": t,
                    "contrast": contrast,
                    "metric": ruler_for(t)[0],
                    "margin": margin_for(t),
                    **stats,
                }
    return sorted(out.values(), key=lambda e: -(e["effect"] or 0.0))


def _is_reference(row: Mapping[str, Any]) -> bool:
    from computronium.measure.systems import reference_system

    return (
        row["system_hash"]
        == reference_system(str(row["task"]), device="cuda").cell_key()
    )


def signals(
    results_dir: Path, *, version: str | None = None, top: int = 25
) -> list[dict[str, object]]:
    """Strongest deduplicated one-axis signals with paired intervals."""
    return effects(load(results_dir, version=version), min_n=3)[:top]


def curves(results_dir: Path, *, version: str | None = None) -> dict[str, object]:
    """Early learning-curve slope correlation with final within-task rank."""
    rows = [
        r
        for r in load(results_dir, version=version)
        if r["status"] == "ok" and r["curve"]
    ]
    xs: list[float] = []
    ys: list[float] = []
    by_task: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for r in rows:
        by_task[r["task"]].append(r)
    for group in by_task.values():
        metric = str(group[0]["metric"])
        ranked = sorted(
            group,
            key=lambda r: float(r["score"]),
            reverse=(ruler_for(str(group[0]["task"]))[1] == "maximize"),
        )
        for rank, r in enumerate(ranked):
            curve = [float(step.get(metric, 0.0)) for step in r["curve"]]
            if len(curve) < 2:
                continue
            half = max(1, len(curve) // 2)
            xs.append(curve[half] - curve[0])
            ys.append(float(rank))
    return {
        "n": len(xs),
        "spearman_early_slope_vs_rank": _spearman(xs, ys) if xs else None,
    }


def _rank(values: Sequence[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def _spearman(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    if len(xs) < 3:
        return None
    rx, ry = _rank(xs), _rank(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return round(num / den, 6) if den else None


def power(results_dir: Path, *, version: str | None = None) -> list[dict[str, object]]:
    """Power gate for every null: mde <= margin, else unattributed."""
    nulls: list[dict[str, object]] = []
    for item in effects(load(results_dir, version=version), min_n=2):
        lo, hi = item["lo"], item["hi"]
        if lo is not None and hi is not None and lo <= 0 <= hi:
            margin = float(item["margin"])
            mde = float(item["mde"])
            nulls.append({
                "task": item["task"],
                "contrast": item["contrast"],
                "effect": item["effect"],
                "mde": mde,
                "margin": margin,
                "power_gate": "negative" if mde <= margin else "unattributed",
            })
    return nulls


def _log_ratio_ci(
    numerator: Sequence[float], denominator: Sequence[float], *, seed: int = 0
) -> dict[str, object]:
    """Bootstrap CI for log(sd_numerator / sd_denominator) on paired seeds."""
    import random

    if len(numerator) < 2 or len(denominator) < 2:
        return {"log_variance_ratio": None, "ci": None, "excludes_zero": False}
    rng = random.Random(seed)  # ruff: ignore[suspicious-non-cryptographic-random-usage] - bootstrap resampling, not security

    def _stat(xs: list[float], ys: list[float]) -> float:
        sa, sb = statistics.stdev(xs), statistics.stdev(ys)
        if sa <= 0 or sb <= 0:
            return float("inf") if sa > 0 else float("-inf")
        return math.log(sa / sb)

    point = _stat(list(numerator), list(denominator))
    boot: list[float] = []
    for _ in range(2000):
        xa = [numerator[rng.randrange(len(numerator))] for _ in numerator]
        xb = [denominator[rng.randrange(len(denominator))] for _ in denominator]
        val = _stat(xa, xb)
        if math.isfinite(val):
            boot.append(val)
    if not boot:
        return {"log_variance_ratio": point, "ci": None, "excludes_zero": False}
    boot.sort()
    lo, hi = boot[int(0.025 * len(boot))], boot[int(0.975 * len(boot))]
    return {
        "log_variance_ratio": round(point, 4),
        "ci": [round(lo, 4), round(hi, 4)],
        "excludes_zero": lo > 0 or hi < 0,
        "sd_numerator": round(statistics.stdev(numerator), 6),
        "sd_denominator": round(statistics.stdev(denominator), 6),
        "ratio": round(statistics.stdev(numerator) / statistics.stdev(denominator), 2)
        if statistics.stdev(denominator) > 0
        else None,
    }


def f1(results_dir: Path, *, version: str | None = None) -> dict[str, object]:
    """The four pre-registered F1 clauses plus the seed-budget table."""
    from dataclasses import replace

    from computronium.measure.systems import reference_system

    rows = load(results_dir, version=version)
    clause1: dict[str, object] = {}
    clause2: dict[str, object] = {}
    for task in ("pubmed", "cora", "citeseer", "char_ngram"):
        group = [
            r
            for r in rows
            if r["task"] == task and r["status"] == "ok" and r["score"] is not None
        ]
        ref = reference_system(task, device="cuda")
        sf = replace(ref, update="schedule_free", params={**ref.params})
        diffs = _pairs(group, sf.to_dict(), ref.to_dict())
        stats = paired_stats(diffs)
        metric, direction, _bar = ruler_for(task)
        t_vals = [
            float(r["score"])
            for r in group
            if r["system_hash"] == sf.cell_key() and metric in r["metrics"]
        ]
        c_vals = [
            float(r["score"])
            for r in group
            if r["system_hash"] == ref.cell_key() and metric in r["metrics"]
        ]
        clause1[task] = {
            "metric": metric,
            "margin": margin_for(task),
            "direction": direction,
            **stats,
            "clears_margin": (
                (stats["effect"] is not None and stats["effect"] > margin_for(task))
                if direction == "maximize"
                else (
                    stats["effect"] is not None
                    and stats["effect"]
                    > (1.35 if task == "char_ngram" else margin_for(task))
                )
            ),
        }
        clause2[task] = _log_ratio_ci(c_vals, t_vals)

    # Credit gate: forward_tangent vs gradient under schedule_free and euclidean.
    credit: dict[str, object] = {}
    for task in ("pubmed", "cora"):
        group = [
            r
            for r in rows
            if r["task"] == task and r["status"] == "ok" and r["score"] is not None
        ]
        ref = reference_system(task, device="cuda")
        eu_ft = replace(ref, credit="forward_tangent")
        sf_ft = replace(eu_ft, update="schedule_free", params={**ref.params})
        sf_gr = replace(ref, update="schedule_free", params={**ref.params})
        credit[task] = {
            "sf_minus_eu_under_forward_tangent": paired_stats(
                _pairs(group, sf_ft.to_dict(), eu_ft.to_dict())
            ),
            "forward_tangent_minus_gradient_under_euclidean": paired_stats(
                _pairs(group, eu_ft.to_dict(), ref.to_dict())
            ),
            "schedule_free_gain_under_gradient": paired_stats(
                _pairs(group, sf_gr.to_dict(), ref.to_dict())
            ),
        }
    # Seed budget: smallest n with bootstrap lower bound above margin.
    seed_budget: dict[str, object] = {}
    for task, stats in clause1.items():
        ref = reference_system(task, device="cuda")
        sf = replace(ref, update="schedule_free", params={**ref.params})
        diffs = _pairs(
            [
                r
                for r in rows
                if r["task"] == task and r["status"] == "ok" and r["score"] is not None
            ],
            sf.to_dict(),
            ref.to_dict(),
        )
        margin = 1.35 if task == "char_ngram" else margin_for(task)
        budget = None
        for n in range(2, len(diffs) + 1):
            s = paired_stats(diffs[:n])
            if s["lo"] is not None and s["lo"] > margin:
                budget = n
                break
        seed_budget[task] = {
            "seeds_per_arm": budget,
            "frozen_n": len(diffs),
            "margin": margin,
        }
    return {
        "clause1_mean_effect": clause1,
        "clause2_variance_collapse": clause2,
        "clause3_credit_gate": credit,
        "clause4_task_family": {
            "generalizes_to_citeseer": bool(
                (clause1["citeseer"]["effect"] or 0) > margin_for("citeseer")
            ),
            "reverses_on_char_ngram": bool((clause1["char_ngram"]["effect"] or 0) < 0),
        },
        "seed_budget": seed_budget,
    }


def robustness(results_dir: Path, *, version: str | None = None) -> dict[str, object]:
    """Robustness bands per knob and 2-D interaction map summaries."""
    rows = load(results_dir, version=version)
    bands: dict[str, object] = {}
    for r in rows:
        if r["status"] != "ok" or r["score"] is None:
            continue
        changes = [
            k
            for k, v in r["system"].items()
            if k in {"update", "geometry", "dynamics", "substrate", "credit"}
        ]
        _ = changes
        if not r["batch"].startswith("todo168-param_") and not r["batch"].startswith(
            "todo168-map_"
        ):
            continue
        knob = r["batch"].replace("todo168-param_", "").replace("todo168-map_", "")
        entry = bands.setdefault(knob, {"task": r["task"], "points": {}})
        for key, val in r["system"].get("params", {}).items():
            if key in {
                "update.step_size",
                "geometry.hidden_dim",
                "geometry.num_layers",
                "dynamics.convergence_threshold",
                "substrate.noise_level",
                "update.ewc_lambda",
            }:
                entry["points"].setdefault(key, {}).setdefault(str(val), []).append(
                    float(r["score"])
                )
    for entry in bands.values():
        entry["bands"] = {
            key: {
                p: {"n": len(vals), "mean": round(statistics.fmean(vals), 6)}
                for p, vals in sorted(points.items(), key=lambda kv: float(kv[0]))
            }
            for key, points in entry["points"].items()
        }
        del entry["points"]
    return bands


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze TODO168 results")
    parser.add_argument(
        "command",
        choices=[
            "load",
            "census",
            "effects",
            "signals",
            "curves",
            "power",
            "f1",
            "robustness",
        ],
    )
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--version", default=None)
    parser.add_argument("--task", default=None)
    parser.add_argument("--top", type=int, default=25)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    match args.command:
        case "load":
            payload: object = load(args.results_dir, version=args.version)
        case "census":
            payload = census(args.results_dir, out=args.out)
        case "effects":
            payload = effects(
                load(args.results_dir, version=args.version), task=args.task
            )
        case "signals":
            payload = signals(args.results_dir, version=args.version, top=args.top)
        case "curves":
            payload = curves(args.results_dir, version=args.version)
        case "power":
            payload = power(args.results_dir, version=args.version)
        case "f1":
            payload = f1(args.results_dir, version=args.version)
        case "robustness":
            payload = robustness(args.results_dir, version=args.version)
    text = json.dumps(payload, indent=2, default=str)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
