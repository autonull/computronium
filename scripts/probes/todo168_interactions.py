"""Interaction, Pareto, and data-sufficiency analysis of TODO167 pairs."""

import pandas as pd


def main() -> None:
    cells = pd.read_parquet("/tmp/opencode/todo168_cells.parquet")
    pairs = pd.read_parquet("/tmp/opencode/todo168_pairs.parquet")

    print("=== axis values: cross-task sign consistency (n>=3 tasks, n>=5 pairs) ===")
    rows = []
    for (axis, value), g in cells.groupby(["axis", "value"]):
        if g.n.sum() < 5 or g.task.nunique() < 3:
            continue
        pos = int((g.mean_gain > 0).sum())
        neg = int((g.mean_gain < 0).sum())
        rows.append({
            "axis": axis,
            "value": value,
            "tasks": g.task.nunique(),
            "pairs": int(g.n.sum()),
            "pos_tasks": pos,
            "neg_tasks": neg,
            "median_margin": float(g.mean_gain.median()),
            "max_task": f"{g.loc[g.mean_gain.idxmax(), 'task']}:{g.mean_gain.max():.1f}",
            "min_task": f"{g.loc[g.mean_gain.idxmin(), 'task']}:{g.mean_gain.min():.1f}",
        })
    het = pd.DataFrame(rows)
    het["consistency"] = het[["pos_tasks", "neg_tasks"]].max(axis=1) / het.tasks
    print(
        het
        .sort_values(["consistency", "tasks"], ascending=False)
        .head(30)
        .to_string(index=False)
    )

    print("\n=== noisy substrate on spiral: all matched rows ===")
    ns = pairs[(pairs["value"] == "noisy") & (pairs.task == "spiral")]
    print(
        ns[
            [
                "version",
                "header_epochs",
                "header_fidelity",
                "seed",
                "gain",
                "raw_diff",
                "score",
                "ref_score",
                "header_kind",
            ]
        ]
        .sort_values(["header_epochs", "header_fidelity", "seed"])
        .to_string(index=False)
    )

    print("\n=== Pareto dominators: gain>0 and energy_efficiency delta>0 ===")
    ee = "m.energy_efficiency"
    pair_ee = pairs[pairs[ee].notna()].copy()
    ref_ee = pair_ee.groupby([
        "task",
        "version",
        "header_epochs",
        "header_fidelity",
        "seed",
    ])[ee].mean()
    idx = pd.MultiIndex.from_frame(
        pair_ee[["task", "version", "header_epochs", "header_fidelity", "seed"]]
    )
    pair_ee["ee_delta"] = pair_ee[ee].to_numpy() - ref_ee.reindex(idx).to_numpy()
    both = (
        pair_ee
        .groupby(["axis", "value", "task"])
        .agg(n=("gain", "size"), gain=("gain", "mean"), ee=("ee_delta", "mean"))
        .reset_index()
    )
    both = both[(both.n >= 3) & (both.gain > 0) & (both.ee > 0)]
    print(both.sort_values("gain", ascending=False).head(20).to_string(index=False))

    print("\n=== data sufficiency of one-axis cells ===")
    print(f"cells: {len(cells)}, pairs: {len(pairs)}")
    for n in (1, 2, 3, 5, 10):
        print(f"  n < {n}: {int((cells.n < n).sum())} cells")
    print(
        "  cells with n>=3 and |mean_gain|<1 margin:",
        int(((cells.n >= 3) & (cells.mean_gain.abs() < 1)).sum()),
    )
    print(
        "  cells with n>=3 and |mean_gain|>=1 margin:",
        int(((cells.n >= 3) & (cells.mean_gain.abs() >= 1)).sum()),
    )
    print("\n=== top under-powered positive leads (n<5, mean_gain>=1 margin) ===")
    lead = cells[(cells.n < 5) & (cells.n >= 2) & (cells.mean_gain >= 1)]
    print(
        lead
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
            ]
        ]
        .head(20)
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()
