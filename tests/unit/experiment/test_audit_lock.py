"""Lock: the audit's replay reads the registration's box (TODO122 I2).

The audit is a thin renderer over the tests: T1 replays each recorded claim,
T2 swaps the arms, and T5 censuses the register. This lock fails if the
injection is inert or a claim off its box replays green.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from computronium.cli.commands.audit import audit
from computronium.experiment.sec_claims import ClaimCandidate, register_claim
from computronium.experiment.sec_loop import base_schedule

if TYPE_CHECKING:
    from pathlib import Path


def _claims(tmp_path: Path) -> Path:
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
    registration = register_claim(candidate, schedule).to_dict()
    target = tmp_path / "results" / "sec_claims" / "claims.json"
    target.parent.mkdir(parents=True)
    target.write_text(
        json.dumps({
            "claims": [
                {
                    "candidate": candidate.to_dict(),
                    "claim": registration,
                    "effect": {
                        "n": 5,
                        "mean_diff": 0.05,
                        "ci_lower": 0.05,
                        "ci_upper": 0.07,
                        "p_value": 0.01,
                        "cohens_dz": 5.0,
                    },
                    "verdict": "claim",
                }
            ]
        })
    )
    return target


def test_a_claim_replays_green_at_its_registration_box(tmp_path: Path) -> None:
    _claims(tmp_path)
    report = audit(tmp_path)
    assert report["replays"][0]["replayed"] == "claim"
    assert report["green"] is True
    assert report["dead_locks"] == []


def test_the_injected_arms_replay_a_coordinate(tmp_path: Path) -> None:
    """T2's fault injection is live: swapped arms cannot replay a claim."""
    _claims(tmp_path)
    report = audit(tmp_path)
    assert report["replays"][0]["replayed"] == "claim"
    assert report["replays"][0]["injected"] == "coordinate"
    assert report["green"] is True


def test_the_audit_turns_red_when_a_claim_cannot_replay(tmp_path: Path) -> None:
    """A recorded claim that replays a coordinate is red: T1 names it."""
    target = _claims(tmp_path)
    data = json.loads(target.read_text())
    data["claims"][0]["effect"].update({
        "mean_diff": 0.005,
        "ci_lower": 0.005,
        "ci_upper": 0.02,
    })
    target.write_text(json.dumps(data))
    report = audit(tmp_path)
    assert report["green"] is False
    assert any("replays coordinate, recorded claim" in line for line in report["red"])
