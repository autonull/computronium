"""Deduplicate repeated measurements and re-rank axis effects.

The store contains repeated (task, seed, coordinate) rows across versions and
batches; naive row counts inflate n. Collapse to unique
(axis, value, task, version, epochs, fidelity, seed) differences before
computing effects, and report task-level consistency and power.
"""

import numpy as np
import pandas as pd
from scipy import stats
from todo168_effect_mining import bh_q

KEY = ["task", "version", "header_epochs", "header_fidelity", "seed"]


def main() -> None:
    pairs = pd.read_parquet("/tmp/opencode/todo168_pairs.parquet")
    cols = [
        "axis",
        "value",
        "task",
        "version",
        "header_epochs",
        "header_fidelity",
        "seed",
        "metric",
        "direction",
        "gain",
        "raw_diff",
        "margin",
        "gain_margin",
        "score",
        "ref_score",
    ]
    dedup = pairs[cols].drop_duplicates(["axis", "value", *KEY]).copy()
    print(f"raw pairs {len(pairs)} -> unique design points {len(dedup)}")
    cells = (
        dedup
        .groupby(["axis", "value", "task", "metric", "direction"])
        .agg(
            n=("gain_margin", "size"),
            mean_margin=("gain_margin", "mean"),
            raw_gain=("raw_diff", "mean"),
            sd=("gain_margin", "std"),
            margin=("margin", "first"),
            versions=("version", "nunique"),
            epochs=("header_epochs", lambda s: tuple(sorted(set(s)))),
            fidelity=("header_fidelity", lambda s: tuple(sorted(set(s)))),
        )
        .reset_index()
    )
    cells["se"] = cells.sd / np.sqrt(cells.n)
    cells["t"] = cells.mean_margin / cells.se.replace(0, np.nan)
    cells["p"] = 2 * stats.t.sf(np.abs(cells.t), df=np.maximum(cells.n - 1, 1))
    cells["q"] = bh_q(cells.p.to_numpy())
    cells["lo"] = cells.mean_margin - 2 * cells.se
    cells["hi"] = cells.mean_margin + 2 * cells.se

    print("\n=== deduplicated positive effects (n>=3, q<0.05) ===")
    pos = cells[(cells.n >= 3) & (cells.q < 0.05) & (cells.mean_margin > 0)]
    print(
        pos
        .sort_values("mean_margin", ascending=False)[
            [
                "axis",
                "value",
                "task",
                "metric",
                "n",
                "raw_gain",
                "mean_margin",
                "lo",
                "hi",
                "q",
                "versions",
            ]
        ]
        .head(25)
        .to_string(index=False)
    )
    print("\n=== deduplicated negative effects (n>=3, q<0.05, margin units) ===")
    neg = cells[(cells.n >= 3) & (cells.q < 0.05) & (cells.mean_margin < 0)]
    print(
        neg
        .sort_values("mean_margin")[
            [
                "axis",
                "value",
                "task",
                "metric",
                "n",
                "raw_gain",
                "mean_margin",
                "lo",
                "hi",
                "q",
                "versions",
            ]
        ]
        .head(20)
        .to_string(index=False)
    )
    print("\n=== adafactor across tasks (dedup) ===")
    print(
        cells[(cells["value"] == "adafactor")][
            [
                "task",
                "metric",
                "n",
                "raw_gain",
                "mean_margin",
                "lo",
                "hi",
                "versions",
                "epochs",
                "fidelity",
            ]
        ]
        .sort_values("mean_margin", ascending=False)
        .to_string(index=False)
    )
    print("\n=== attention across tasks (dedup) ===")
    print(
        cells[(cells["value"] == "attention")][
            [
                "task",
                "metric",
                "n",
                "raw_gain",
                "mean_margin",
                "lo",
                "hi",
                "versions",
                "epochs",
                "fidelity",
            ]
        ]
        .sort_values("mean_margin", ascending=False)
        .to_string(index=False)
    )
    cells.to_parquet("/tmp/opencode/todo168_cells_dedup.parquet", index=False)


if __name__ == "__main__":
    main()
