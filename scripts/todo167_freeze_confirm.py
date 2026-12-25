"""Freeze all TODO167 lead-confirm headers before the first confirm seed runs."""

import argparse
import json
from pathlib import Path

from computronium.measure.batch import ExperimentBatch, current_code_version
from computronium.measure.claims import freeze_confirm
from computronium.measure.systems import Coordinate, reference_system


def _load(
    path: Path, seeds: str | None
) -> tuple[list[Coordinate], str, list[list[int]], float, str]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    task = str(raw["task"])
    systems = [Coordinate.from_dict(s) for s in raw["systems"]]
    reference = reference_system(task)
    ordered = [s for s in systems if s.cell_key() != reference.cell_key()]
    ordered.append(reference)
    raw_seeds = seeds or str(raw["confirm_seeds"])
    lists = [[int(s) for s in part.split(",")] for part in raw_seeds.split(";")]
    return ordered, task, lists, float(raw["margin"]), str(raw["hypothesis_id"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="results/plan/todo167/confirm")
    parser.add_argument("--results-dir", default="results/exp")
    parser.add_argument("--seeds", default=None)
    parser.add_argument("--suffix", default="")
    parser.add_argument("--ids", default="")
    args = parser.parse_args()
    out = Path(args.out)
    results = Path(args.results_dir)
    epoch, fidelity = 10, "L1"
    version = current_code_version()
    wanted = set(args.ids.split(",")) if args.ids else None
    for path in sorted(out.glob("confirm_*.json")):
        systems, task, lists, margin, hypothesis = _load(path, args.seeds)
        if wanted is not None and hypothesis not in wanted:
            continue
        header = {
            "question": f"confirm {task}",
            "proposed_by": "measure",
            "kind": "confirm",
            "declared": {"systems": [s.to_dict() for s in systems]},
            "tasks": [task],
            "epochs": epoch,
            "fidelity": fidelity,
            "max_results": len(systems) * sum(len(one) for one in lists),
            "confirm": freeze_confirm(
                task, systems, lists, margin=margin, tuning_factor=1.0
            ),
            "hypothesis_id": hypothesis,
            "code_version": version,
        }
        batch = results / f"todo167-confirm-{hypothesis.lower()}{args.suffix}.sqlite3"
        ExperimentBatch.create(batch, header)
        print(f"frozen {hypothesis}: {batch} ({header['max_results']} rows, {version})")


if __name__ == "__main__":
    main()
