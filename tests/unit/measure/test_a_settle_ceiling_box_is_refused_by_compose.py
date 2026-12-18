"""A settle ceiling refusal is a legality refusal, not a training error.

The planner and the report refuse the same box the composer refuses at run
time: a pc_alm beta at or above its measured ceiling is illegal, while a
graph geometry composes against its graph task's own connectivity.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import DEFAULT_AXES
from computronium.measure.report import _failure_map
from computronium.measure.systems import coordinate_for, refusal_for

if TYPE_CHECKING:
    from computronium.experiment.schema.coordinate import Coordinate


def _pc_alm_coordinate(beta: float | None) -> Coordinate:
    axes = {
        **DEFAULT_AXES,
        "geometry": "feedforward",
        "dynamics": "pc_alm",
        "credit": "thermodynamic_contrast",
    }
    coordinate = coordinate_for(axes, "xor", device="cpu")
    if beta is not None:
        coordinate.params["dynamics.beta"] = beta
    return coordinate


def test_a_pc_alm_beta_above_the_ceiling_is_refused() -> None:
    refusal = refusal_for(_pc_alm_coordinate(0.3), "xor", device="cpu")

    assert refusal is not None
    assert "stability ceiling" in refusal


def test_a_pc_alm_beta_below_the_ceiling_is_legal() -> None:
    assert refusal_for(_pc_alm_coordinate(0.1), "xor", device="cpu") is None


def test_a_graph_geometry_composes_against_its_graph_task() -> None:
    axes = {**DEFAULT_AXES, "geometry": "graph"}
    coordinate = coordinate_for(axes, "graph_classification", device="cpu")

    assert refusal_for(coordinate, "graph_classification", device="cpu") is None


def test_a_refused_pc_alm_cluster_is_expected_not_live() -> None:
    coordinate = _pc_alm_coordinate(0.3)
    row = SimpleNamespace(
        status="error",
        cause="illegal",
        task="xor",
        system_hash=coordinate.cell_key(),
        system=coordinate.to_dict(),
        error="PC-ALM beta is above its ceiling",
        created="2026-12-17T00:00:00",
    )
    snap = SimpleNamespace(
        id="batch-1",
        version="current-version",
        header={},
        results=[row],
    )

    failures = _failure_map([snap], [])  # type: ignore[arg-type]

    assert failures[0]["state"] == "expected"
