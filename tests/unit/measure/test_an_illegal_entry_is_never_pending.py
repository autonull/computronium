"""An illegal entry is never pending: the loop asks only legal systems.

The 59 `delayed_cue` illegal pairs carry no rows, so the loop read
`not_measured` and wrote a refusal row on every startup pass. The gate already
ignores illegal entries; the pending list reads the same legality bit.
"""

from __future__ import annotations

from computronium.measure.loop import _stage_for


def test_an_illegal_unmeasured_entry_is_not_pending() -> None:
    entry = {"classification": "not_measured", "legal": False}
    assert _stage_for(entry) is None


def test_a_legal_unmeasured_entry_starts_at_startup() -> None:
    entry = {"classification": "not_measured", "legal": True}
    assert _stage_for(entry) == "startup"


def test_an_illegal_thin_entry_is_not_pending() -> None:
    entry = {"classification": "thin", "legal": False}
    assert _stage_for(entry) is None


def test_a_legal_thin_entry_is_short() -> None:
    entry = {"classification": "thin", "legal": True}
    assert _stage_for(entry) == "short"


def test_a_legal_refused_entry_starts_at_startup() -> None:
    entry = {"classification": "refused", "legal": True}
    assert _stage_for(entry) == "startup"


def test_an_illegal_refused_entry_is_not_pending() -> None:
    entry = {"classification": "refused", "legal": False}
    assert _stage_for(entry) is None
