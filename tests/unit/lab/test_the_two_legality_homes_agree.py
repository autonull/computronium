"""Lock R3 (TODO128): the two legality homes disagree on the measured census.

``SystemConfig.validate`` is the cell path's evaluator and the constraint
registry's structural void rules are the search space's. R3 collapses them
onto one evaluator; measured 2026-12-09 on the freeze's 2,284 pairings they
agree on 2,119, and 30 of the 165 disagreements (6 boxes) were actually
run in the repeat sweep — so a verdict change re-classifies measured
cells, and the collapse is a decision, not an edit. A corroborated rule
leaves the census when ``validate`` adopts it, so the count falls.

The census in ``configs/lab/legality_drift.json`` is the ratchet, and it
moves only by re-baselining in the commit that moved it: a new
disagreement names its rows here, and a collapse says what it closed.
"""

from __future__ import annotations

import json

import pytest

from computronium.lab.capability import build
from computronium.lab.legality_drift import CENSUS_PATH, census, drift, probed


@pytest.fixture(scope="module")
def measured() -> dict[str, object]:
    payload = build()
    found = drift(payload)

    assert found, "the drift census is empty: the probe reads nothing"
    return {
        **census(found, probed(payload)),
        "examples": ", ".join(item.row() for item in found[:3]),
    }


def test_the_two_homes_disagree_on_the_measured_census(
    measured: dict[str, object],
) -> None:
    stored = json.loads(CENSUS_PATH.read_text(encoding="utf-8"))
    if measured["drift"] == stored["drift"]:
        assert measured["by_direction"] == stored["by_direction"]
        assert measured["by_section"] == stored["by_section"]
        assert measured["sha256"] == stored["sha256"]
        return
    direction = "grew" if measured["drift"] > stored["drift"] else "shrank"
    pytest.fail(
        f"legality drift {direction} {stored['drift']} -> {measured['drift']}; "
        "regenerate `configs/lab/legality_drift.json` in the commit that "
        f"moved it (first rows: {measured['examples']})",
        pytrace=False,
    )
