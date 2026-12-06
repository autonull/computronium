"""Lock: a recorded claim replays at its registration's box (TODO122 X8).

The first audit read the row's ``candidate.box`` (the control, the knob at its
default) and both recorded claims appeared to fail. They replay as claims from
``claim.box`` and as coordinates from ``candidate.box``: the box is the
registration's, never the row's.

The measured artifact is local (``results/`` is not committed), so the lock
also builds the same shape: a registration written with the knob pinned, as
both recorded claims were, replays a claim at its own box and a coordinate at
the control's.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from computronium.experiment.sec_claims import (
    claim_records,
    recorded_registration,
    replay_box,
    replay_claim,
)
from computronium.experiment.sec_deep_dive import claim_verdict
from computronium.validation.preregistration import PairedComparison

ROOT: Final = Path(__file__).resolve().parents[3]
CLAIMS: Final = ROOT / "results" / "sec_claims" / "claims.json"


def _pair() -> PairedComparison:
    """The artifact's local_contrastive pair: d = 6.77 clears the minimum."""
    return PairedComparison(
        n=5,
        mean_diff=0.238,
        ci_lower=0.2258,
        ci_upper=0.2821,
        p_value=0.0073,
        cohens_dz=6.766,
    )


def _record() -> dict:
    """One recorded claim as the artifact carries it: the knob pinned."""
    from computronium.experiment.sec_claims import ClaimCandidate, register_claim
    from computronium.experiment.sec_loop import base_schedule, claim_box

    candidate = ClaimCandidate(
        primitive="primitive.credit_assignment.beta",
        axis="credit",
        level="beta",
        task="mnist",
        knob="credit.feedback_scale",
        default=0.01,
        best_factor=10.0,
        best_value=0.1,
        effect=0.3,
        box={"credit": "beta", "credit.feedback_scale": 0.01},
    )
    schedule = base_schedule("mnist", "cpu")
    assert schedule is not None
    registration = register_claim(candidate, schedule)
    # The recorded shape: the registration pinned the knob it varied, which is
    # the defect A26 fixed in the builder and which the two claims carry.
    pinned = {**claim_box(candidate, schedule), candidate.knob: candidate.best_value}
    return {
        "candidate": candidate.to_dict(),
        "claim": {**registration.to_dict(), "box": pinned},
        "effect": {
            "n": 5,
            "mean_diff": 0.238,
            "ci_lower": 0.2258,
            "ci_upper": 0.2821,
            "p_value": 0.0073,
            "cohens_dz": 6.766,
        },
        "verdict": "claim",
    }


def test_a_recorded_claim_replays_from_its_registration_box() -> None:
    """A claim replays as a claim at the box its registration declared."""
    record = _record()
    assert replay_claim(record) == "claim"
    assert replay_box(record) == record["claim"]["box"]


def test_the_audit_turns_red_when_it_reads_the_candidate_box() -> None:
    """The control box is another instrument: the same pair is a coordinate.

    This is the defect X8 measured: reading ``candidate.box`` turned two
    claims into two coordinates.
    """
    record = _record()
    control = record["candidate"]["box"]
    assert control != replay_box(record)
    assert claim_verdict(_pair(), recorded_registration(record), control) == (
        "coordinate"
    )


def test_a_record_without_a_pair_is_a_coordinate() -> None:
    """A claim that cannot replay is a coordinate, not a claim (M1)."""
    record = _record()
    assert replay_claim({**record, "effect": None}) == "coordinate"


def test_the_registration_class_is_read_from_its_keys() -> None:
    """One record carries ``min_d`` or ``threshold``: the key is the class."""
    record = _record()
    registration = recorded_registration(record)
    assert registration.to_dict() == record["claim"]
    assert ("min_d" in record["claim"]) is hasattr(registration, "min_d")


def test_the_artifact_replays_its_two_claims() -> None:
    """The measured claims: 2 claims and 1 coordinate, as the scoreboard reads."""
    if not CLAIMS.exists():
        pytest.skip(f"no local claims artifact at {CLAIMS}")
    records = [record for record in claim_records(CLAIMS) if record.get("effect")]
    verdicts = [replay_claim(record) for record in records]
    assert verdicts.count("claim") == 2
    assert verdicts == [record["verdict"] for record in records]
