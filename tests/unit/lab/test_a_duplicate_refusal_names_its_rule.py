"""Lock V10: a refusal is its rule's, even when its message is a value.

The fix lane's first batch found the gap: a `diffusion × gradient` box was
recorded as a law defect whose lock path no test answers, because a
duplicate check in ``validate`` raised a value message
(``credit.credit_type='gradient' is incompatible``) instead of the rule's
name. The rule lives once, in the constraint registry; the judge reads it
over the box, and the plan reads the rule's lock.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.core.exceptions import StructuralVoidError
from computronium.experiment.kernel.compose import compose_configs
from computronium.experiment.schema.coordinate import Coordinate
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect, open_defects, quarantine, record
from computronium.lab.round import ledger_work
from computronium.lab.space import Box
from computronium.lab.store import Store
from computronium.lab.triage import QUARANTINE_LOCK, rule_for_box, triage

if TYPE_CHECKING:
    from pathlib import Path

RULE = "diffusion_dynamics_credit"
VALUE_MESSAGE = (
    "credit.credit_type='gradient' is incompatible "
    "(diffusion dynamics produce non-differentiable settled state)"
)


def _refused(box: Box, message: str) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="digits", seed=0, epochs=10),
        status="error",
        cause="illegal",
        error=message,
    )


def test_the_composer_names_the_registry_rule() -> None:
    """A duplicate value message is not the composer's only word."""
    coordinate = Coordinate(
        substrate="digital",
        geometry="recurrent",
        dynamics="diffusion",
        plasticity="null",
        credit="gradient",
        update="euclidean",
        params={},
    )
    with pytest.raises(StructuralVoidError) as raised:
        compose_configs(
            coordinate=coordinate,
            geometry={},
            input_shape=(1, 8, 8),
            output_dim=10,
        )
    assert str(raised.value).startswith(f"{RULE}:")


def test_a_value_message_is_illegal_by_its_box() -> None:
    box = Box(dynamics="diffusion", credit="gradient")
    assert rule_for_box(box.to_dict()) == RULE

    verdict = triage(_refused(box, VALUE_MESSAGE), rung=3)

    assert verdict.kind == "illegal"
    assert verdict.mechanism == RULE
    assert verdict.test == QUARANTINE_LOCK


def test_an_error_that_never_reached_the_freeze_is_a_defect() -> None:
    """The box answers only for a row the freeze refused."""
    box = Box(dynamics="diffusion", credit="gradient")
    row = CellResult(
        spec=CellSpec(box=box, task="digits", seed=0, epochs=10),
        status="error",
        error="RuntimeError: the tensor is NaN",
    )

    verdict = triage(row, rung=3)

    assert verdict.kind == "defect"


def test_a_stale_quarantine_closes_on_its_rule(tmp_path: Path) -> None:
    """A row recorded before its rule was named still closes on the rule."""
    store = Store(tmp_path / "lab.sqlite3")
    box = Box(dynamics="diffusion", credit="gradient").to_dict()
    defect = Defect(
        task="digits",
        box=box,
        cause="error",
        mechanism=VALUE_MESSAGE,
        probe="uv run comp triage --task digits",
        test="tests/unit/lab/test_defect_credit_credit_type__gradient__is_incompa.py",
    )
    record(store, defect)

    refused = CellResult(
        spec=CellSpec(
            box=Box(dynamics="diffusion", credit="gradient"),
            task="digits",
            seed=0,
            epochs=10,
        ),
        status="error",
        cause="illegal",
        error=(
            "geometry.topology_type='feedforward' requires one of ['recurrent'] "
            "(diffusion dynamics requires recurrent geometry)"
        ),
    )

    assert (
        quarantine(
            store,
            "digits",
            box,
            mechanism=RULE,
            test_passed=True,
            refusal=refused,
        )
        == 1
    )
    assert open_defects(store) == []


def test_the_plan_reads_the_rules_lock(tmp_path: Path) -> None:
    """A plan's job locks the rule, not the dead path the row recorded."""
    store = Store(tmp_path / "lab.sqlite3")
    defect = Defect(
        task="digits",
        box=Box(dynamics="diffusion", credit="gradient").to_dict(),
        cause="error",
        mechanism=VALUE_MESSAGE,
        probe="uv run comp triage --task digits",
        test="tests/unit/lab/test_defect_credit_credit_type__gradient__is_incompa.py",
    )
    record(store, defect)

    work = ledger_work(open_defects(store))

    assert work[0].test == QUARANTINE_LOCK
