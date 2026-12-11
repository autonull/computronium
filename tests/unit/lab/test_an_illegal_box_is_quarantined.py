"""Lock V4: an illegal box is quarantined, not retested as a training defect.

The freeze refuses a void pairing at compose, naming its rule. That refusal
is not a failed measurement: the law never ran, so a training retest can
never pass and would hold the defect open forever. The judge calls it
``illegal``, and its quarantine closes only on a fresh refusal that names
the same rule.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect, open_defects, quarantine, record
from computronium.lab.space import Box
from computronium.lab.store import Store
from computronium.lab.triage import triage

if TYPE_CHECKING:
    from pathlib import Path

RULE = "sequence_credit_requires_recurrent_geometry"
MESSAGE = f"{RULE}: A time-major credit reads (time, batch, input)"


def _refusal(box: Box, *, message: str = MESSAGE) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="breast_cancer", seed=0, epochs=10),
        status="error",
        error=message,
    )


def test_a_refusal_is_illegal_and_names_its_rule() -> None:
    verdict = triage(_refusal(Box(credit="eligibility_prop")), rung=3)
    assert verdict.kind == "illegal"
    assert verdict.mechanism == RULE
    assert verdict.test == "tests/unit/lab/test_an_illegal_box_is_quarantined.py"
    assert verdict.is_work


def test_a_failed_measurement_is_still_a_defect() -> None:
    row = _refusal(Box(update="adam"), message="RuntimeError: the tensor is NaN")
    verdict = triage(row, rung=3)
    assert verdict.kind == "defect"
    assert verdict.mechanism != RULE


def test_a_quarantine_closes_only_on_a_refusal_that_names_its_rule(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    box = Box(credit="eligibility_prop").to_dict()
    defect = Defect(
        task="breast_cancer",
        box=box,
        cause="error",
        mechanism=RULE,
        probe="uv run comp triage --task breast_cancer",
        test="tests/unit/lab/test_an_illegal_box_is_quarantined.py",
    )
    record(store, defect)
    assert (
        quarantine(
            store,
            "breast_cancer",
            box,
            mechanism=RULE,
            test_passed=False,
            refusal=_refusal(Box(credit="eligibility_prop")),
        )
        == 0
    )
    assert (
        quarantine(
            store,
            "breast_cancer",
            box,
            mechanism=RULE,
            test_passed=True,
            refusal=_refusal(
                Box(credit="eligibility_prop"), message="ValueError: other"
            ),
        )
        == 0
    )
    assert open_defects(store) == [defect]
    assert (
        quarantine(
            store,
            "breast_cancer",
            box,
            mechanism=RULE,
            test_passed=True,
            refusal=_refusal(Box(credit="eligibility_prop")),
        )
        == 1
    )
    assert open_defects(store) == []


def test_a_green_row_cannot_close_a_quarantine(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    box = Box(credit="eligibility_prop").to_dict()
    record(
        store,
        Defect(
            task="breast_cancer",
            box=box,
            cause="error",
            mechanism=RULE,
            probe="uv run comp triage --task breast_cancer",
            test="tests/unit/lab/test_an_illegal_box_is_quarantined.py",
        ),
    )
    green = CellResult(
        spec=CellSpec(box=Box(credit="eligibility_prop"), task="breast_cancer", seed=0),
        status="ok",
        metrics={"val_acc": 0.9},
    )
    assert (
        quarantine(
            store,
            "breast_cancer",
            box,
            mechanism=RULE,
            test_passed=True,
            refusal=green,
        )
        == 0
    )
    assert len(open_defects(store)) == 1
    assert json.loads(json.dumps(open_defects(store)[0].box)) == box


def test_a_rule_that_moved_closes_on_the_green_retest(tmp_path: Path) -> None:
    """The composer stops refusing: its fresh green row resolves the defect."""
    from computronium.lab import fix

    store = Store(tmp_path / "lab.sqlite3")
    box = Box(credit="eligibility_prop").to_dict()
    defect = Defect(
        task="breast_cancer",
        box=box,
        cause="error",
        mechanism=RULE,
        probe="uv run comp triage --task breast_cancer",
        test="tests/unit/lab/test_an_illegal_box_is_quarantined.py",
    )
    record(store, defect)
    green = CellResult(
        spec=CellSpec(box=Box(credit="eligibility_prop"), task="breast_cancer", seed=0),
        status="ok",
        metrics={"val_acc": 0.9},
    )
    store.append(green)

    outcome = fix.quarantine(
        defect,
        store,
        rule=RULE,
        lock_runner=lambda _test: (True, "4 passed"),
        retest=lambda: green,
    )

    assert outcome.moved
    assert outcome.closed
    assert "no longer refuses" in outcome.reason
    assert open_defects(store) == []
