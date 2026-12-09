"""Lock V1: the HPO space is every declared knob, not the update axis only."""

from __future__ import annotations

import argparse

from computronium.lab.cli import _knobs
from computronium.lab.config import LabConfig
from computronium.lab.knobs import declared


def test_the_default_search_space_is_every_declared_knob() -> None:
    made = _knobs(argparse.Namespace(knob=None), LabConfig())
    assert made == declared()
    assert len(made) == len(declared()) > 1


def test_a_declared_knob_override_narrows_the_space() -> None:
    made = _knobs(argparse.Namespace(knob=["update.step_size:1e-5:1e-1"]), LabConfig())
    assert set(made) == {"update.step_size"}
    assert (made["update.step_size"].lo, made["update.step_size"].hi) == (1e-5, 1e-1)
