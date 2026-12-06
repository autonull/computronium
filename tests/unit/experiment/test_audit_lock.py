"""Lock: the audit's replay reads the registration's box (TODO122 I2).

The audit is a thin renderer over the tests: T1 replays each recorded claim,
T2 injects the control box, and T5 censuses the register. This lock fails if
a green audit cannot see a claim pinned to the control box.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from computronium.cli.commands.audit import audit
from computronium.experiment.sec_claims import ClaimCandidate, register_claim
from computronium.experiment.sec_loop import base_schedule

if TYPE_CHECKING:
    from pathlib import Path


def _claims(tmp_path: Path, *, control: bool) -> Path:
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
    box = (
        dict(candidate.box)
        if control
        else dict(registration["box"] or {})
    )
    target = tmp_path / "results" / "sec_claims" / "claims.json"
    target.parent.mkdir(parents=True)
    target.write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "candidate": candidate.to_dict(),
                        "claim": {**registration, "box": box},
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
            }
        )
    )
    return target


def test_a_claim_replays_green_at_its_registration_box(tmp_path: Path) -> None:
    _claims(tmp_path, control=False)
    report = audit(tmp_path)
    assert report["replays"][0]["replayed"] == "claim"
    assert report["green"] is True
    assert report["dead_locks"] == []


def test_the_audit_turns_red_on_a_control_box_replay(tmp_path: Path) -> None:
    """A replay that cannot separate the boxes is the audit's own defect."""
    _claims(tmp_path, control=True)
    report = audit(tmp_path)
    assert report["replays"][0]["injected"] == "claim"
    assert report["green"] is False
    assert any("control box" in line for line in report["red"])
