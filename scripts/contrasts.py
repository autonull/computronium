#!/usr/bin/env python3
"""Evaluate frozen confirm headers and render reproducible Tier A/B/C/D tables.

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


def _fmt(value: object) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:+.4f}" if abs(value) >= 1e-4 else f"{value:.5f}"
    return str(value)


def _tier_rows(
    contrasts: Mapping[str, object], verdicts: frozenset[str]
) -> list[list[str]]:
    rows: list[list[str]] = []
    for sid, entry in contrasts.items():  # type: ignore[union-attr]
        data = dict(entry)  # type: ignore[arg-type]
        for label, arm in data["arms"].items():  # type: ignore[union-attr]
            arm_data = dict(arm)  # type: ignore[arg-type]
            if arm_data["verdict"] not in verdicts:
                continue
            for ruler, stats in arm_data["rulers"].items():  # type: ignore[union-attr]
                s = dict(stats)  # type: ignore[arg-type]
                rows.append([
                    str(data["task"]),
                    str(sid),
                    label,
                    ruler,
                    _fmt(s["effect"]),
                    f"[{_fmt(s['lo'])}, {_fmt(s['hi'])}]",
                    _fmt(s["mde"]),
                    _fmt(data["margin"]),
                    int(s["n"]),  # type: ignore[arg-type]
                    str(arm_data["verdict"]),
                ])
    return sorted(rows)


def report(plan_dir: Path, *, out: Path | None = None) -> str:
    """Render Markdown Tier A/B/C/D tables from the plan's evidence files."""
    contrasts = json.loads((plan_dir / "contrasts.json").read_text(encoding="utf-8"))
    census = json.loads((plan_dir / "census.json").read_text(encoding="utf-8"))
    defects = json.loads((plan_dir / "defect_queue.json").read_text(encoding="utf-8"))
    entries = contrasts.get("contrasts", {})
    head = (
        "| task | stage | arm | ruler | effect | CI | mde | margin | n | verdict |\n"
        "|---|---|---|---|---:|---|---:|---:|---:|---|"
    )
    tiers = [
        ("A — powered passes", frozenset({"PASS"})),
        ("B — powered negatives", frozenset({"POWERED-NEGATIVE"})),
        ("C — unattributed / underpowered", frozenset({"UNATTRIBUTED"})),
    ]
    sections: list[str] = [
        "# Generated contrast tables",
        "",
        f"**Code version:** `{contrasts.get('version', 'unknown')}`",
        "",
    ]
    for title, verdicts in tiers:
        body = _tier_rows(entries, verdicts)
        sections += [
            f"## Tier {title}",
            "",
            head if body else "_No rows._",
            *(["| " + " | ".join(map(str, r)) + " |" for r in body] if body else []),
            "",
        ]
    outcome = census.get("outcome_census", {})
    status = outcome.get("status", {})
    sections += [
        "## Tier D — defect queue and census",
        "",
        "| id | class | task | symptom | failing test | status |",
        "|---|---|---|---|---|---|",
    ]
    for defect in defects.get("suspects", []):
        sections.append(
            "| {id} | {classification} | {task} | {symptom} | {failing_test_path} | {status} |".format(**{
                k: str(defect.get(k, "—"))
                for k in (
                    "id",
                    "classification",
                    "task",
                    "symptom",
                    "failing_test_path",
                    "status",
                )
            })
        )
    sections += [
        "",
        "Census status: " + ", ".join(f"{k}={v}" for k, v in sorted(status.items())),
        "",
    ]
    text = "\n".join(sections)
    target = out or plan_dir / "report_tables.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return text


def main() -> None:
    argv = sys.argv[1:]
    if argv and argv[0] == "report":
        parser = argparse.ArgumentParser(description="Render Tier A/B/C/D tables")
        parser.add_argument("--plan", type=Path, required=True)
        parser.add_argument("--out", type=Path, default=None)
        args = parser.parse_args(argv[1:])
        report(args.plan, out=args.out)
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=Path("results/plan/todo169"))
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--version", required=True)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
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
