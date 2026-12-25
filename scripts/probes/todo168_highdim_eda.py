"""High-dimensional EDA of the TODO167 results store (preliminary report).

Loads every ExperimentBatch in ``results/exp`` into a tidy table containing
the six structural axes, hyperparameters, batch version, schedule fields,
and every scalar metric. Writes ``/tmp/opencode/todo168_rows.parquet`` for
downstream analysis; prints only an inventory summary.

Measured regime: 203 SQLite batches, 5275 rows (4969 ok), 36 tasks,
20 code versions, ~120 scalar metric keys. Informed the preliminary
cross-task analysis in ``docs/report/todo168/`` (TODO168 next-brief item).
"""

import json
import sqlite3
from pathlib import Path

import pandas as pd


def load(results_dir: str = "results/exp") -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for path in sorted(Path(results_dir).glob("*.sqlite3")):
        con = sqlite3.connect(path)
        try:
            head = con.execute(
                "SELECT id, header, version, created FROM experiment_batches"
            ).fetchone()
            if head is None:
                continue
            batch_id, header_raw, version, batch_created = head
            header = json.loads(header_raw)
            rows = con.execute(
                "SELECT key, system, system_hash, task, seed, attempt, status, "
                "cause, error, metric, direction, bar, metrics, curve, "
                "epochs_run, conditions, param_count, walltime_s, nonfinite, "
                "created FROM results"
            ).fetchall()
        finally:
            con.close()
        for row in rows:
            rec: dict[str, object] = {
                "batch": batch_id,
                "version": version[:12],
                "batch_created": batch_created,
                "header_kind": header.get("kind"),
                "header_epochs": header.get("epochs"),
                "header_fidelity": header.get("fidelity"),
                "created": row[19],
                "key": row[0],
                "system_hash": row[2],
                "task": row[3],
                "seed": row[4],
                "attempt": row[5],
                "status": row[6],
                "cause": row[7],
                "error": row[8],
                "metric": row[9],
                "direction": row[10],
                "bar": row[11],
                "epochs_run": row[14],
                "param_count": row[16],
                "walltime_s": row[17],
                "nonfinite": row[18],
            }
            try:
                system = json.loads(row[1])
            except TypeError, ValueError:
                system = {}
            for axis in (
                "substrate",
                "geometry",
                "dynamics",
                "plasticity",
                "credit",
                "update",
            ):
                rec[axis] = system.get(axis)
            for pname, pval in (system.get("params") or {}).items():
                rec[f"p.{pname}"] = pval
            try:
                metrics = json.loads(row[12]) if row[12] else {}
            except TypeError, ValueError:
                metrics = {}
            for mname, mval in metrics.items():
                if isinstance(mval, (int, float)) and not isinstance(mval, bool):
                    rec[f"m.{mname}"] = float(mval)
            try:
                rec["curve"] = json.loads(row[13]) if row[13] else None
            except TypeError, ValueError:
                rec["curve"] = None
            frames.append(rec)
    return pd.DataFrame(frames)


def main() -> None:
    df = load()
    out = Path("/tmp/opencode/todo168_rows.parquet")
    df.to_parquet(out, index=False)
    ok = df[df.status == "ok"]
    print(
        f"loaded {len(df)} rows, {len(ok)} ok, {df.task.nunique()} tasks, "
        f"{df.version.nunique()} versions, {len(df.columns)} columns"
    )
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
