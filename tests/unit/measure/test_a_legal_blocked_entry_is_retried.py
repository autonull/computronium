"""A legal blocked or unattributed entry is retried once per code version.

An old instrument kill or error row is a failed attempt, not a measurement.
The loop queues it at startup while the latest attempt predates the current
code; a repeat failure under the current code is a live defect, not a
pending item forever. An illegal entry never enters the pending list.
"""

from __future__ import annotations

import pytest

from computronium.measure.loop import _stage_for


@pytest.mark.parametrize("classification", ["blocked", "unattributed"])
def test_an_old_legal_failed_attempt_starts_at_startup(classification: str) -> None:
    entry = {
        "classification": classification,
        "legal": True,
        "latest_version": "old-version",
    }
    assert _stage_for(entry, current_version="current-version") == "startup"


@pytest.mark.parametrize("classification", ["blocked", "unattributed"])
def test_a_current_legal_failed_attempt_is_not_pending(classification: str) -> None:
    entry = {
        "classification": classification,
        "legal": True,
        "latest_version": "current-version",
    }
    assert _stage_for(entry, current_version="current-version") is None


def test_a_failed_attempt_without_a_version_is_retried() -> None:
    entry = {"classification": "blocked", "legal": True}
    assert _stage_for(entry, current_version="current-version") == "startup"


def test_an_illegal_failed_attempt_is_never_pending() -> None:
    entry = {
        "classification": "blocked",
        "legal": False,
        "latest_version": "old-version",
    }
    assert _stage_for(entry, current_version="current-version") is None
