"""SEC-08: repeated seed 0 is one design point, never eight."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.measure.batch import ExperimentBatch, Result
from scripts.todo168_analyze import load

if TYPE_CHECKING:
    from pathlib import Path


def test_dedup_collapses_repeated_seed(tmp_path: Path) -> None:
    header = {
        "question": "noisy/spiral",
        "proposed_by": "todo168",
        "kind": "explore",
        "seeds": [0],
        "declared": {"systems": []},
        "tasks": ["spiral"],
        "epochs": 10,
        "fidelity": "L1",
        "max_results": 8,
    }
    with ExperimentBatch.create(tmp_path / "spiral.sqlite3", header) as batch:
        for _ in range(8):
            batch.append(
                Result(
                    key="noisy-spiral-0",
                    system={"credit": "noisy"},
                    system_hash="noisy-hash",
                    task="spiral",
                    seed=0,
                    status="ok",
                    metric="val_acc",
                    metrics={"val_acc": 0.631},
                    bar=0.5,
                    direction="maximize",
                )
            )
    rows = load(tmp_path)
    assert len(rows) == 1
    assert rows[0]["seed"] == 0
