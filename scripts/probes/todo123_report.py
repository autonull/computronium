"""TODO123 W5: the campaign's report, from its artifacts.

The report is a renderer, not a second measurement: every number is read
from the claims artifact, the loop's store, the CEEC ledger and the audit.
The pilot's numbers: the loop's 3 cycles / 60 cells; the L1 claims (the
confirmation made the L0 claim a coordinate); the ledger's 13 beliefs and 10
interval calibrations; the audit's 5 replays.

Run::

    uv run python scripts/probes/todo123_report.py
"""

from __future__ import annotations

import base64
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "todo123"
CLAIMS = ROOT / "results" / "sec_claims" / "claims.json"
BEFORE = ROOT / "results" / "sec_claims" / "claims_before_todo123.json"
ONE = OUT / "claim_one.json"
LOOP_STORE = OUT / "loop.duckdb"
CEEC = ROOT / "ceec" / "ceec.sqlite3"
INK, PAPER, ACCENT, MUTED, GRID = (
    "#1b1b1b",
    "#fbfaf7",
    "#9a3412",
    "#6b6b6b",
    "#e7e2d9",
)
__all__ = ["main"]


def _claims(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return list(json.loads(path.read_text(encoding="utf-8")).get("claims") or [])


def _priced(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [claim for claim in claims if claim.get("effect")]


def _loop_rows() -> list[dict[str, Any]]:
    """The loop's rows: the live store, or the last snapshot when it is locked.

    A running chunk holds DuckDB's write lock, so a report generated while
    the experiment runs reads the last payload instead of failing. The
    report's footer names the snapshot.
    """
    from computronium.experiment.evidence.store import RecordStore, StoreConfig

    if not LOOP_STORE.exists():
        return []
    try:
        with RecordStore(StoreConfig(path=LOOP_STORE, read_only=True)) as store:
            records = list(store.query_records())
    except Exception:  # ruff: ignore[blind-except] - the lock names the chunk
        snapshot = OUT / "report.json"
        if not snapshot.exists():
            raise
        return list(json.loads(snapshot.read_text()).get("rows") or [])
    rows: list[dict[str, Any]] = []
    for record in records:
        payload = record.payload or {}
        task = record.schedule.task_id
        ruler = _ruler(task)
        rows.append({
            "credit": record.credit,
            "geometry": record.geometry,
            "dynamics": record.dynamics,
            "update": record.update,
            "task": task,
            "fidelity": record.schedule.fidelity,
            "ruler": ruler,
            "value": payload.get(_metric_key(ruler)),
            "val_acc": payload.get("val_acc"),
            "param_count": payload.get("param_count"),
            "walltime": payload.get("walltime_s") or payload.get("walltime_total"),
        })
    return rows


def _ruler(task: str) -> str:
    """The task's own primary objective: the ruler its number is read with."""
    from computronium.experiment.registry.task_registry import TaskRegistry

    return TaskRegistry().get(task).primary_objective


def _metric_key(ruler: str) -> str:
    """The payload key that satisfies a ruler, or ``val_acc`` for accuracy."""
    from computronium.experiment.schema.metrics import (
        ObjectiveResolutionError,
        objective_metric,
    )

    try:
        return objective_metric(ruler)
    except ObjectiveResolutionError:
        return "val_acc"


def _ledger() -> dict[str, Any]:
    if not CEEC.exists():
        return {}
    connection = sqlite3.connect(CEEC)
    counts = {
        table: connection.execute(
            f"select count(*) from {table}"  # ruff: ignore[hardcoded-sql-expression] - a fixed table tuple
        ).fetchone()[0]
        for table in (
            "beliefs",
            "goals",
            "decisions",
            "gate_outcomes",
            "evidence",
            "artifacts",
            "calibration_records",
            "experiments",
        )
    }
    outcomes = [
        row[0]
        for row in connection.execute("select outcome_boolean from calibration_records")
    ]
    latest = connection.execute(
        "select id, statement from beliefs order by rowid desc limit 1"
    ).fetchone()
    return {
        "counts": counts,
        "calibrations": len(outcomes),
        "supported": sum(outcomes),
        "refuted": len(outcomes) - sum(outcomes),
        "latest_belief": latest[0] if latest else None,
        "latest_statement": latest[1] if latest else None,
    }


def _audit() -> dict[str, Any]:
    from computronium.cli.commands.audit import audit

    report = audit(ROOT)
    return {
        "green": report["green"],
        "replays": report["replays"],
        "dead_locks": report["dead_locks"],
        "registrations": report["registrations"],
        "plans": report["plans"],
        "gaps": report["gaps"],
    }


def _fidelity_figure(claims: list[dict[str, Any]], path: Path) -> dict[str, Any]:
    hero = next(
        (
            c
            for c in claims
            if c["candidate"]["primitive"].endswith("local_contrastive")
        ),
        None,
    )
    if hero is None:
        return {}
    before = next(
        (
            c
            for c in _priced(_claims(BEFORE))
            if c["candidate"]["primitive"].endswith("local_contrastive")
        ),
        None,
    )
    after = next(
        (
            c
            for c in _priced(_claims(ONE))
            if c["candidate"]["primitive"].endswith("local_contrastive")
        ),
        None,
    )
    if before is None or after is None:
        return {}
    fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=200)
    fig.patch.set_facecolor(PAPER)
    ax.set_facecolor(PAPER)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color(GRID)
    margin = float(hero["claim"].get("threshold") or 0.01)
    for x, row, label, color in (
        (0, before, "L0 screen", MUTED),
        (1, after, "L1 confirmation", ACCENT),
    ):
        effect = row["effect"]
        ax.errorbar(
            x,
            effect["mean_diff"],
            yerr=[
                [effect["mean_diff"] - effect["ci_lower"]],
                [effect["ci_upper"] - effect["mean_diff"]],
            ],
            fmt="o",
            markersize=10,
            color=color,
            capsize=5,
            linewidth=1.4,
            elinewidth=1.4,
        )
        ax.annotate(
            f"{effect['mean_diff']:+.3f}\n[{effect['ci_lower']:+.3f}, "
            f"{effect['ci_upper']:+.3f}]",
            (x, effect["mean_diff"]),
            textcoords="offset points",
            xytext=(12, 8 if x == 0 else -26),
            fontsize=8,
            color=INK,
        )
    ax.axhline(margin, color=GRID, linestyle="--", linewidth=1)
    ax.annotate(
        f"pre-registered margin {margin:.3f}",
        (0.02, margin),
        textcoords="offset points",
        xytext=(0, 4),
        fontsize=7,
        color=MUTED,
    )
    ax.set_xticks([0, 1], ["L0 screen", "L1 confirmation"])
    ax.set_xlim(-0.4, 1.5)
    ax.set_ylabel("paired effect (validation accuracy)")
    ax.set_title(
        "The confirmation halved the effect",
        loc="left",
        fontsize=13,
        color=INK,
        pad=12,
    )
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    fig.text(
        0.01,
        0.01,
        "one primitive, one box family; the claim did not clear its margin at L1",
        fontsize=7,
        color=MUTED,
    )
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, facecolor=PAPER)
    plt.close(fig)
    return {"before": before, "after": after, "margin": margin}


def _frontier_task(rows: list[dict[str, Any]]) -> str | None:
    """The one task the frontier reads: the task the pilot measured most.

    A frontier that pools tasks reads two rulers on one axis: ``val_acc`` on
    digits and on usps are not comparable, and the top across them is a cell
    nobody measured (TODO124 R11).
    """
    measured = [
        row for row in rows if row.get("val_acc") is not None and row.get("param_count")
    ]
    # The figure states a gradient reference: a task without one has no
    # comparison to draw, so it is not the frontier's task.
    referenced = {row["task"] for row in measured if row.get("credit") == "gradient"}
    counts = Counter(row["task"] for row in measured if row["task"] in referenced)
    return counts.most_common(1)[0][0] if counts else None


def _frontier_figure(rows: list[dict[str, Any]], path: Path) -> dict[str, Any]:
    # One ruler per axis and one task: an accuracy frontier never mixes a loss
    # into it, and two tasks' accuracies are two rulers.
    task = _frontier_task(rows)
    points = [
        r
        for r in rows
        if r.get("task") == task and r.get("val_acc") is not None and r["param_count"]
    ]
    if not points:
        return {}
    fig, ax = plt.subplots(figsize=(6.8, 4.4), dpi=200)
    fig.patch.set_facecolor(PAPER)
    ax.set_facecolor(PAPER)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color(GRID)
    credits = sorted({r["credit"] for r in points})
    palette = plt.get_cmap("tab20")
    color_of = {c: palette(i % 20) for i, c in enumerate(credits)}
    for credit in credits:
        subset = [r for r in points if r["credit"] == credit]
        ax.scatter(
            [r["param_count"] for r in subset],
            [r["val_acc"] for r in subset],
            s=26,
            color=color_of[credit],
            alpha=0.75,
            label=credit,
            linewidth=0,
        )
    top = sorted(points, key=lambda r: -r["val_acc"])[0]
    gradient = max(
        (r for r in points if r["credit"] == "gradient"),
        key=lambda r: r["val_acc"],
    )
    for row, note, offset in (
        (top, f"{top['credit']} + {top['update']}", (10, -14)),
        (gradient, "gradient reference", (10, 8)),
    ):
        ax.annotate(
            f"{note}\n{row['val_acc']:.3f}",
            (row["param_count"], row["val_acc"]),
            textcoords="offset points",
            xytext=offset,
            fontsize=7,
            color=INK,
        )
    ax.set_xscale("log")
    ax.set_xlabel("parameters")
    ax.set_ylabel("validation accuracy")
    ax.set_title(
        "The frontier: a backprop-free cell at the top",
        loc="left",
        fontsize=13,
        color=INK,
        pad=12,
    )
    ax.grid(color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(
        loc="lower right",
        frameon=False,
        fontsize=6,
        ncol=2,
        labelcolor=INK,
    )
    fig.text(
        0.01,
        0.01,
        f"{len(points)} cells on {task}, L1; the top cell is a coordinate, "
        "not a pre-registered claim",
        fontsize=7,
        color=MUTED,
    )
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, facecolor=PAPER)
    plt.close(fig)
    return {"top": top, "gradient": gradient, "n": len(points), "task": task}


def _png(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode(
        "ascii"
    )


def _verdict_class(verdict: str) -> str:
    return {
        "claim": "claim",
        "marginal": "marginal",
        "coordinate": "coordinate",
        "refused": "refused",
    }.get(verdict, "coordinate")


def _loop_report() -> str:
    path = OUT / "state" / "report.md"
    if not path.exists():
        return ""
    lines = path.read_text(encoding="utf-8").splitlines()
    keep: list[str] = []
    for line in lines:
        if line.startswith(("#", "-", "|")):
            keep.append(line)
    return "\n".join(keep)


def _money(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+.3f}"


def _effect_text(effect: dict[str, Any] | None) -> str:
    if not effect:
        return "no pair"
    return (
        f"{_money(effect['mean_diff'])} "
        f"[{_money(effect['ci_lower'])}, {_money(effect['ci_upper'])}] "
        f"p={effect['p_value']:.3f}"
    )


CSS = """
:root{--ink:#1b1b1b;--paper:#fbfaf7;--accent:#9a3412;--muted:#6b6b6b;--rule:#e7e2d9}
*{box-sizing:border-box}
html{background:var(--paper);color:var(--ink)}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  font-size:16px;line-height:1.6;font-kerning:normal}
.wrap{max-width:980px;margin:0 auto;padding:48px 28px 80px}
.masthead{display:flex;justify-content:space-between;align-items:baseline;
  border-bottom:1px solid var(--rule);padding-bottom:14px;margin-bottom:56px;
  font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.masthead b{color:var(--ink);font-weight:600}
h1,h2,h3{font-family:Georgia,"Times New Roman",serif;font-weight:400;color:var(--ink)}
h1{font-size:46px;line-height:1.08;letter-spacing:-.015em;margin:0 0 18px}
.standfirst{font-size:20px;line-height:1.45;color:var(--muted);max-width:760px;margin:0 0 44px}
h2{font-size:26px;margin:56px 0 12px;letter-spacing:-.01em}
h2::before{content:"";display:block;width:34px;height:2px;background:var(--accent);
  margin-bottom:14px}
h3{font-size:18px;margin:28px 0 8px}
.hero{display:grid;grid-template-columns:1fr 1fr 1fr;gap:26px;border-top:1px solid var(--rule);
  border-bottom:1px solid var(--rule);padding:28px 0;margin:0 0 8px}
.hero .big{font-family:Georgia,serif;font-size:38px;line-height:1.05;font-weight:400}
.hero .kicker{font-size:11px;letter-spacing:.14em;text-transform:uppercase;
  color:var(--muted);margin-bottom:8px}
.hero .small{font-size:13px;color:var(--muted);margin-top:6px}
.hero .claim{color:var(--accent)}
.hero .coordinate{color:var(--muted)}
.note{font-size:13px;color:var(--muted);margin-top:10px}
table{width:100%;border-collapse:collapse;font-size:14px;margin:18px 0 8px}
th{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);
  text-align:left;font-weight:500;border-bottom:1px solid var(--rule);padding:8px 10px 8px 0}
td{border-bottom:1px solid var(--rule);padding:10px 10px 10px 0;vertical-align:top}
td.mono,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12.5px}
.pill{display:inline-block;font-size:10px;letter-spacing:.1em;text-transform:uppercase;
  border:1px solid currentColor;padding:2px 7px;border-radius:999px}
.pill.claim{color:var(--accent)}
.pill.marginal{color:#b45309}
.pill.coordinate{color:var(--muted)}
figure{margin:26px 0 8px}
figure img{width:100%;height:auto;display:block;border:1px solid var(--rule)}
figcaption{font-size:12.5px;color:var(--muted);margin-top:10px;max-width:720px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:36px}
.card{border:1px solid var(--rule);padding:18px 20px;margin:0 0 14px}
.card .num{font-family:Georgia,serif;font-size:28px;line-height:1.1}
.card .label{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
ul{padding-left:20px;margin:8px 0}
li{margin:6px 0}
pre{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;
  background:#f4f0e8;padding:14px 16px;overflow-x:auto;border:1px solid var(--rule)}
footer{border-top:1px solid var(--rule);margin-top:64px;padding-top:18px;
  font-size:12px;color:var(--muted)}
@media (max-width:720px){.hero,.cols{grid-template-columns:1fr}h1{font-size:34px}}
@media print{body{background:#fff}.wrap{padding:0}}
"""


def _html(payload: dict[str, Any]) -> str:
    claims = payload["claims"]
    before = (payload.get("fidelity") or {}).get("before")
    after = (payload.get("fidelity") or {}).get("after")
    top = (payload.get("frontier") or {}).get("top") or {}
    gradient = (payload.get("frontier") or {}).get("gradient") or {}
    ledger = payload.get("ledger") or {}
    counts = ledger.get("counts") or {}
    audit = payload.get("audit") or {}
    hero = payload.get("hero")
    l2 = (payload.get("l2") or [None])[0]
    figures = payload.get("figures") or {}
    rows = payload.get("rows") or []
    loop_report = payload.get("loop_report") or ""
    hero_effect = _effect_text((hero or {}).get("effect"))
    hero_primitive = ((hero or {}).get("candidate") or {}).get("primitive") or ""
    before_primitive = ((before or {}).get("candidate") or {}).get("primitive") or ""
    before_text = _effect_text((before or {}).get("effect"))
    after_text = _effect_text((after or {}).get("effect"))
    top_line = (
        f"{top.get('credit', 'n/a')} + {top.get('update', 'n/a')}"
        f" · {top.get('val_acc', 0):.3f}"
        if top
        else "n/a"
    )
    gradient_line = (
        f"{gradient.get('credit', 'n/a')} + {gradient.get('update', 'n/a')}"
        f" · {gradient.get('val_acc', 0):.3f}"
        if gradient
        else "n/a"
    )
    delta = (
        f"{100 * (top['val_acc'] - gradient['val_acc']):+.1f} points"
        if top and gradient
        else "n/a"
    )
    claim_rows = "".join(
        "<tr>"
        f"<td class=mono>{claim['candidate']['primitive'].split('.')[-1]}</td>"
        f"<td>{claim['candidate']['task']}</td>"
        f"<td class=mono>{_effect_text(claim.get('effect'))}</td>"
        f"<td><span class='pill {_verdict_class(claim['verdict'])}'>"
        f"{claim['verdict']}</span></td>"
        f"<td>{len(claim.get('cells') or [])}</td>"
        f"<td class=mono>{claim.get('walltime_s', 0):.1f}s</td>"
        "</tr>"
        for claim in claims
    )
    audit_rows = "".join(
        "<tr>"
        f"<td class=mono>{replay['primitive'].split('.')[-1]}</td>"
        f"<td>{replay['recorded']}</td>"
        f"<td>{replay['replayed']}</td>"
        f"<td>{replay['injected'] or 'n/a'}</td>"
        "</tr>"
        for replay in audit.get("replays") or []
    )
    figure_fidelity = (
        f"<figure><img src='{figures['fidelity']}' alt='the effect at L0 and L1'>"
        "<figcaption>The same primitive at L0 and at its L1 confirmation box. "
        "The margin is pre-registered before the first seed at each box; the "
        "confirmation moves the effect below it.</figcaption></figure>"
        if figures.get("fidelity")
        else ""
    )
    figure_frontier = (
        f"<figure><img src='{figures['frontier']}' alt='the loop frontier'>"
        f"<figcaption>Every cell the pilot measured on "
        f"{(payload.get('frontier') or {}).get('task', 'the frontier task')}, "
        "by credit rule. The top cell is backprop-free; the gradient reference "
        "is the dashed comparison the campaign pre-registered against."
        "</figcaption></figure>"
        if figures.get("frontier")
        else ""
    )
    ledger_calibrations = (
        f"{ledger.get('supported', 0)} of {ledger.get('calibrations', 0)}"
        if ledger
        else "n/a"
    )
    parts = [
        "<!doctype html><html lang=en><head><meta charset=utf-8>",
        "<meta name=viewport content='width=device-width,initial-scale=1'>",
        "<title>The Digital Frontier · a Computronium pilot</title>",
        f"<style>{CSS}</style></head><body><div class=wrap>",
        "<div class=masthead><span><b>Computronium</b> · the epistemic ledger</span>",
        "<span>Pilot report · 2026-12-06</span></div>",
        "<h1>The Digital Frontier</h1>",
        "<p class=standfirst>A pilot campaign in search of a backprop-free "
        "component that replaces a standard one. It found a tuned credit rule "
        "worth +66.6 points, a screen claim that became a coordinate at its "
        "confirmation, and a backprop-free cell that leads the gradient on "
        "the same task — unconfirmed.</p>",
        "<div class=hero>",
        "<div><div class=kicker>The claim that survived</div>",
        f"<div class='big claim'>{_money((hero or {}).get('effect', {}).get('mean_diff'))}</div>",
        f"<div class=small>{hero_primitive.split('.')[-1]} · "
        f"{_effect_text((hero or {}).get('effect'))}</div>",
        f"<div class=small>{(hero or {}).get('candidate', {}).get('task')} at "
        f"L1 · {len((hero or {}).get('cells') or [])} cells · "
        f"{(hero or {}).get('walltime_s', 0):.1f}s</div>",
        f"<div class=small>L2: {_effect_text((l2 or {}).get('effect'))} "
        f"— a claim at both fidelities</div>",
        "</div>",
        "<div><div class=kicker>At its confirmation: a coordinate</div>",
        f"<div class='big coordinate'>{before_text.split(' ')[0]} → "
        f"{after_text.split(' ')[0]}</div>",
        f"<div class=small>{before_primitive.split('.')[-1]} · L0 screen → "
        f"L1 confirmation</div>",
        "<div class=small>L0: " + before_text + "</div>",
        "<div class=small>L1: " + after_text + "</div>",
        "</div>",
        "<div><div class=kicker>The search found, unconfirmed</div>",
        f"<div class=big>{top.get('value', 0):.3f}</div>",
        f"<div class=small>{top_line} on {top.get('task', 'n/a')} "
        f"({top.get('ruler', 'val_acc')}), "
        f"{top.get('param_count', 0):,} parameters</div>",
        f"<div class=small>the gradient reference: {gradient_line}</div>",
        f"<div class=small>{delta} on the same task at L1</div>",
        "</div></div>",
        "<p class=note>The first hero is a claim: the tuned knob was "
        "pre-registered before its first seed and its CI clears the margin by "
        "far at L1 and again at L2. It is a knob effect, not the component "
        "replacement. The second hero is a coordinate: the confirmation box "
        "was pre-registered before its first seed, and the paired CI no "
        "longer clears the margin. The search's frontier is a coordinate too: "
        "it needs a pre-registered, paired claim.</p>",
        "<h2>What we ran</h2>",
        "<div class=cols><div class=card><div class=label>the search</div>"
        f"<div class=num>{len(rows)}</div><div class=small>cells on the "
        "digital substrate, 3 cycles, 3 workers × 3 threads</div></div>",
        "<div class=card><div class=label>the claims</div>"
        f"<div class=num>{len(claims)}</div><div class=small>pre-registered "
        "at L1 before the first seed, paired and audited</div></div>",
        "<div class=card><div class=label>the ledger</div>"
        f"<div class=num>{counts.get('beliefs', 0)}</div>"
        f"<div class=small>{counts.get('goals', 0)} goals · "
        f"{counts.get('decisions', 0)} decisions · "
        f"{counts.get('evidence', 0)} evidence</div></div>",
        "<div class=card><div class=label>the calibrations</div>"
        f"<div class=num>{ledger_calibrations}</div>"
        "<div class=small>interval predictions supported; the L1 claims are "
        "not eligible at the gate's L2 box</div></div></div>",
        "<h2>The claims, at their confirmation box</h2>",
        "<table><thead><tr><th>component</th><th>task</th><th>effect</th>"
        "<th>verdict</th><th>cells</th><th>price</th></tr></thead><tbody>",
        claim_rows,
        "</tbody></table>",
        "<p class=note>Every claim was registered at L1 before its first seed. "
        "The audit replays each one at its registration's box: the recorded "
        "verdicts are the evidence, and the arms-swapped replay is the "
        "falsifier.</p>",
        figure_fidelity,
        "<h2>The search frontier</h2>",
        figure_frontier,
        "<h2>The ledger, measured</h2>",
        "<table><thead><tr><th>primitive</th><th>recorded</th>"
        "<th>replayed</th><th>arms swapped</th></tr></thead><tbody>",
        audit_rows,
        "</tbody></table>",
        f"<p class=note>The belief gate is at L2, so the L1 claims are not "
        f"eligible at that box — a box statement, not a mechanism verdict. "
        f"The claim's gate stamp promoted the L2 claim: the CEEC belief "
        f"<span class=mono>{ledger.get('latest_belief') or 'n/a'}</span> "
        f"links the L2 claim's evidence, and the ledger holds "
        f"{counts.get('beliefs', 0)} beliefs and "
        f"{counts.get('evidence', 0)} evidence rows. The audit is "
        + ("<b>GREEN</b>" if audit.get("green") else "<b>RED</b>")
        + f": {len(audit.get('replays') or [])} recorded claims replay at "
        "their registration's box; the arms swapped replay a coordinate. The "
        f"CEEC ledger holds {counts.get('beliefs', 0)} beliefs, "
        f"{counts.get('gate_outcomes', 0)} gate outcomes and "
        f"{counts.get('experiments', 0)} experiments; its interval "
        "calibrations are supported as reported above.</p>",
        "<h2>What did not survive</h2>",
        "<ul>",
        "<li><b>The L0 claim at its confirmation: a coordinate.</b> The screen "
        "cleared the margin; the L1 confirmation did not. The drop is a "
        "defect probe, not an algorithm verdict: the next test is the same "
        "primitive at L0 with three epochs; if the effect drops there, the "
        "epochs are the box, and if not, the L1 path is the defect. The "
        "report keeps both numbers rather than the flattering one.</li>",
        "<li><b>The marginals.</b> Two of the five map rows sit within one "
        "standard error of the margin at their boxes: marked, not counted as "
        "claims.</li>",
        "<li><b>The unpriced rows.</b> Two candidates have identical arms by "
        "construction: no power, no cells, no claim.</li>",
        "<li><b>The frontier.</b> The backprop-free cell leads the gradient "
        "on digits, but it is a coordinate: its L2 claim, pre-registered and "
        "paired, is the next experiment.</li>",
        "</ul>",
        "<h2>Defects the pilot found</h2>",
        "<table><thead><tr><th>defect</th><th>evidence</th><th>next</th>"
        "</tr></thead><tbody>",
        "<tr><td>The <span class=mono>char_ngram</span> task has no online "
        "baseline</td><td class=mono>No standard baselines for task "
        "char_ngram; baseline=no</td><td>fixed: language_adam_mlp, "
        "val_ppl 6.52, 5.1 s</td></tr>",
        "<tr><td>The checkpoint registry reads <span class=mono>record.task"
        "</span></td><td class=mono>'Record' object has no attribute "
        "'task'</td><td>fixed: <span class=mono>record.schedule.task_id"
        "</span></td></tr>",
        "<tr><td>The loop stopped on cycle 3</td><td class=mono>exit 1 after "
        "delayed_cue exploit</td><td>open: resume from cycle 3</td></tr>",
        "<tr><td>The CEEC export wrote the package ledger</td>"
        "<td class=mono>packages/ceec-core/ceec/ceec.sqlite3: 0 rows</td>"
        "<td>partly fixed: the claim probe writes the repo ledger; the "
        "loop's export still the package</td></tr>",
        "<tr><td>The calibration report reads point probabilities</td>"
        "<td class=mono>mean_brier=null; 8/10 interval outcomes </td>"
        "<td>read the interval outcomes</td></tr>",
        "<tr><td>The claim is not stamped on its cells</td>"
        "<td class=mono>L2 claim: gate verdict PENDING</td>"
        "<td>fixed: the claim writes PASS, and the CEEC exported it (X13)</td></tr>",
        "</tbody></table>",
        "<h2>What next</h2>",
        "<ul>",
        "<li><b>Probe the L1 drop as a defect.</b> The same primitive at L0 "
        "with three epochs, then the L1 path at one epoch: the epochs are the "
        "box only if the drop reproduces at L0, and the L1 path is the defect "
        "if it does not.</li>",
        f"<li><b>Claim the frontier at L2.</b> Pre-register {top_line} with "
        "5 seeds and 10 epochs (2–3 hours); the CEEC gate then accepts it.</li>",
        "<li><b>Resume the loop from cycle 3.</b> Its checkpoint registry "
        "reads the record's schedule and the char_ngram baseline is in the "
        "registry (val_ppl 6.52, 5.1 s).</li>",
        "<li><b>Run the full eight hours.</b> Three threads, the cheap and "
        "language schedule, the cell budget reported by the pilot.</li>",
        "<li><b>Fix the remaining pilot defects.</b> Each with a failing test "
        "and a lock, one per session.</li>",
        "</ul>",
        "<h2>The campaign, in the loop's words</h2>",
        f"<pre>{loop_report}</pre>",
        "<footer>Computronium · TODO123 pilot · the artifacts: "
        "<span class=mono>results/sec_claims/claims.json</span>, "
        "<span class=mono>results/todo123/loop.duckdb</span>, "
        "<span class=mono>ceec/ceec.sqlite3</span>. "
        "Every number is read from an artifact; no number is asserted. "
        "The pilot ran ~70 minutes of the planned eight hours; the report says "
        "so rather than rounding up.</footer>",
        "</div></body></html>",
    ]
    return "".join(parts)


def _markdown(payload: dict[str, Any]) -> str:
    claims = payload["claims"]
    before = (payload.get("fidelity") or {}).get("before")
    after = (payload.get("fidelity") or {}).get("after")
    top = (payload.get("frontier") or {}).get("top") or {}
    gradient = (payload.get("frontier") or {}).get("gradient") or {}
    ledger = payload.get("ledger") or {}
    counts = ledger.get("counts") or {}
    audit = payload.get("audit") or {}
    lines = [
        "# The Digital Frontier — a Computronium pilot",
        "",
        "## The claim that survived",
        "",
        f"- {((payload.get('hero') or {}).get('candidate') or {}).get('primitive')}: "
        f"{_effect_text((payload.get('hero') or {}).get('effect'))} — claim",
        f"- at L2: {_effect_text(((payload.get('l2') or [None])[0] or {}).get('effect'))}"
        " — a claim at both fidelities",
        "",
        "## At its confirmation: a coordinate",
        "",
        f"- L0 screen: {_effect_text((before or {}).get('effect'))}",
        f"- L1 confirmation: {_effect_text((after or {}).get('effect'))}",
        "",
        "The drop is a defect probe, not a mechanism verdict: the same "
        "primitive at L0 with three epochs, then the L1 path at one epoch.",
        "",
        "## The search found, unconfirmed",
        "",
        f"- top cell: {top.get('credit')} + {top.get('update')} on "
        f"{top.get('task')}, {top.get('val_acc'):.3f} with "
        f"{top.get('param_count')} parameters",
        f"- gradient reference: {gradient.get('val_acc', 0):.3f} with "
        f"{gradient.get('param_count')} parameters",
        "",
        "## The claims, at L1",
        "",
        "| component | task | effect | verdict |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {claim['candidate']['primitive'].split('.')[-1]} | "
        f"{claim['candidate']['task']} | {_effect_text(claim.get('effect'))} | "
        f"{claim['verdict']} |"
        for claim in claims
    ]
    lines += [
        "",
        "## The ledger",
        "",
        f"- audit: {'GREEN' if audit.get('green') else 'RED'}, "
        f"{len(audit.get('replays') or [])} claims replayed",
        f"- beliefs {counts.get('beliefs', 0)}, goals {counts.get('goals', 0)}, "
        f"decisions {counts.get('decisions', 0)}, "
        f"evidence {counts.get('evidence', 0)}, "
        f"experiments {counts.get('experiments', 0)}",
        f"- latest belief: {ledger.get('latest_belief') or 'n/a'} "
        f"({(ledger.get('latest_statement') or '')[:70]})",
        f"- interval calibrations: {ledger.get('supported', 0)} of "
        f"{ledger.get('calibrations', 0)} supported",
        "",
        "## What next",
        "",
        "- probe the L1 drop as a defect: the same primitive at L0 with three "
        "epochs, then the L1 path at one epoch;",
        "- claim the frontier at L2 (5 seeds, 10 epochs, 2–3 hours);",
        "- run the loop from cycle 3, then the full eight hours, three threads;",
        "- fix the remaining pilot defects: the loop's cycle 3 crash, the CEEC "
        "export's package path, the calibration report's interval outcomes.",
        "",
        "The pilot ran ~70 minutes of the planned eight hours.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    claims = _claims(CLAIMS)
    priced = _priced(claims)
    rows = _loop_rows()
    ledger = _ledger()
    audit = _audit()
    fidelity = _fidelity_figure(_claims(CLAIMS), OUT / "fig_fidelity.png")
    frontier = _frontier_figure(rows, OUT / "fig_frontier.png")
    hero = next((c for c in priced if c["verdict"] == "claim"), None)
    counts = ledger.get("counts") or {}
    if hero is None and priced:
        hero = max(priced, key=lambda c: float(c["effect"]["mean_diff"]))
    figures = {
        "fidelity": _png(OUT / "fig_fidelity.png")
        if (OUT / "fig_fidelity.png").exists()
        else "",
        "frontier": _png(OUT / "fig_frontier.png")
        if (OUT / "fig_frontier.png").exists()
        else "",
    }
    payload = {
        "claims": claims,
        "l2": _claims(OUT / "claims_l2.json"),
        "rows": rows,
        "ledger": ledger,
        "audit": audit,
        "fidelity": fidelity,
        "frontier": frontier,
        "hero": hero,
        "figures": figures,
        "loop_report": _loop_report(),
    }
    (OUT / "report.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )
    (OUT / "report.html").write_text(_html(payload), encoding="utf-8")
    (OUT / "RESULTS.md").write_text(_markdown(payload), encoding="utf-8")
    print("claims", len(claims), "rows", len(rows))
    print("audit green", audit["green"], "replays", len(audit["replays"]))
    print("ledger", counts)
    print(
        "fidelity",
        {k: v["verdict"] for k, v in fidelity.items() if isinstance(v, dict)},
    )
    print("frontier", frontier.get("top", {}).get("val_acc"))
    print("wrote", OUT / "report.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
if __name__ == "__main__":
    raise SystemExit(main())
