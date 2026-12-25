"""Generate the TODO167 Pass 4 continual comparison systems JSONs."""

import json
from pathlib import Path

from computronium.measure.systems import coordinate_for, refusal_for

ARMS = ("euclidean", "elastic_consolidation", "synaptic_intelligence")
TASKS = ("split_mnist", "permuted_mnist")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="results/plan/todo167/continual")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for task in TASKS:
        systems = []
        for update in ARMS:
            axes = {
                "substrate": "digital",
                "geometry": "feedforward",
                "dynamics": "instantaneous",
                "plasticity": "null",
                "credit": "gradient",
                "update": update,
            }
            coordinate = coordinate_for(axes, task, device="cuda")
            assert refusal_for(coordinate, task) is None
            systems.append(coordinate.to_dict())
        (out / f"{task}.json").write_text(
            json.dumps({"systems": systems, "task": task}, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"wrote {out / f'{task}.json'} ({len(systems)} legal arms)")


if __name__ == "__main__":
    main()
