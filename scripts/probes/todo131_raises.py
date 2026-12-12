"""TODO131 W2: reproduce one error cause and name the raise behind it.

A cell records the message, not the frame: ``run_cell`` wraps the trainer's
exception in ``EvaluationError`` with the cause chained, so the store keeps
``Training failed: <msg>``. This probe spends one cell at the same box in
process and prints the chained traceback, which is what a fix needs. It
informed ``docs/pilot/todo131/W2.md``.

    uv run python scripts/probes/todo131_raises.py \\
        --store results/lab/todo130/v1.sqlite3 --task char_ngram \\
        --key 135fe0a30e8c49e0
"""

from __future__ import annotations

import argparse
import json
import traceback
from pathlib import Path

from computronium.lab.cell import CellSpec
from computronium.lab.store import Store


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="TODO131 W2: one error cause")
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--seed", type=int, default=0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    rows = [
        result
        for result in Store(args.store).results(task=args.task)
        if result.spec.box.key().startswith(args.key) and result.status == "error"
    ]
    if not rows:
        print(f"no error box {args.key!r} at {args.task}")
        return 1
    box = rows[0].spec.box
    spec = CellSpec(
        box=box,
        task=args.task,
        seed=args.seed,
        epochs=args.epochs,
        threads=1,
        device="cpu",
        heartbeat_path=None,
    )
    print(json.dumps(box.to_dict(), indent=2), flush=True)
    from computronium.lab.cell import _coordinate, _schedule

    from computronium.experiment.kernel.evaluate import evaluate_cell

    try:
        evaluate_cell(_coordinate(spec), _schedule(spec))
    except Exception:  # ruff: ignore[blind-except] - the raise is the probe's output
        traceback.print_exc()
        return 1
    print("the cell ran; no raise")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
