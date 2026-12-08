"""Lock: each axis ladders the knob it declares, inside the range it declares.

Measured 2026-12-07 (TODO127 D18): the sweep took a factory's first float as
the ladder and it was the wrong knob twice over — ``beta`` was inactive for
six credit primitives (30 illegal rows) and ``gamma`` was not a schema
parameter at all (10 inert cells). ``update.step_size`` was declared
1e-5..0.1 while five rules read 0.80–0.88 at 1.0, so the ladder walked a
range that could not contain their working point (D19).
"""

from __future__ import annotations

from computronium.lab import knobs
from computronium.lab.space import AXES, Box


def test_every_axis_names_the_knob_it_ladders() -> None:
    declared = knobs.declared()
    for axis in AXES:
        key = knobs.key_for(axis)
        assert key is not None
        assert key.partition(".")[0] == axis
        assert key in declared


def test_a_declared_ladder_is_not_degenerate() -> None:
    """A log ladder from 0 emits one point five times; no declared knob does."""
    for key, knob in knobs.declared().items():
        assert knob.lo < knob.hi, key
        assert not (knob.log and knob.lo <= 0.0), key


def test_the_update_range_contains_the_measured_working_point() -> None:
    """Five rules read 0.80–0.88 at 1.0 (digits, 2026-12-07); 1.0 is in range."""
    bounds = knobs.domain("update.step_size")
    assert bounds is not None
    lo, hi, _log = bounds
    assert lo < 1.0 <= hi


def test_a_rule_ladders_only_a_knob_its_row_accepts() -> None:
    assert knobs.reads("credit.feedback_scale", Box(credit="local_goodness"))
    assert not knobs.reads("credit.feedback_scale", Box(credit="pepita"))


def test_a_ladder_outside_the_declaration_is_clamped_to_it() -> None:
    assert knobs.clamp("update.step_size", 0.1, 100.0) == (0.1, 1.0)
