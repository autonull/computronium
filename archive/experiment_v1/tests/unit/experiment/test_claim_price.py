"""A rung is priced from the rung it will run (TODO117 P5).

TODO115 P6/P7 projected the claim from the pilot's last level (5 epochs) and
understated the 20-epoch run 3.9-4.0x (831.7 -> 3355 s, 797.8 -> 3120.6 s).
The projection is the pilot's *measured* cell price at the claim's fidelity;
this lock pins the arithmetic and the L1->L2 ratio.
"""

from __future__ import annotations

import pytest

from computronium.experiment.schema.registries import (
    claim_price_seconds,
)

_CELL_PRICE = 79.8


def test_the_claim_price_is_the_pilot_cell_times_fidelity_arms_and_seeds() -> None:
    """One measured L1 cell, scaled to L2/20, two arms, five seeds."""
    price = claim_price_seconds(
        _CELL_PRICE,
        pilot_epochs=5,
        claim_epochs=20,
        arms=2,
        seeds=5,
    )
    assert price == pytest.approx(_CELL_PRICE * 4.0 * 2 * 5)


def test_the_claim_price_is_four_times_its_last_pilot_level() -> None:
    """The measured understatement: 20 epochs / 5 epochs = 4.0."""
    l1 = claim_price_seconds(
        _CELL_PRICE, pilot_epochs=5, claim_epochs=5, arms=2, seeds=5
    )
    l2 = claim_price_seconds(
        _CELL_PRICE, pilot_epochs=5, claim_epochs=20, arms=2, seeds=5
    )
    assert l2 / l1 == pytest.approx(4.0)


def test_the_pilot_anchors_the_claim_at_the_boxes_own_fidelity() -> None:
    """The box declares L2/20, so the pilot's L1 cell projects by 4."""
    import json
    from pathlib import Path

    from computronium.experiment.execution.claim_box import schedule_for_box

    data = json.loads(
        Path("configs/candidate_boxes/todo115_pc_alm_beta.json").read_text(
            encoding="utf-8"
        )
    )
    box = dict(data["box"])
    schedule = schedule_for_box(box, "cpu")
    assert (schedule.fidelity, schedule.epochs) == ("L2", 20)
    assert claim_price_seconds(
        _CELL_PRICE,
        pilot_epochs=5,
        claim_epochs=schedule.epochs,
        arms=2,
        seeds=5,
    ) == pytest.approx(_CELL_PRICE * 4.0 * 2 * 5)
