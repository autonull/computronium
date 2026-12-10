"""Lock W3: a screen names its arms; a typo prices no task.

``comp law`` spends two cells per arm, so the unnamed command reads the
whole queue. A screen names the reopened defects it prices, and a prefix
that matches none or several is refused before a cell runs.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.lab.cli import _select_defects
from computronium.lab.defects import Defect, record
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path


def _below(store: Store, box: Box) -> Defect:
    defect = Defect(
        task="xor",
        box=box.to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task xor",
        test="tests/unit/lab/test_triage.py::test_below_the_best_point_is_a_defect",
    )
    record(store, defect)
    return defect


def test_a_prefix_selects_the_one_defect_it_names(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    first = _below(store, Box())
    second = _below(store, Box(update="adam"))
    assert _select_defects([first, second], [first.key[:8]]) == [first]


def test_the_unselected_queue_is_still_every_arm(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    first = _below(store, Box())
    second = _below(store, Box(update="adam"))
    assert _select_defects([first, second], None) == [first, second]


def test_an_unknown_prefix_is_refused_before_a_cell(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    first = _below(store, Box())
    with pytest.raises(ValueError, match="names 0 open defects"):
        _select_defects([first], ["zzzz"])


def test_an_ambiguous_prefix_is_refused_before_a_cell(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    first = _below(store, Box())
    second = _below(store, Box(update="adam"))
    with pytest.raises(ValueError, match="names 2 open defects"):
        _select_defects([first, second], [""])
