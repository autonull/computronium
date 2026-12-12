"""A fix test last run under another code version reads ``unknown``.

The test map is built from fix headers; its latest outcome counts as
passed/failed only under the current code version — under any other it is
unknown, never passing. The same report data ranks failure clusters by
count and carries failures and tests into the HTML snapshot.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import DEFAULT_AXES
from computronium.measure.report import (
    _failure_map,
    _test_map,
    render_report_html,
)

if TYPE_CHECKING:
    from collections.abc import Mapping


def _row(cause: str, system_hash: str, system: Mapping[str, object]) -> SimpleNamespace:
    return SimpleNamespace(
        status="error",
        cause=cause,
        task="xor",
        system_hash=system_hash,
        system=dict(system),
        error="boom",
    )


def _snap(version: str, rows: list[SimpleNamespace]) -> SimpleNamespace:
    return SimpleNamespace(
        id="batch-1",
        version=version,
        header={"test": {"path": "tests/test_fix.py", "passed": True}},
        results=rows,
    )


def test_a_stale_test_is_shown_as_unknown() -> None:
    stale = _test_map([_snap("old-version", [])], "current-version")  # type: ignore[arg-type]
    assert stale[0]["outcome"] == "unknown"
    assert stale[0]["passed"] is True
    fresh = _test_map([_snap("current-version", [])], "current-version")  # type: ignore[arg-type]
    assert fresh[0]["outcome"] == "passed"


def test_failures_are_ranked_by_count_with_the_option_named() -> None:
    moved = {**DEFAULT_AXES, "geometry": "attention"}
    snaps = [
        _snap("current-version", [_row("runtime_error", "h1", moved)]),
        _snap("current-version", [_row("runtime_error", "h1", moved)]),
        _snap("current-version", [_row("timeout", "h2", DEFAULT_AXES)]),
    ]
    failures = _failure_map(snaps)  # type: ignore[arg-type]
    assert [f["cause"] for f in failures] == ["runtime_error", "timeout"]
    assert failures[0]["count"] == 2
    assert failures[0]["option"] == "geometry=attention"
    assert failures[1]["option"] == "reference"


def test_the_snapshot_carries_failures_and_tests() -> None:
    report: dict[str, object] = {
        "coverage": {
            "gate": {
                "passed": False,
                "legal_pairs": 3,
                "illegal_pairs": 1,
                "by_classification": {"measured": 2},
            }
        },
        "best_per_task": {"xor": {"value": 0.9, "metric": "val_acc"}},
        "failures": [
            {
                "cause": "runtime_error",
                "task": "xor",
                "option": "geometry=attention",
                "count": 2,
                "error": "boom",
            }
        ],
        "tests": [
            {
                "path": "tests/test_fix.py",
                "outcome": "unknown",
                "passed": True,
                "version": "old-version",
                "batch": "batch-1",
            }
        ],
        "claims": [],
        "batches": [
            {"id": "batch-1", "kind": "explore", "stopped": "completed", "results": 3}
        ],
    }
    body = render_report_html(report)
    assert "runtime_error" in body
    assert "geometry=attention" in body
    assert "unknown" in body
    assert "batch-1" in body
