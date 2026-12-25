"""High-dimensional descriptor analysis over matched pairs in TODO167 store.

For every paired one-axis row, computes the difference of each dense physical
metric against its matched reference row, residualizes by task, and ranks
descriptors by correlation with paired performance gain. Also fits PCA on the
descriptor-delta matrix to expose latent regimes.

Reads ``/tmp/opencode/todo168_rows.parquet`` and
``/tmp/opencode/todo168_pairs.parquet``.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.decomposition import PCA

sys.path.insert(0, str(Path(__file__).parent))
from todo168_effect_mining import bh_q

KEY = ["task", "version", "header_epochs", "header_fidelity", "seed"]


def main() -> None:
    df = pd.read_parquet("/tmp/opencode/todo168_rows.parquet")
    pairs = pd.read_parquet("/tmp/opencode/todo168_pairs.parquet")
    mcols = [c for c in df.columns if c.startswith("m.")]
    dense = [c for c in mcols if df[c].notna().mean() >= 0.5]
    ok = df[df.status == "ok"].copy()
    ref = ok.groupby(KEY)[dense].mean()
    idx = pd.MultiIndex.from_frame(pairs[KEY])
    deltas = pairs[dense].to_numpy() - ref.reindex(idx)[dense].to_numpy()
    delta_df = pd.DataFrame(deltas, columns=dense, index=pairs.index)
    # Residualize by task so cross-task scale differences cannot drive signals.
    y = pairs["gain_margin"].to_numpy()
    y_res = y - pairs.groupby("task")["gain_margin"].transform("mean").to_numpy()
    out = []
    for col in dense:
        x = delta_df[col].to_numpy()
        x = np.nan_to_num(x, nan=0.0)
        x_res = (
            x
            - pd
            .Series(x)
            .groupby(pairs["task"].to_numpy())
            .transform("mean")
            .to_numpy()
        )
        if np.std(x_res) < 1e-12:
            continue
        r, p = stats.pearsonr(x_res, y_res)
        out.append({
            "descriptor": col[2:],
            "r": r,
            "p": p,
            "nonzero": float(np.mean(np.abs(x) > 1e-12)),
        })
    res = pd.DataFrame(out)
    res["q"] = bh_q(res.p.to_numpy())
    print(
        f"=== descriptor deltas vs paired gain (task-residualized, n={len(pairs)}) ==="
    )
    print(
        res
        .reindex(res.r.abs().sort_values(ascending=False).index)
        .head(25)
        .to_string(index=False)
    )

    # PCA on standardized descriptor deltas (drop near-constant columns).
    X = delta_df.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    X = X.loc[:, X.std() > 1e-9]
    Xz = (X - X.mean()) / X.std()
    pca = PCA(n_components=8, random_state=0).fit(Xz)
    scores = pca.transform(Xz)
    print("\n=== PCA on descriptor deltas ===")
    print("explained variance ratio:", np.round(pca.explained_variance_ratio_, 4))
    for k in range(4):
        load = pd.Series(pca.components_[k], index=X.columns)
        top = pd.concat([load.nlargest(4), load.nsmallest(4)])
        r, p = stats.pearsonr(scores[:, k], y_res)
        print(
            f"PC{k + 1} (r={r:+.3f}, p={p:.2g}): "
            + ", ".join(f"{i}:{v:+.2f}" for i, v in top.items())
        )


if __name__ == "__main__":
    main()
