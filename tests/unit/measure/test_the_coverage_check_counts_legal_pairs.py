"""The coverage check counts legal pairs from the legality code.

Every-option entries carry a ``legal`` flag from ``task_refusal``; the gate
fails while a legal pair is thin or not measured, and an illegal pair needs
no measurement to be finished.
"""

from __future__ import annotations

import pytest

from computronium.measure.report import coverage_entries, coverage_gate
from computronium.measure.systems import every_option_systems, refusal_for


@pytest.mark.timeout(300)
def test_the_gate_counts_legal_pairs_only() -> None:
    entries = coverage_entries([], ["xor"])
    systems = every_option_systems("xor", device="cpu")
    legal = sum(1 for s in systems if refusal_for(s, "xor", device="cpu") is None)

    assert len(entries) == len(systems)
    assert all(
        entry["legal"] == (refusal_for(s, "xor", device="cpu") is None)
        for entry, s in zip(entries, systems, strict=True)
    )
    gate = coverage_gate(entries)
    assert gate["legal_pairs"] == legal
    assert gate["illegal_pairs"] == len(systems) - legal
    assert gate["passed"] is False  # nothing measured yet on xor


def test_the_gate_fails_while_a_legal_pair_is_unfinished() -> None:
    unfinished = coverage_gate([{"classification": "not_measured", "legal": True}])
    assert unfinished["passed"] is False
    assert unfinished["legal_pairs"] == 1

    finished = coverage_gate([
        {"classification": "not_measured", "legal": False},
        {"classification": "measured", "legal": True},
    ])
    assert finished["passed"] is True
    assert finished["legal_pairs"] == 1
    assert finished["illegal_pairs"] == 1


def test_the_gate_fails_on_a_legal_refusal() -> None:
    unfinished = coverage_gate([{"classification": "refused", "legal": True}])
    assert unfinished["passed"] is False
    assert unfinished["legal_pairs"] == 1

    finished = coverage_gate([
        {"classification": "refused", "legal": False},
        {"classification": "measured", "legal": True},
    ])
    assert finished["passed"] is True
    assert finished["legal_pairs"] == 1
    assert finished["illegal_pairs"] == 1


@pytest.mark.parametrize("classification", ["blocked", "unattributed"])
def test_the_gate_fails_on_a_legal_failed_attempt(classification: str) -> None:
    unfinished = coverage_gate([{"classification": classification, "legal": True}])
    assert unfinished["passed"] is False
    assert unfinished["legal_pairs"] == 1

    finished = coverage_gate([
        {"classification": classification, "legal": False},
        {"classification": "measured", "legal": True},
    ])
    assert finished["passed"] is True
    assert finished["legal_pairs"] == 1
    assert finished["illegal_pairs"] == 1
