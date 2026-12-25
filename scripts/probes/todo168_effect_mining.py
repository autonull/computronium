"""Mine paired axis effects across the TODO167 results store.

Builds matched (task, version, epochs, fidelity, seed) differences against
each task's modal reference coordinate, then reports FDR-controlled main
effects and task-dependent interactions. Reads
``/tmp/opencode/todo168_rows.parquet`` written by ``todo168_highdim_eda.py``.
"""

import numpy as np
import pandas as pd
from scipy import stats

from computronium.measure.claims import margin_for

AXES = ("substrate", "geometry", "dynamics", "plasticity", "credit", "update")


def primary_score(row: pd.Series) -> float:
    return float(row[f"m.{row['metric']}"])


def signed(effect: float, direction: str) -> float:
    """Positive means treatment is better than reference."""
    return effect if direction == "maximize" else -effect


def bh_q(pvalues: np.ndarray) -> np.ndarray:
    out = np.full(len(pvalues), np.nan)
    valid = np.isfinite(pvalues)
    order = np.argsort(pvalues[valid])
    ranked = pvalues[valid][order]
    m = len(ranked)
    q = ranked * m / (np.arange(m) + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out[np.flatnonzero(valid)[order]] = np.clip(q, 0, 1)
    return out


def build_pairs(df: pd.DataFrame) -> pd.DataFrame:
    ok = df[df.status == "ok"].copy()
    ok["score"] = [primary_score(r) for _, r in ok.iterrows()]
    ok = ok[ok["score"].notna() & np.isfinite(ok["score"])]
    ok = ok[(ok["score"].abs() < 1e4) | (ok["metric"] != "val_ppl")]
    ref_axes = (
        (ok.substrate == "digital")
        & (ok.geometry == "feedforward")
        & (ok.dynamics == "instantaneous")
        & (ok.plasticity == "null")
        & (ok.credit == "gradient")
        & (ok["update"] == "euclidean")
    )
    refs = ok[ref_axes]
    modal = (
        refs
        .groupby(["task", "version", "header_epochs", "header_fidelity", "system_hash"])
        .size()
        .reset_index(name="n")
        .sort_values("n", ascending=False)
        .drop_duplicates(["task", "version", "header_epochs", "header_fidelity"])
        .set_index(["task", "version", "header_epochs", "header_fidelity"])[
            "system_hash"
        ]
    )
    key = ["task", "version", "header_epochs", "header_fidelity", "seed"]
    ref = refs.set_index(key)["score"].groupby(level=key).mean()
    ok["is_ref"] = ref_axes
    ok["ref_hash"] = ok.set_index([
        "task",
        "version",
        "header_epochs",
        "header_fidelity",
    ]).index.map(modal)
    paired = ok[~ok.is_ref].copy()
    paired["ref_score"] = paired.set_index(key).index.map(ref)
    paired = paired[paired.ref_score.notna()]
    paired["raw_diff"] = paired.score - paired.ref_score
    paired["gain"] = [signed(r.raw_diff, r.direction) for r in paired.itertuples()]
    # Expand each changed axis into its own row against the matched reference.
    ref_lookup = (
        ok[ok.is_ref]
        .drop_duplicates(["task", "version", "header_epochs", "header_fidelity"])
        .set_index(["task", "version", "header_epochs", "header_fidelity"])
    )
    expanded = []
    for axis in AXES:
        sub = paired.copy()
        ref_axis = (
            ref_lookup[axis]
            .reindex(
                pd.MultiIndex.from_frame(
                    sub[["task", "version", "header_epochs", "header_fidelity"]]
                )
            )
            .to_numpy()
        )
        sub = sub[sub[axis].to_numpy() != ref_axis]
        sub["axis"] = axis
        sub["value"] = sub[axis]
        expanded.append(sub.assign(axis=axis, value=sub[axis]))
    out = pd.concat(expanded, ignore_index=True)
    out["margin"] = out["task"].map(margin_for)
    out["gain_margin"] = out["gain"] / out["margin"]
    return out


def summarize(pairs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    g = (
        pairs
        .groupby(["axis", "value", "task", "metric", "direction"])
        .agg(
            n=("gain_margin", "size"),
            mean_gain=("gain_margin", "mean"),
            raw_gain=("gain", "mean"),
            sd_gain=("gain_margin", "std"),
            margin=("margin", "first"),
            versions=("version", lambda s: len(set(s))),
        )
        .reset_index()
    )
    g["se"] = g.sd_gain / np.sqrt(g.n)
    g["t"] = g.mean_gain / g.se.replace(0, np.nan)
    g["p"] = 2 * stats.t.sf(np.abs(g.t), df=np.maximum(g.n - 1, 1))
    g["q"] = bh_q(g.p.to_numpy())
    g["lo"] = g.mean_gain - 2.0 * g.se
    g["hi"] = g.mean_gain + 2.0 * g.se

    main = (
        pairs
        .groupby(["axis", "value"])
        .agg(
            n=("gain_margin", "size"),
            tasks=("task", "nunique"),
            mean_gain=("gain_margin", "mean"),
            sd_gain=("gain_margin", "std"),
        )
        .reset_index()
    )
    main["se"] = main.sd_gain / np.sqrt(main.n)
    main["t"] = main.mean_gain / main.se.replace(0, np.nan)
    main["p"] = 2 * stats.t.sf(np.abs(main.t), df=np.maximum(main.n - 1, 1))
    main["q"] = bh_q(main.p.to_numpy())
    return main.sort_values("mean_gain", ascending=False), g


def main() -> None:
    df = pd.read_parquet("/tmp/opencode/todo168_rows.parquet")
    pairs = build_pairs(df)
    pairs.to_parquet("/tmp/opencode/todo168_pairs.parquet", index=False)
    main_df, cell_df = summarize(pairs)
    cell_df.to_parquet("/tmp/opencode/todo168_cells.parquet", index=False)
    print(
        f"paired one-axis rows: {len(pairs)}, unique (axis,value,task): {len(cell_df)}"
    )
    print("\n=== strongest positive cell effects (n>=3, q<0.05, margin units) ===")
    strong = cell_df[(cell_df.n >= 3) & (cell_df.q < 0.05) & (cell_df.mean_gain > 0)]
    print(
        strong
        .sort_values("mean_gain", ascending=False)[
            [
                "axis",
                "value",
                "task",
                "metric",
                "n",
                "mean_gain",
                "raw_gain",
                "lo",
                "hi",
                "q",
            ]
        ]
        .head(25)
        .to_string(index=False)
    )
    print("\n=== strongest negative cell effects (n>=3, q<0.05, margin units) ===")
    weak = cell_df[(cell_df.n >= 3) & (cell_df.q < 0.05) & (cell_df.mean_gain < 0)]
    print(
        weak
        .sort_values("mean_gain")[
            [
                "axis",
                "value",
                "task",
                "metric",
                "n",
                "mean_gain",
                "raw_gain",
                "lo",
                "hi",
                "q",
            ]
        ]
        .head(25)
        .to_string(index=False)
    )
    print("\n=== main effects (n>=20, q<0.05, margin units) ===")
    print(
        main_df[(main_df.n >= 20) & (main_df.q < 0.05)][
            ["axis", "value", "n", "tasks", "mean_gain", "se", "q"]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
