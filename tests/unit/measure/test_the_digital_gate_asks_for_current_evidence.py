"""The digital gate asks for legal, scored evidence at one frozen version.

A stored success from another code version is inventory, not a HEAD
qualification. The gate reads rows, not the star catalogue: a companion repair
counts, a row with no primary metric does not, and a cell the declared space
refuses is not evidence.
"""

from __future__ import annotations

from pathlib import Path

from computronium.experiment.schema.coordinate import DEFAULT_AXES, Coordinate
from computronium.measure.batch import BatchSnapshot, Result
from computronium.measure.report import coverage_entries, digital_gate
from computronium.measure.systems import every_option_systems, refusal_for
from computronium.primitives.population import (
    active_digital_values,
    digital_population,
)


def _coordinate(**axes: str) -> Coordinate:
    return Coordinate.from_axes({**DEFAULT_AXES, **axes})


def _row(
    coordinate: Coordinate,
    *,
    version_task: str = "xor",
    seed: int = 0,
    value: float = 0.9,
    metric: str = "val_acc",
) -> Result:
    return Result(
        key=f"{coordinate.cell_key()}-{seed}-{metric}",
        system=coordinate.to_dict(),
        system_hash=coordinate.cell_key(),
        task=version_task,
        seed=seed,
        status="ok",
        metric=metric,
        metrics={metric: value} if metric else {},
        epochs_run=1,
    )


def _snapshot(rows: tuple[Result, ...], version: str) -> BatchSnapshot:
    return BatchSnapshot(
        id=f"batch-{version}",
        path=Path(f"batch-{version}.sqlite3"),
        header={},
        version=version,
        created="2026-12-18T00:00:00+00:00",
        results=rows,
    )


def test_only_rows_at_the_frozen_version_qualify() -> None:
    coordinate = _coordinate(substrate="digital", geometry="feedforward")
    active = (("substrate", "digital"), ("geometry", "feedforward"))
    rows = (_row(coordinate),)

    current = digital_gate([_snapshot(rows, "v-current")], "v-current", active=active)
    stale = digital_gate([_snapshot(rows, "v-stale")], "v-current", active=active)

    assert current["passed"] is True
    assert current["qualified"] == 2
    assert stale["passed"] is False
    assert stale["missing"] == ["geometry.feedforward", "substrate.digital"]


def test_a_non_digital_or_unscored_row_is_not_evidence() -> None:
    active = (("substrate", "digital"),)
    ternary = _coordinate(substrate="ternary")
    unscored = _coordinate(substrate="digital")

    gate = digital_gate(
        [_snapshot((_row(ternary), _row(unscored, metric="")), "v1")],
        "v1",
        active=active,
    )

    assert gate["passed"] is False
    assert gate["qualified"] == 0
    assert gate["missing"] == ["substrate.digital"]


def test_the_real_population_names_every_active_value_as_missing() -> None:
    """With no rows the gate names the registry's active population, not a copy."""
    gate = digital_gate([], "v-frozen")

    assert gate["active"] == len(active_digital_values())
    assert gate["qualified"] == 0
    assert gate["passed"] is False
    assert len(gate["missing"]) == gate["active"]
    assert (
        sum(1 for row in digital_population() if row.status == "active")
        == gate["active"]
    )


def test_a_refused_cell_is_not_evidence() -> None:
    """A digital cell the declared space refuses cannot qualify its values."""
    refused = next(
        system
        for system in every_option_systems("xor", device="cpu")
        if refusal_for(system, "xor", device="cpu") is not None
    )
    active = tuple(
        (axis, str(getattr(refused, axis)))
        for axis in (
            "substrate",
            "geometry",
            "dynamics",
            "plasticity",
            "credit",
            "update",
        )
    )

    gate = digital_gate([_snapshot((_row(refused),), "v1")], "v1", active=active)

    assert gate["passed"] is False
    assert gate["qualified"] == 0


def test_coverage_entries_carry_the_versions_that_qualified() -> None:
    """``ok_versions`` names only versions with a primary-scored success."""
    reference = every_option_systems("xor", device="cpu")[0]
    snapshots = [
        _snapshot((_row(reference), _row(reference, seed=1)), "v1"),
        _snapshot((_row(reference), _row(reference, metric="")), "v2"),
    ]

    entries = coverage_entries(snapshots, ["xor"])
    entry = next(
        entry for entry in entries if entry["system_hash"] == reference.cell_key()
    )

    assert entry["ok_versions"] == ["v1", "v2"]
    assert entry["latest_version"] == "v2"
