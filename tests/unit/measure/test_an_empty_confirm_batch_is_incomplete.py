"""An empty confirm batch is incomplete, not a crash.

A confirm batch whose rows were all killed by the machine still has a frozen
header and no successful pair. The claim reader must report it incomplete
instead of reading a missing interval as a key error.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.measure.batch import ExperimentBatch, scan_batches
from computronium.measure.claims import evaluate_claims, freeze_confirm
from computronium.measure.systems import one_axis_systems, reference_system

if TYPE_CHECKING:
    from pathlib import Path


def test_an_empty_confirm_batch_is_incomplete_not_a_crash(tmp_path: Path) -> None:
    reference = reference_system("xor", device="cpu")
    treatment = one_axis_systems("xor", reference, legal_only=True, device="cpu")[1]
    confirm = freeze_confirm("xor", [treatment, reference], [[0, 1, 2], [3, 4, 5]])
    header: dict[str, object] = {
        "question": "empty confirm",
        "proposed_by": "test",
        "kind": "confirm",
        "declared": {"systems": [treatment.to_dict(), reference.to_dict()]},
        "tasks": ["xor"],
        "epochs": 4,
        "fidelity": "L1",
        "max_results": 12,
        "confirm": confirm,
    }
    batch = ExperimentBatch.create(tmp_path / "confirm.sqlite3", header, version="v1")
    batch.close()

    claims = evaluate_claims(scan_batches(tmp_path))

    assert len(claims) == 1
    assert claims[0]["verdict"] == "incomplete"
    assert claims[0]["n"] == 0
    assert claims[0]["effect"] is None
