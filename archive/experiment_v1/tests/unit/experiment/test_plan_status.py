"""Lock: the scoreboard is measured, never asserted (TODO122 X2-X4).

Every row is read from the file or command that owns it. The atlas row read
a hardcoded ``read: False`` while the corpus had 3,790 measurements, and the
registration count mixed four campaigns into 58 registrations.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.cli.commands.plan import (
    _atlas,
    _claims,
    _registrations,
    _status,
)
from computronium.experiment.sec_claims import register_claim
from computronium.experiment.sec_loop import base_schedule
from computronium.validation.preregistration import registration_kind

if TYPE_CHECKING:
    from pathlib import Path


def _root(tmp_path: Path) -> Path:
    (tmp_path / "configs" / "preregistrations").mkdir(parents=True)
    (tmp_path / "configs" / "plans").mkdir(parents=True)
    (tmp_path / "configs" / "coverage_ratchet.json").write_text(
        json.dumps({
            "percent": 68.29,
            "statements": 100,
            "covered": 68,
            "measured": "2026-12-06",
        })
    )
    (tmp_path / "configs" / "preregistrations" / "sec_credit_beta.json").write_text(
        json.dumps({"claim": "c", "metric": "val_acc", "threshold": 0.01})
    )
    (tmp_path / "configs" / "plans" / "h4.json").write_text(
        json.dumps({"kind": "hyperband", "claim": "c"})
    )
    return tmp_path


def _record(tmp_path: Path) -> dict:
    from computronium.experiment.sec_claims import ClaimCandidate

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
        box={"credit": "beta"},
    )
    schedule = base_schedule("mnist", "cpu")
    assert schedule is not None
    return register_claim(candidate, schedule).to_dict()


def test_each_registration_file_is_classed_by_its_keys() -> None:
    assert registration_kind({"threshold": 0.01}) == "threshold"
    assert registration_kind({"min_d": 0.8}) == "effect_size"
    assert registration_kind({"margin": 0.01}) == "equivalence"
    assert registration_kind({"kind": "hyperband", "arms": []}) == "plan"


def test_the_registration_row_separates_plans_from_claims(
    tmp_path: Path,
) -> None:
    assert _registrations(_root(tmp_path)) == {"registrations": 1, "plans": 1}


def test_the_atlas_row_reads_the_artifact(tmp_path: Path) -> None:
    """The row is the artifact's numbers, not a hardcoded ``read: False``."""
    root = _root(tmp_path)
    assert _atlas(root)["read"] is False
    assert "no atlas artifact" in str(_atlas(root)["reason"])
    target = root / "results" / "coverage" / "atlas.json"
    target.parent.mkdir(parents=True)
    target.write_text(
        json.dumps({
            "records": 7,
            "measurements": 3,
            "pairs": {"digital/conv": ["a"], "analog/conv": ["b"]},
            "pair_gaps": {"a/b": "reason"},
            "pair_holes": ["a/c"],
            "untouched_tasks": ["iris", "xor"],
        })
    )
    row = _atlas(root)
    assert row["read"] is True
    assert row["measurements"] == 3
    assert row["pairs"] == 2
    assert row["gaps"] == 1
    assert row["holes"] == 1
    assert row["tasks"] == 2
    assert row["records"] == 7


def test_the_claims_row_reads_the_artifact(tmp_path: Path) -> None:
    """The row is the verdicts the records replay to, not a hardcoded 0."""
    root = _root(tmp_path)
    assert _claims(root)["total"] == 0
    registration = _record(root)
    target = root / "results" / "sec_claims" / "claims.json"
    target.parent.mkdir(parents=True)
    target.write_text(
        json.dumps({
            "claims": [
                {
                    "candidate": {"box": {"substrate": "digital"}},
                    "claim": registration,
                    "effect": {
                        "n": 5,
                        "mean_diff": 0.05,
                        "ci_lower": 0.05,
                        "ci_upper": 0.07,
                        "p_value": 0.01,
                        "cohens_dz": 5.0,
                    },
                },
                {
                    "candidate": {"box": {"substrate": "digital"}},
                    "claim": registration,
                    "effect": {
                        "n": 5,
                        "mean_diff": 0.011,
                        "ci_lower": 0.006,
                        "ci_upper": 0.016,
                        "p_value": 0.4,
                        "cohens_dz": 2.0,
                    },
                },
                {
                    "candidate": {"box": {"substrate": "digital"}},
                    "claim": registration,
                    "effect": None,
                },
            ]
        })
    )
    row = _claims(root)
    assert row["claims"] == 1
    assert row["marginals"] == 1
    assert row["unpriced"] == 1
    assert row["total"] == 3


def test_the_status_reads_every_row_from_its_source(tmp_path: Path) -> None:
    status = _status(_root(tmp_path))
    assert set(status) == {
        "environment",
        "base_lane",
        "defects",
        "coverage",
        "claims",
        "registrations",
        "atlas",
    }
    assert status["coverage"]["percent"] == pytest.approx(68.29)
    assert status["atlas"]["read"] is False
