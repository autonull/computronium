"""Equal effort is declared before a comparison runs, not judged after.

``freeze_confirm`` refuses arms whose declared tuning budgets differ beyond
the declared factor, and the declared budget reaches the report's batch
table.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import ExperimentBatch, scan_batches
from computronium.measure.claims import freeze_confirm, tuning_within_factor
from computronium.measure.report import build_report, render_report_md
from computronium.measure.systems import one_axis_systems, reference_system

if TYPE_CHECKING:
    from pathlib import Path

    from computronium.experiment.schema.coordinate import Coordinate


@pytest.fixture(scope="module")
def systems() -> tuple[Coordinate, Coordinate]:
    reference = reference_system("xor", device="cpu")
    treatment = one_axis_systems("xor", reference, legal_only=True, device="cpu")[1]
    return treatment, reference


def _lists() -> list[list[int]]:
    return [[1, 2, 3], [4, 5, 6]]


def test_tuning_within_factor_reads_a_ratio() -> None:
    assert tuning_within_factor([8, 8], 1.0)
    assert tuning_within_factor([0, 0], 1.0)
    assert not tuning_within_factor([8, 0], 1.0)
    assert not tuning_within_factor([10, 8], 1.0)
    assert tuning_within_factor([10, 8], 1.25)
    assert not tuning_within_factor([8, 8], 0.5)


def test_unequal_budgets_are_refused_before_the_run(
    systems: tuple[Coordinate, Coordinate],
) -> None:
    with pytest.raises(ValueError, match="unequal tuning budgets"):
        freeze_confirm("xor", list(systems), _lists(), tuning_results=[8, 0])


def test_matched_budgets_freeze_into_the_comparison(
    systems: tuple[Coordinate, Coordinate],
) -> None:
    block = freeze_confirm("xor", list(systems), _lists(), tuning_results=[8, 8])
    members = block["systems"]
    assert isinstance(members, list)
    assert [m["tuning_results"] for m in members] == [8, 8]


def test_the_declared_factor_admits_a_bounded_difference(
    systems: tuple[Coordinate, Coordinate],
) -> None:
    block = freeze_confirm(
        "xor",
        list(systems),
        _lists(),
        tuning_results=[10, 8],
        tuning_factor=1.25,
    )
    assert block["tuning_factor"] == 1.25
    with pytest.raises(ValueError, match="unequal tuning budgets"):
        freeze_confirm("xor", list(systems), _lists(), tuning_results=[10, 8])


def test_a_factor_below_one_is_refused(
    systems: tuple[Coordinate, Coordinate],
) -> None:
    with pytest.raises(ValueError, match="unequal tuning budgets"):
        freeze_confirm(
            "xor",
            list(systems),
            _lists(),
            tuning_results=[8, 8],
            tuning_factor=0.5,
        )


def test_the_recorded_budget_reaches_the_report(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    block = freeze_confirm("xor", list(systems), _lists(), tuning_results=[8, 8])
    header: dict[str, object] = {
        "kind": "confirm",
        "question": "equal effort",
        "tasks": ["xor"],
        "fidelity": "L1",
        "epochs": 1,
        "max_results": 1,
        "confirm": block,
    }
    path = tmp_path / "compare.sqlite3"
    batch = ExperimentBatch.create(path, header, version="v1")
    batch.close()

    report = build_report(scan_batches(tmp_path))
    batches = report["batches"]
    assert isinstance(batches, list)
    assert batches[0]["tuning"] == [8, 8]
    assert "tuning 8/8" in render_report_md(report)
