#!/usr/bin/env python3
"""Generate all system JSONs for TODO166 from reference_system + arm.

This script builds every config for the plan using the ontology harness.
Never hand-write a coordinate; this script is the single source.
"""

from __future__ import annotations

import json
from pathlib import Path

from computronium.experiment.schema.coordinate import Coordinate
from computronium.measure.systems import (
    arm,
    reference_system,
    refusal_for,
)

PANEL_A_TASKS = [
    "mnist",
    "digits",
    "pubmed",
    "proteins",
    "breast_cancer",
    "wine",
    "xor",
    "char_ngram",
]

PANEL_B_TASKS = [
    "copy_task",
    "spiral",
    "pendulum_state",
    "split_mnist",
]

ANCHOR_TASK = "cora"  # schedule_free anchor (reference below bar)

ALL_PANEL_TASKS = PANEL_A_TASKS + PANEL_B_TASKS + [ANCHOR_TASK]

# Update rules to test in H1
H1_UPDATES = ["schedule_free", "adam", "lion"]
H1_REFERENCE = "euclidean"

# Credit rules to test in H2
H2_CREDITS = [
    "forward_tangent",
    "local_goodness",
    "pepita",
    "random_projections",
    "thermodynamic_contrast",
]
H2_REFERENCE = "gradient"

# Substrate rules to test in H3
H3_SUBSTRATES = ["noisy", "ternary", "sparse"]
H3_EXT_SUBSTRATES = ["analog", "memristive", "optical", "quantum"]
H3_REFERENCE = "digital"

# Dynamics rules to test in H4
H4_DYNAMICS = ["energy_minimization", "lazy"]
H4_REFERENCE = "instantaneous"

# Geometry alternatives to test in H5 (per task)
H5_GEOMETRIES: dict[str, list[str]] = {
    "mnist": ["conv", "attention", "recurrent", "tile"],
    "char_ngram": ["attention", "recurrent", "ntm"],
    "copy_task": ["recurrent", "attention", "ntm"],
    "breast_cancer": ["attention", "recurrent"],
    "pubmed": ["graph"],  # already reference
    "proteins": ["graph"],  # already reference
}

# Plasticity rules to test in H6
H6_PLASTICITIES = ["closed_form_ridge", "fast_weights", "routing"]
H6_REFERENCE = "null"

# Energy-minimization explicit params (binding rule)
EM_PARAMS = {
    "dynamics.max_steps": 10,
    "dynamics.convergence_threshold": 0.001,
    "dynamics.convergence_start": 5,
    "dynamics.step_size": 0.1,
}

# Ladder points for update.step_size (H1)
UPDATE_STEP_LADDER = [1e-5, 3.16e-3, 1.0]

# Substrate noise ladder (H3)
SUBSTRATE_NOISE_LADDER = [0.05, 0.1, 0.5]

# Dynamics convergence_threshold ladder (H4)
DYNAMICS_CT_LADDER = [1e-3, 3.16e-3, 1e-2]


def _system_to_dict(system: Coordinate) -> dict:
    """Convert Coordinate to dict for JSON serialization."""
    return {
        "update": system.update,
        "credit": system.credit,
        "substrate": system.substrate,
        "dynamics": system.dynamics,
        "geometry": system.geometry,
        "plasticity": system.plasticity,
        "params": system.params,
    }


def _write_systems(path: Path, systems: list[Coordinate], task: str | None = None):
    """Write systems to JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, object] = {"systems": [_system_to_dict(s) for s in systems]}
    if task:
        data["task"] = task
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"  Wrote {len(systems)} systems to {path}")


def _check_legality(
    systems: list[Coordinate], task: str, label: str
) -> list[Coordinate]:
    """Filter and report legal/illegal systems."""
    legal = []
    for s in systems:
        refusal = refusal_for(s, task)
        if refusal is None:
            legal.append(s)
        else:
            print(f"    REFUSED ({label}): {s.cell_key()} -> {refusal}")
    return legal


def generate_h1_ladder(out_dir: Path):
    """H1a: Update rule ladder on spiral (cheap task)."""
    task = "spiral"
    ref = reference_system(task)
    print(f"H1 Ladder on {task}: reference = {ref.cell_key()}")

    systems = [ref]
    # Euclidean at its default
    euclid = arm(ref, "update", H1_REFERENCE)
    systems.append(euclid)

    for update in H1_UPDATES:
        # Default params
        default_sys = arm(ref, "update", update)
        systems.append(default_sys)
        # 3-point ladder on step_size
        for step in UPDATE_STEP_LADDER:
            ladder_sys = arm(ref, "update", update)
            ladder_sys = Coordinate(
                **{
                    ax: getattr(ladder_sys, ax)
                    for ax in Coordinate.__dataclass_fields__
                    if ax != "params"
                },
                params={**ladder_sys.params, "update.step_size": step},
            )
            systems.append(ladder_sys)

    legal = _check_legality(systems, task, "H1_ladder")
    _write_systems(out_dir / "h1_ladder.json", legal, task)


def generate_h1_panel_a(out_dir: Path):
    """H1b: Panel A exploration (8 tasks + cora anchor)."""
    for task in [*PANEL_A_TASKS, ANCHOR_TASK]:
        ref = reference_system(task)
        systems = [ref]
        for update in [H1_REFERENCE, *H1_UPDATES]:
            sys = arm(ref, "update", update)
            systems.append(sys)

        legal = _check_legality(systems, task, f"H1_{task}")
        _write_systems(out_dir / f"h1_{task}.json", legal, task)


def generate_h2_ladder(out_dir: Path):
    """H2: Credit rule ladders on spiral."""
    task = "spiral"
    ref = reference_system(task)
    print(f"H2 Ladder on {task}: reference = {ref.cell_key()}")

    systems = [ref]

    # Credit tuning knobs
    credit_knobs = {
        "forward_tangent": ("credit.estimator_samples", [4, 8, 16]),
        "local_goodness": ("credit.feedback_scale", [0.001, 0.01, 0.1]),
        "pepita": ("credit.gamma", [0.01, 0.05, 0.2]),
        "random_projections": ("credit.feedback_scale", [0.001, 0.01, 0.1]),
        "thermodynamic_contrast": ("credit.beta", [0.25, 0.5, 1.0]),
    }

    # Gradient reference
    grad = arm(ref, "credit", H2_REFERENCE)
    systems.append(grad)

    for credit in H2_CREDITS:
        default_sys = arm(ref, "credit", credit)
        systems.append(default_sys)
        knob_name, points = credit_knobs.get(credit, (None, []))
        if knob_name:
            for val in points:
                ladder_sys = Coordinate(
                    **{
                        ax: getattr(default_sys, ax)
                        for ax in Coordinate.__dataclass_fields__
                        if ax != "params"
                    },
                    params={**default_sys.params, knob_name: val},
                )
                systems.append(ladder_sys)

    legal = _check_legality(systems, task, "H2_ladder")
    _write_systems(out_dir / "h2_ladder.json", legal, task)


def generate_h2_reduced_panel(out_dir: Path):
    """H2: Reduced panel exploration."""
    reduced_tasks = ["mnist", "digits", "pubmed", "breast_cancer", "xor", "char_ngram"]

    for task in reduced_tasks:
        ref = reference_system(task)
        systems = [ref]

        # Check which credits are legal on this task
        for credit in [H2_REFERENCE, *H2_CREDITS]:
            sys = arm(ref, "credit", credit)
            systems.append(sys)

        legal = _check_legality(systems, task, f"H2_{task}")
        _write_systems(out_dir / f"h2_{task}.json", legal, task)


def generate_h3_ladder(out_dir: Path):
    """H3: Substrate ladder on spiral."""
    task = "spiral"
    ref = reference_system(task)
    print(f"H3 Ladder on {task}: reference = {ref.cell_key()}")

    systems = [ref]

    # Digital reference
    digital = arm(ref, "substrate", H3_REFERENCE)
    systems.append(digital)

    for substrate in H3_SUBSTRATES:
        default_sys = arm(ref, "substrate", substrate)
        systems.append(default_sys)
        for noise in SUBSTRATE_NOISE_LADDER:
            ladder_sys = Coordinate(
                **{
                    ax: getattr(default_sys, ax)
                    for ax in Coordinate.__dataclass_fields__
                    if ax != "params"
                },
                params={**default_sys.params, "substrate.noise_level": noise},
            )
            systems.append(ladder_sys)

    legal = _check_legality(systems, task, "H3_ladder")
    _write_systems(out_dir / "h3_ladder.json", legal, task)


def generate_h3_main_panel(out_dir: Path):
    """H3: Main panel (6 tasks) substrate exploration."""
    main_tasks = ["mnist", "digits", "pubmed", "breast_cancer", "xor", "char_ngram"]

    for task in main_tasks:
        ref = reference_system(task)
        systems = [ref]

        for substrate in [H3_REFERENCE, *H3_SUBSTRATES]:
            sys = arm(ref, "substrate", substrate)
            systems.append(sys)

        legal = _check_legality(systems, task, f"H3_{task}")
        _write_systems(out_dir / f"h3_{task}.json", legal, task)


def generate_h3_extension(out_dir: Path):
    """H3: Extension substrates on 3 tasks."""
    ext_tasks = ["mnist", "breast_cancer", "spiral"]

    for task in ext_tasks:
        ref = reference_system(task)
        systems = [ref]

        for substrate in [H3_REFERENCE, *H3_EXT_SUBSTRATES]:
            sys = arm(ref, "substrate", substrate)
            systems.append(sys)

        legal = _check_legality(systems, task, f"H3ext_{task}")
        _write_systems(out_dir / f"h3ext_{task}.json", legal, task)


def generate_h4_ladder(out_dir: Path):
    """H4: Dynamics ladder on spiral (explicit energy-min knobs)."""
    task = "spiral"
    ref = reference_system(task)
    print(f"H4 Ladder on {task}: reference = {ref.cell_key()}")

    systems = [ref]

    # Instantaneous reference
    inst = arm(ref, "dynamics", H4_REFERENCE)
    systems.append(inst)

    for dynamics in H4_DYNAMICS:
        # Default with explicit energy-min params
        default_sys = arm(ref, "dynamics", dynamics)
        params = {**default_sys.params, **EM_PARAMS}
        default_sys = Coordinate(
            **{
                ax: getattr(default_sys, ax)
                for ax in Coordinate.__dataclass_fields__
                if ax != "params"
            },
            params=params,
        )
        systems.append(default_sys)

        # Ladder on convergence_threshold
        for ct in DYNAMICS_CT_LADDER:
            ladder_sys = Coordinate(
                **{
                    ax: getattr(default_sys, ax)
                    for ax in Coordinate.__dataclass_fields__
                    if ax != "params"
                },
                params={**params, "dynamics.convergence_threshold": ct},
            )
            systems.append(ladder_sys)

    legal = _check_legality(systems, task, "H4_ladder")
    _write_systems(out_dir / "h4_ladder.json", legal, task)


def generate_h4_panel(out_dir: Path):
    """H4: Panel exploration (6 tasks)."""
    panel_tasks = ["mnist", "digits", "pubmed", "breast_cancer", "xor", "char_ngram"]

    for task in panel_tasks:
        ref = reference_system(task)
        systems = [ref]

        # Reference + best energy_minimization + lazy
        for dynamics in [H4_REFERENCE, *H4_DYNAMICS]:
            sys = arm(ref, "dynamics", dynamics)
            if dynamics in H4_DYNAMICS:
                # Apply explicit energy-min params
                params = {**sys.params, **EM_PARAMS}
                sys = Coordinate(
                    **{
                        ax: getattr(sys, ax)
                        for ax in Coordinate.__dataclass_fields__
                        if ax != "params"
                    },
                    params=params,
                )
            systems.append(sys)

        legal = _check_legality(systems, task, f"H4_{task}")
        _write_systems(out_dir / f"h4_{task}.json", legal, task)


def generate_h5_panel(out_dir: Path):
    """H5: Geometry alternatives."""
    for task, geometries in H5_GEOMETRIES.items():
        if task not in ALL_PANEL_TASKS:
            continue
        ref = reference_system(task)
        systems = [ref]

        for geom in geometries:
            sys = arm(ref, "geometry", geom)
            systems.append(sys)

        legal = _check_legality(systems, task, f"H5_{task}")
        _write_systems(out_dir / f"h5_{task}.json", legal, task)


def generate_h6_panel(out_dir: Path):
    """H6: Plasticity rules."""
    panel_tasks = ["mnist", "breast_cancer", "char_ngram"]

    for task in panel_tasks:
        ref = reference_system(task)
        systems = [ref]

        for plasticity in [H6_REFERENCE, *H6_PLASTICITIES]:
            sys = arm(ref, "plasticity", plasticity)
            systems.append(sys)

        legal = _check_legality(systems, task, f"H6_{task}")
        _write_systems(out_dir / f"h6_{task}.json", legal, task)


def generate_h7_factorial(out_dir: Path):
    """H7: Factorial composition (best update × best credit × best substrate).

    For now, use declared defaults since we don't know the best yet.
    This will be updated after Pass 1-3 results.
    """
    tasks = ["mnist", "pubmed"]

    for task in tasks:
        ref = reference_system(task)
        systems = []

        # 2x2x2 factorial: update x credit x substrate
        # Using defaults for now; will refine after earlier passes
        updates = [H1_REFERENCE, "schedule_free"]  # euclidean vs best update
        credits = [H2_REFERENCE, "forward_tangent"]  # gradient vs best credit
        substrates = [H3_REFERENCE, "noisy"]  # digital vs best substrate

        for update in updates:
            for credit in credits:
                for substrate in substrates:
                    sys = ref
                    sys = arm(sys, "update", update)
                    sys = arm(sys, "credit", credit)
                    sys = arm(sys, "substrate", substrate)
                    systems.append(sys)

        legal = _check_legality(systems, task, f"H7_{task}")
        _write_systems(out_dir / f"h7_{task}.json", legal, task)


def generate_h7_trajectories(out_dir: Path):
    """H7: Energy trajectories (mnist, pubmed x 3 updates x 3 seeds = 18 rows)."""
    tasks = ["mnist", "pubmed"]
    updates = ["euclidean", "adam", "schedule_free"]

    for task in tasks:
        ref = reference_system(task)
        systems = []

        for update in updates:
            sys = arm(ref, "update", update)
            systems.append(sys)

        legal = _check_legality(systems, task, f"H7traj_{task}")
        _write_systems(out_dir / f"h7traj_{task}.json", legal, task)


def generate_c1_continual(out_dir: Path):
    """C1: Continual learning on split_mnist."""
    task = "split_mnist"
    ref = reference_system(task)
    systems = []

    for update in ["euclidean", "elastic_consolidation"]:
        sys = arm(ref, "update", update)
        systems.append(sys)

    legal = _check_legality(systems, task, "C1")
    _write_systems(out_dir / "c1_split_mnist.json", legal, task)


def generate_cell_plan(out_dir: Path):
    """Generate cell_plan.json declaring all campaign cells for the plan gate."""
    cells = []

    # H1 ladder + Panel A + cora
    cells.append({
        "task": "spiral",
        "systems_file": "h1_ladder.json",
        "kind": "explore",
    })
    for task in [*PANEL_A_TASKS, ANCHOR_TASK]:
        cells.append({
            "task": task,
            "systems_file": f"h1_{task}.json",
            "kind": "explore",
        })

    # H2 ladder + reduced panel
    cells.append({
        "task": "spiral",
        "systems_file": "h2_ladder.json",
        "kind": "explore",
    })
    for task in ["mnist", "digits", "pubmed", "breast_cancer", "xor", "char_ngram"]:
        cells.append({
            "task": task,
            "systems_file": f"h2_{task}.json",
            "kind": "explore",
        })

    # H3 ladder + main + extension
    cells.append({
        "task": "spiral",
        "systems_file": "h3_ladder.json",
        "kind": "explore",
    })
    for task in ["mnist", "digits", "pubmed", "breast_cancer", "xor", "char_ngram"]:
        cells.append({
            "task": task,
            "systems_file": f"h3_{task}.json",
            "kind": "explore",
        })
    for task in ["mnist", "breast_cancer", "spiral"]:
        cells.append({
            "task": task,
            "systems_file": f"h3ext_{task}.json",
            "kind": "explore",
        })

    # H4 ladder + panel
    cells.append({
        "task": "spiral",
        "systems_file": "h4_ladder.json",
        "kind": "explore",
    })
    for task in ["mnist", "digits", "pubmed", "breast_cancer", "xor", "char_ngram"]:
        cells.append({
            "task": task,
            "systems_file": f"h4_{task}.json",
            "kind": "explore",
        })

    # H5 panel
    for task in ["mnist", "char_ngram", "copy_task", "breast_cancer"]:
        cells.append({
            "task": task,
            "systems_file": f"h5_{task}.json",
            "kind": "explore",
        })

    # H6 panel
    for task in ["mnist", "breast_cancer", "char_ngram"]:
        cells.append({
            "task": task,
            "systems_file": f"h6_{task}.json",
            "kind": "explore",
        })

    # H7 factorial + trajectories
    for task in ["mnist", "pubmed"]:
        cells.append({
            "task": task,
            "systems_file": f"h7_{task}.json",
            "kind": "explore",
        })
        cells.append({
            "task": task,
            "systems_file": f"h7traj_{task}.json",
            "kind": "explore",
        })

    # C1 continual
    cells.append({
        "task": "split_mnist",
        "systems_file": "c1_split_mnist.json",
        "kind": "explore",
    })

    path = out_dir / "cell_plan.json"
    path.write_text(json.dumps({"cells": cells}, indent=2))
    print(f"  Wrote cell plan with {len(cells)} cells to {path}")


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Generate TODO166 system JSONs")
    parser.add_argument("--out", type=Path, default=Path("results/plan/todo166"))
    args = parser.parse_args()

    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Generating TODO166 system JSONs...")
    print(f"Output directory: {out_dir}")

    generate_h1_ladder(out_dir)
    generate_h1_panel_a(out_dir)
    generate_h2_ladder(out_dir)
    generate_h2_reduced_panel(out_dir)
    generate_h3_ladder(out_dir)
    generate_h3_main_panel(out_dir)
    generate_h3_extension(out_dir)
    generate_h4_ladder(out_dir)
    generate_h4_panel(out_dir)
    generate_h5_panel(out_dir)
    generate_h6_panel(out_dir)
    generate_h7_factorial(out_dir)
    generate_h7_trajectories(out_dir)
    generate_c1_continual(out_dir)
    generate_cell_plan(out_dir)

    print("\nDone generating all system JSONs.")


if __name__ == "__main__":
    main()
