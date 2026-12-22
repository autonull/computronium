#!/usr/bin/env python3
"""Generate confirm system JSONs for TODO166 with best step_size from ladder."""

import json
from pathlib import Path

# Best step_size from spiral ladder (3.16e-3)
BEST_STEP_SIZE = 3.16e-3

# Confirm configurations: (task, treatment, n_max, margin, fresh_seeds_block1, fresh_seeds_block2)
CONFIRMS = [
    # H1a schedule_free confirms
    (
        "digits",
        "schedule_free",
        9,
        0.01,
        [5, 6, 7, 8, 9, 10, 11, 12, 13],
        [14, 15, 16, 17, 18, 19, 20, 21, 22],
    ),
    ("pubmed", "schedule_free", 50, 0.01, list(range(5, 55)), list(range(55, 105))),
    ("breast_cancer", "schedule_free", 5, 0.01, [5, 6, 7, 8, 9], [10, 11, 12, 13, 14]),
    ("wine", "schedule_free", 31, 0.01, list(range(5, 36)), list(range(36, 67))),
    ("char_ngram", "schedule_free", 5, 1.35, [5, 6, 7, 8, 9], [10, 11, 12, 13, 14]),
    ("cora", "schedule_free", 40, 0.01, list(range(5, 45)), list(range(45, 85))),
    # H1b adam confirms
    ("digits", "adam", 5, 0.01, [5, 6, 7, 8, 9], [10, 11, 12, 13, 14]),
    ("char_ngram", "adam", 5, 1.35, [5, 6, 7, 8, 9], [10, 11, 12, 13, 14]),
    # H1b lion confirms
    ("char_ngram", "lion", 5, 1.35, [5, 6, 7, 8, 9], [10, 11, 12, 13, 14]),
]


def load_base_systems(task):
    """Load the base systems from the exploration JSON."""
    plan_dir = Path("results/plan/todo166")
    files = list(plan_dir.glob(f"h1_{task}.json"))
    if not files:
        return None
    with files[0].open(encoding="utf-8") as f:
        data = json.load(f)
    return data["systems"]


def create_confirm_systems(task, treatment, n_max, margin, block1, block2):
    """Create confirm system JSON with best step_size."""
    base_systems = load_base_systems(task)
    if not base_systems:
        return None

    # Find reference and treatment systems
    ref_sys = None
    treat_sys = None
    for sys in base_systems:
        if sys["update"] == "euclidean":
            ref_sys = sys
        elif sys["update"] == treatment:
            treat_sys = sys

    if not ref_sys or not treat_sys:
        return None

    # Update step_size to best from ladder
    ref_sys = ref_sys.copy()
    treat_sys = treat_sys.copy()
    ref_sys["params"] = ref_sys["params"].copy()
    treat_sys["params"] = treat_sys["params"].copy()
    treat_sys["params"]["update.step_size"] = BEST_STEP_SIZE

    systems = [ref_sys, treat_sys]

    # Format confirm_seeds as "block1;block2"
    confirm_seeds = f"{','.join(map(str, block1))};{','.join(map(str, block2))}"

    return {
        "systems": systems,
        "confirm_seeds": confirm_seeds,
        "n_max": n_max,
        "margin": margin,
    }


def main():
    out_dir = Path("results/plan/todo166/confirm")
    out_dir.mkdir(parents=True, exist_ok=True)

    for task, treatment, n_max, margin, block1, block2 in CONFIRMS:
        confirm = create_confirm_systems(task, treatment, n_max, margin, block1, block2)
        if confirm:
            fname = f"confirm_{task}_{treatment}.json"
            with Path(out_dir / fname).open("w", encoding="utf-8") as f:
                json.dump(confirm, f, indent=2)
            print(
                f"Created {fname}: n_max={n_max}, margin={margin}, seeds={confirm['confirm_seeds'][:80]}..."
            )
        else:
            print(f"FAILED: {task} {treatment}")


if __name__ == "__main__":
    main()
