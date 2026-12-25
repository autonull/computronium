"""Learning-curve shape analysis over the TODO167 results store.

Extracts normalized trajectory features (early slope, late jump,
non-monotonicity, train-val divergence) from 10-epoch curves and relates
them to final performance and primitive axes.
"""

import numpy as np
import pandas as pd
from todo168_effect_mining import bh_q


def features(curve: object, metric: str) -> dict[str, float]:
    if curve is None or not isinstance(curve, np.ndarray) or len(curve) < 4:
        return {}
    vals = np.array([float(ep.get(metric, np.nan)) for ep in curve], dtype=float)
    if not np.isfinite(vals).all() or np.max(np.abs(vals)) > 1e5:
        return {}
    if metric == "val_loss":
        vals = -vals
    span = max(float(np.ptp(vals)), 1e-9)
    z = (vals - vals[0]) / span
    diffs = np.diff(z)
    half = len(z) // 2
    return {
        "curve_early_slope": float(np.mean(diffs[:half])),
        "curve_late_slope": float(np.mean(diffs[half:])),
        "curve_last_jump": float(diffs[-1]),
        "curve_reversals": float(np.sum(np.diff(np.sign(diffs)) != 0)),
        "curve_min": float(z.min()),
        "curve_end": float(z[-1]),
        "curve_late_gain": float(z[-1] - z[half]),
    }


def main() -> None:
    df = pd.read_parquet("/tmp/opencode/todo168_rows.parquet")
    ok = df[(df.status == "ok") & (df.header_epochs == 10)].copy()
    feats = [features(c, r.metric) for c, r in zip(ok.curve, ok.itertuples())]
    fdf = pd.DataFrame(feats, index=ok.index)
    combined = pd.concat([ok, fdf], axis=1)
    combined = combined[combined.curve_early_slope.notna()].copy()
    print(f"usable 10-epoch curves: {len(combined)} ({combined.task.nunique()} tasks)")
    score = np.array([float(r[f"m.{r.metric}"]) for _, r in combined.iterrows()])
    combined["score"] = score
    combined["norm_score"] = [
        (r.score - r["m.val_acc"]) if False else r.score for _, r in combined.iterrows()
    ]
    # Within-task standardized score (direction-aware).
    combined["zscore"] = [
        s if r.direction == "maximize" else -s
        for s, r in zip(score, combined.itertuples())
    ]
    combined["zscore"] = combined.groupby("task")["zscore"].transform(
        lambda x: (x - x.mean()) / (x.std() if x.std() > 0 else np.nan)
    )
    fcols = [c for c in fdf.columns if c.startswith("curve_")]
    out = []
    for col in fcols:
        r, p = np.corrcoef(combined[col], combined.zscore.fillna(0))[0, 1], 0.0
        from scipy import stats

        r, p = stats.pearsonr(combined[col], combined.zscore.fillna(0))
        out.append({"feature": col, "r": r, "p": p})
    res = pd.DataFrame(out)
    res["q"] = bh_q(res.p.to_numpy())
    print("\n=== curve features vs within-task z-score ===")
    print(res.to_string(index=False))

    print(
        "\n=== most late-blooming runs (curve_late_gain > 0.4, final above task median) ==="
    )
    top = combined[(combined.curve_late_gain > 0.4) & (combined.zscore > 0.5)][
        [
            "task",
            "geometry",
            "update",
            "dynamics",
            "credit",
            "curve_early_slope",
            "curve_late_gain",
            "score",
            "zscore",
        ]
    ]
    print(
        top
        .sort_values("curve_late_gain", ascending=False)
        .head(20)
        .to_string(index=False)
    )

    print("\n=== reversals by axis (mean, n>=10) ===")
    print(
        combined
        .groupby(["axis" if False else "update"])["curve_reversals"]
        .agg(["mean", "size"])
        .query("size >= 10")
        .sort_values("mean", ascending=False)
        .head(12)
        .to_string()
    )


if __name__ == "__main__":
    main()
