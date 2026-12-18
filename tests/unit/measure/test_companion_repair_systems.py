"""The companion-repair catalogue reaches the digital primitives the star misses.

The one-axis star moves one axis from the reference, so a primitive whose
declared void rule needs a companion axis has no legal one-axis cell. The
missing set is derived from the registry and the star, never copied: a new
active digital primitive or a new void rule changes the set by itself.
"""

from __future__ import annotations

import pytest

from computronium.measure.systems import (
    AXES,
    arm,
    companion_systems,
    every_option_systems,
    reference_system,
    refusal_for,
)
from computronium.primitives.population import active_digital_values


def _missing() -> tuple[tuple[str, str], ...]:
    """The active digital values no legal one-axis cell on digits reaches."""
    star = every_option_systems("digits", device="cpu")
    present = {
        (axis, str(getattr(system, axis)))
        for system in star
        if refusal_for(system, "digits", device="cpu") is None
        for axis in AXES
    }
    return tuple(value for value in active_digital_values() if value not in present)


@pytest.mark.timeout(120)
def test_every_missing_digital_primitive_has_a_legal_companion_repair() -> None:
    missing = _missing()
    assert missing, "the star reaches every active digital primitive"

    repairs = companion_systems("digits", targets=missing, device="cpu")
    covered = {
        (axis, str(getattr(system, axis))) for system in repairs for axis in AXES
    }
    assert len(repairs) <= len(missing)
    assert len({system.cell_key() for system in repairs}) == len(repairs)
    assert all(system.substrate == "digital" for system in repairs)
    assert all(
        refusal_for(system, "digits", device="cpu") is None for system in repairs
    )

    reference = reference_system("digits", device="cpu")
    task_gaps = set(missing) - covered
    for axis, value in task_gaps:
        reason = refusal_for(arm(reference, axis, value), "digits", device="cpu")
        assert reason is not None and "task" in reason, (axis, value, reason)
