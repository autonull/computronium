"""The capability inventory reads the registries, not a hand-maintained list."""

from __future__ import annotations

from pathlib import Path

from computronium.measure.batch import BatchSnapshot, Result
from computronium.measure.capabilities import capabilities
from computronium.measure.report import coverage_entries, plan_gate
from computronium.measure.systems import (
    every_option_systems,
    reference_system,
    refusal_for,
    ruler_for,
)


def _row(coordinate, *, seed: int = 0, value: float = 0.9) -> Result:
    metric, direction, _ = ruler_for("xor")
    return Result(
        key=f"{coordinate.cell_key()}-{seed}-{metric}",
        system=coordinate.to_dict(),
        system_hash=coordinate.cell_key(),
        task="xor",
        seed=seed,
        status="ok",
        metric=metric,
        direction=direction,
        metrics={metric: value},
        epochs_run=1,
        walltime_s=1.5,
        created="2026-12-19T00:00:00+00:00",
    )


def _snapshot(rows: tuple[Result, ...], version: str = "v1") -> BatchSnapshot:
    return BatchSnapshot(
        id=f"batch-{version}",
        path=Path(f"batch-{version}.sqlite3"),
        header={},
        version=version,
        created="2026-12-19T00:00:00+00:00",
        results=rows,
    )


def test_the_inventory_covers_every_available_axis_value() -> None:
    data = capabilities(Path("does-not-exist"), tasks=["xor"], snapshots=[])

    assert data["axes"] == {
        "substrate": 10,
        "geometry": 12,
        "dynamics": 8,
        "plasticity": 6,
        "credit": 21,
        "update": 18,
    }
    assert data["primitives"] == 75
    assert data["unavailable"] == [
        "plasticity.rule_state",
        "plasticity.substrate_coupled",
    ]
    inventory = data["inventory"]
    assert isinstance(inventory, list)
    assert len(inventory) == 75
    assert {row["axis"] for row in inventory} == set(data["axes"])
    assert all(
        row["kernel_status"] in {"implemented", "wrapper", "stub", "absent"}
        for row in inventory
    )


def test_a_measured_row_carries_price_viability_and_version() -> None:
    reference = reference_system("xor", device="cpu")
    data = capabilities(
        Path("does-not-exist"),
        tasks=["xor"],
        snapshots=[_snapshot((_row(reference),))],
    )
    inventory = data["inventory"]
    assert isinstance(inventory, list)
    row = next(
        item
        for item in inventory
        if item["axis"] == "update" and item["value"] == reference.update
    )

    assert row["legal_tasks"] == ["xor"]
    assert row["measured_tasks"] == ["xor"]
    assert row["viable_tasks"] == ["xor"]
    assert row["median_price_s"] == 1.5
    assert row["last_version"] == "v1"


def test_an_illegal_cell_is_refused_even_with_a_scored_row() -> None:
    illegal = next(
        system
        for system in every_option_systems("xor", device="cpu")
        if refusal_for(system, "xor", device="cpu") is not None
    )
    entries = coverage_entries([_snapshot((_row(illegal),))], ["xor"])
    entry = next(e for e in entries if e["system_hash"] == illegal.cell_key())

    assert entry["legal"] is False
    assert entry["classification"] == "refused"


def test_the_plan_gate_asks_for_one_legal_ok_seed() -> None:
    reference = reference_system("xor", device="cpu")
    plan = {
        "cells": [
            {
                "task": "xor",
                "cell_key": reference.cell_key(),
                "system": reference.to_dict(),
            }
        ]
    }
    snapshots = [_snapshot((_row(reference),))]

    from computronium.measure.report import plan_entries

    entries = plan_entries(snapshots, plan)
    gate = plan_gate(entries)

    assert gate["passed"] is True
    assert gate["cells"] == 1
    assert gate["qualified"] == 1
    assert plan_gate(plan_entries([], plan))["passed"] is False
