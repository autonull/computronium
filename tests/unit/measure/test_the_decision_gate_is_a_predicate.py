"""Lock: `report --gate decision` is a predicate, not a sentence.

The gate answers one question with an exit code: has the confirm batch's
interval cleared its margin? A claim that the boundary decided exits 0; a
batch that has not decided, and a batch with no confirm at all, exit 1.

The exit code is read from the same interval the verdict reads, so a gate
that says "decided" and a verdict that says "descriptive" cannot disagree
about what the data did.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from computronium.experiment.schema.coordinate import DEFAULT_AXES, Coordinate
from computronium.measure.batch import ExperimentBatch, Result
from computronium.measure.claims import freeze_confirm
from computronium.measure.cli import main

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

_SEEDS = [list(range(10, 15)), list(range(20, 25))]


@pytest.fixture(scope="module")
def systems() -> tuple[Coordinate, Coordinate]:
    reference = Coordinate(**DEFAULT_AXES, params={})
    treatment = Coordinate(**{**DEFAULT_AXES, "plasticity": "hebbian"}, params={})
    return treatment, reference


def _row(system: Coordinate, seed: int, value: float) -> Result:
    return Result(
        key=f"{system.cell_key()}-{seed}",
        system=system.to_dict(),
        system_hash=system.cell_key(),
        task="xor",
        seed=seed,
        status="ok",
        metric="val_acc",
        metrics={"val_acc": value, "train_loss": 0.5},
        bar=0.5,
        curve=({"train_loss": 1.0}, {"train_loss": 0.5}),
        epochs_run=2,
        param_count=10,
    )


def _confirm_batch(
    path: Path,
    systems: tuple[Coordinate, Coordinate],
    effect: float,
    spread: float,
) -> Path:
    treatment, reference = systems
    header: dict[str, object] = {
        "kind": "confirm",
        "question": "decision gate",
        "proposed_by": "test",
        "tasks": ["xor"],
        "epochs": 2,
        "fidelity": "L1",
        "max_results": 20,
        "declared": {"systems": [c.to_dict() for c in (treatment, reference)]},
        "confirm": freeze_confirm(
            "xor", [treatment, reference], _SEEDS, tuning_results=[10, 10]
        ),
    }
    batch = ExperimentBatch.create(path, header)
    rows: Sequence[Result] = [
        _row(
            coordinate,
            seed,
            0.60
            + (
                effect + spread * ((seed % 7) - 3) / 3
                if coordinate is treatment
                else 0.0
            ),
        )
        for coordinate in (treatment, reference)
        for seeds in _SEEDS
        for seed in seeds
    ]
    for row in rows:
        batch.append(row)
    batch.close()
    return path


def _gate(path: Path) -> int:
    return main([
        "report",
        "--batch",
        str(path),
        "--gate",
        "decision",
        "--format",
        "json",
        "--out",
        str(path.with_suffix(".json")),
    ])


def test_a_decided_interval_exits_zero(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    """The interval cleared the margin: the batch has decided."""
    path = _confirm_batch(tmp_path / "a-decided.sqlite3", systems, 0.30, 0.002)
    assert _gate(path) == 0


def test_an_undecided_interval_exits_one(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    """The interval straddles the margin: the batch has not decided yet."""
    path = _confirm_batch(tmp_path / "a-null.sqlite3", systems, 0.0, 0.04)
    assert _gate(path) == 1


def test_a_batch_without_a_confirm_exits_one(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    """No confirm header, no interval: the gate refuses to pass it."""
    treatment, _reference = systems
    header = {
        "kind": "explore",
        "question": "no confirm here",
        "proposed_by": "test",
        "tasks": ["xor"],
        "seeds": [0, 1],
        "epochs": 1,
        "fidelity": "L1",
        "max_results": 10,
        "declared": {"systems": []},
    }
    path = tmp_path / "an-explore.sqlite3"
    batch = ExperimentBatch.create(path, header)
    batch.append(_row(treatment, 0, 0.9))
    batch.close()
    assert _gate(path) == 1


def test_the_gate_reads_the_interval_the_verdict_reads(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    """Decided is a property of the boundary, not of a passed check."""
    path = _confirm_batch(tmp_path / "a-decided.sqlite3", systems, 0.30, 0.002)
    report = path.with_suffix(".json")
    assert _gate(path) == 0
    import json

    claims = cast("list[dict[str, object]]", json.loads(report.read_text())["claims"])
    claim = claims[0]
    assert claim["decided"] is True
    assert claim["side"] == "claim"
