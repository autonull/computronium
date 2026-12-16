"""The companion-repair catalogue reaches the digital primitives the star misses.

The one-axis star moves one axis from the reference, so a primitive whose
declared void rule needs a companion axis has no legal one-axis cell. The
companion repair moves the fewest companion axes, keeping the digital base.
"""

from __future__ import annotations

from computronium.measure.systems import (
    AXES,
    companion_systems,
    every_option_systems,
    refusal_for,
)

MISSING_DIGITAL_VALUES = (
    ("dynamics", "diffusion"),
    ("dynamics", "error_predictive_coding"),
    ("dynamics", "pc_alm"),
    ("dynamics", "predictive_settling"),
    ("dynamics", "spike_integration"),
    ("credit", "pc_alm"),
    ("credit", "surrogate"),
    ("credit", "thermodynamic_contrast"),
)


def test_every_missing_digital_primitive_has_a_legal_companion_repair() -> None:
    star = every_option_systems("digits", device="cpu")
    for axis, value in MISSING_DIGITAL_VALUES:
        assert not any(
            str(getattr(system, axis)) == value
            and refusal_for(system, "digits", device="cpu") is None
            for system in star
        ), f"{axis}={value} was reachable from the one-axis star"

    repairs = companion_systems("digits", targets=MISSING_DIGITAL_VALUES, device="cpu")
    covered = {
        (axis, str(getattr(system, axis))) for system in repairs for axis in AXES
    }
    assert covered.issuperset(MISSING_DIGITAL_VALUES)
    assert len(repairs) == 7  # one cell covers dynamics=pc_alm and credit=pc_alm
    assert len({system.cell_key() for system in repairs}) == len(repairs)
    assert all(
        refusal_for(system, "digits", device="cpu") is None for system in repairs
    )
