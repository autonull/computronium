"""A failure cluster with a later ok row for the same system is history.

The failure map keeps every historical row, but a cluster that the same
task/system settled with a later ok row is resolved; only clusters without
that later ok row are live.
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
    system: Mapping[str, object] | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        status=status,
        cause=cause,
        task="xor",
        system_hash=hash_,
        system=dict(DEFAULT_AXES if system is None else system),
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


def test_a_later_ok_row_resolves_the_cluster() -> None:
    rows = [
        _row("error", created="2026-12-12T00:00:00", cause="runtime_error"),
        _row("ok", created="2026-12-16T00:00:00"),
    ]
    failures = _failure_map([_snap(rows)])  # type: ignore[arg-type]
    assert len(failures) == 1
    assert failures[0]["resolved"] is True


def test_an_earlier_ok_row_does_not_resolve_a_later_failure() -> None:
    rows = [
        _row("ok", created="2026-12-12T00:00:00"),
        _row("error", created="2026-12-16T00:00:00", cause="runtime_error"),
    ]
    failures = _failure_map([_snap(rows)])  # type: ignore[arg-type]
    assert failures[0]["resolved"] is False


def test_a_cluster_without_a_later_ok_row_is_live() -> None:
    rows = [_row("error", created="2026-12-12T00:00:00", cause="runtime_error")]
    failures = _failure_map([_snap(rows)])  # type: ignore[arg-type]
    assert failures[0]["resolved"] is False


def test_live_clusters_sort_before_resolved_history() -> None:
    count = [
        _row(
            "error", created="2026-12-12T00:00:00", cause="runtime_error", hash_="hist"
        ),
        _row(
            "error", created="2026-12-12T00:01:00", cause="runtime_error", hash_="hist"
        ),
        _row("ok", created="2026-12-16T00:00:00", hash_="hist"),
    ]
    live = [_row("error", created="2026-12-16T00:00:00", cause="timeout", hash_="live")]
    failures = _failure_map([_snap(count + live)])  # type: ignore[arg-type]
    assert [failure["cause"] for failure in failures] == ["timeout", "runtime_error"]
    assert failures[0]["resolved"] is False
    assert failures[1]["resolved"] is True
