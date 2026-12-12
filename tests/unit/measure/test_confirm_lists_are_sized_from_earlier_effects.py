"""Confirm list sizes come from earlier paired effects, before the freeze.

Sizing is pre-freeze and exploratory: paired diffs already measured for
the pair go through the group-sequential rule, a stopped rule sizes its
lists to the stop point (house floor applied), an undecided rule plans
the full look budget, and no paired diffs keep the floor. The frozen
lists stay fixed-count — sizing chooses their length before anything
runs and records why in the header's ``seed_sizing`` block; it never
touches a claim check.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import ExperimentBatch, Result, scan_batches
from computronium.measure.claims import (
    CONFIRM_PER_LIST,
    freeze_confirm,
    sized_seed_lists,
)
from computronium.measure.systems import one_axis_systems, reference_system

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from computronium.experiment.schema.coordinate import Coordinate
    from computronium.measure.batch import BatchSnapshot


@pytest.fixture(scope="module")
def systems() -> tuple[Coordinate, Coordinate]:
    reference = reference_system("xor", device="cpu")
    treatment = one_axis_systems("xor", reference, legal_only=True, device="cpu")[1]
    return treatment, reference


def _row(system: Coordinate, seed: int, value: float) -> Result:
    return Result(
        key=f"{system.cell_key()}-{seed}-{value}",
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


def _write(path: Path, rows: Sequence[Result]) -> None:
    header: dict[str, object] = {
        "kind": "explore",
        "seeds": sorted({row.seed for row in rows}),
        "epochs": 2,
        "fidelity": "L1",
        "max_results": 50,
        "declared": {"systems": []},
        "tasks": ["xor"],
        "question": "sizing probe",
        "proposed_by": "test",
    }
    batch = ExperimentBatch.create(path, header, version="v1")
    for row in rows:
        batch.append(row)
    batch.close()


def _snapshots(
    tmp_path: Path,
    systems: tuple[Coordinate, Coordinate],
    treatment_values: list[float],
    reference_value: float = 0.6,
) -> tuple[list[BatchSnapshot], list[str]]:
    treatment, reference = systems
    rows = [
        _row(treatment, seed, value) for seed, value in enumerate(treatment_values)
    ] + [
        _row(reference, seed, reference_value) for seed in range(len(treatment_values))
    ]
    _write(tmp_path / "a-explore.sqlite3", rows)
    hashes = [treatment.cell_key(), reference.cell_key()]
    return scan_batches(tmp_path), hashes


def test_a_strong_earlier_effect_sizes_at_the_floor_with_its_provenance(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    snapshots, hashes = _snapshots(tmp_path, systems, [0.9] * 10)
    lists, info = sized_seed_lists(snapshots, hashes, "xor")
    assert info["state"] == "positive"
    assert info["paired_seeds"] == 10
    assert info["per_list"] == CONFIRM_PER_LIST
    assert [len(one) for one in lists] == [CONFIRM_PER_LIST] * 2


def test_undecided_earlier_effects_plan_the_full_look_budget(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    alternating = [1.0, 0.2] * 5  # diffs +0.4/-0.4 against the 0.6 reference
    snapshots, hashes = _snapshots(tmp_path, systems, alternating)
    lists, info = sized_seed_lists(snapshots, hashes, "xor")
    assert info["state"] == "undecided"
    assert info["per_list"] == 10
    assert [len(one) for one in lists] == [10, 10]
    # Fresh: disjoint from each other and from every seed already spent.
    flat = [seed for one in lists for seed in one]
    assert len(flat) == len(set(flat))
    assert min(flat) > 9


def test_no_paired_effects_keep_the_house_floor(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    treatment, _reference = systems
    _write(tmp_path / "a-explore.sqlite3", [_row(treatment, 0, 0.9)])
    snapshots = scan_batches(tmp_path)
    hashes = [s.cell_key() for s in systems]
    lists, info = sized_seed_lists(snapshots, hashes, "xor")
    assert info["state"] == "floor"
    assert info["paired_seeds"] == 0
    assert [len(one) for one in lists] == [CONFIRM_PER_LIST] * 2


def test_the_sizing_is_frozen_in_the_confirm_header(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    treatment, reference = systems
    snapshots, hashes = _snapshots(tmp_path, systems, [1.0, 0.2] * 5)
    lists, info = sized_seed_lists(snapshots, hashes, "xor")
    header: dict[str, object] = {
        "kind": "confirm",
        "epochs": 2,
        "fidelity": "L1",
        "max_results": 50,
        "declared": {"systems": []},
        "tasks": ["xor"],
        "question": "sized confirm",
        "proposed_by": "test",
        "confirm": freeze_confirm("xor", [treatment, reference], lists, sizing=info),
    }
    batch = ExperimentBatch.create(tmp_path / "c-sized.sqlite3", header, version="v1")
    batch.close()
    snapped = [s for s in scan_batches(tmp_path) if s.header.get("kind") == "confirm"]
    assert snapped
    confirm = snapped[0].header["confirm"]
    assert isinstance(confirm, dict)
    assert confirm["seed_sizing"]["per_list"] == 10
    assert confirm["seed_sizing"]["state"] == "undecided"
    assert [len(one) for one in confirm["confirm_seeds"]] == [10, 10]
