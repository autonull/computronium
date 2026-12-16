"""A failure cluster names its state: expected, live or resolved.

An illegal refusal is a box statement, not a live failure: the cluster is
expected and never enters the report's live finding. A legal failure with
no later ok row stays live.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import DEFAULT_AXES
from computronium.measure.report import _failure_map

if TYPE_CHECKING:
    from collections.abc import Mapping


def _row(
    status: str,
    *,
    created: str,
    hash_: str = "h1",
    cause: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        status=status,
        cause=cause,
        task="xor",
        system_hash=hash_,
        system=dict(DEFAULT_AXES),
        error="boom",
        created=created,
    )


def _snap(rows: list[SimpleNamespace]) -> SimpleNamespace:
    return SimpleNamespace(
        id="batch-1",
        version="current-version",
        header={},
        results=rows,
    )


def _entry(*, legal: bool) -> list[Mapping[str, object]]:
    return [
        {
            "task": "xor",
            "system_hash": "h1",
            "legal": legal,
            "classification": "refused",
        }
    ]


def test_an_illegal_failure_cluster_is_expected_not_live() -> None:
    rows = [_row("error", created="2026-12-12T00:00:00", cause="instrument")]
    failures = _failure_map(
        [_snap(rows)],  # type: ignore[arg-type]
        _entry(legal=False),
    )
    assert failures[0]["state"] == "expected"


def test_a_legal_failure_stays_live() -> None:
    rows = [_row("error", created="2026-12-12T00:00:00", cause="timeout")]
    failures = _failure_map(
        [_snap(rows)],  # type: ignore[arg-type]
        _entry(legal=True),
    )
    assert failures[0]["state"] == "live"


def test_the_report_names_an_expected_cluster() -> None:
    from computronium.measure.report import render_report_html, render_report_md

    report: dict[str, object] = {
        "coverage": {
            "gate": {
                "passed": True,
                "reasons": [],
                "legal_pairs": 1,
                "illegal_pairs": 1,
                "by_classification": {"measured": 1},
            }
        },
        "counts": {},
        "best_per_task": {},
        "claims": [],
        "failures": [
            {
                "cause": "void constraint: routing_geometry_random_projections",
                "task": "xor",
                "option": "reference",
                "state": "expected",
                "count": 1,
                "error": "refused",
            }
        ],
        "tests": [],
        "batches": [],
    }
    assert "expected" in render_report_md(report)
    assert "expected" in render_report_html(report)
