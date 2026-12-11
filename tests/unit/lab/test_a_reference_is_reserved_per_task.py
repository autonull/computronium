"""Lock V2: every task reserves its own reference, and a move is one axis."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab.cli import _reference, _save_reference
from computronium.lab.config import LabConfig
from computronium.lab.space import AXES, Box, star

if TYPE_CHECKING:
    from pathlib import Path


def test_a_reference_is_reserved_per_task(tmp_path: Path) -> None:
    store = tmp_path / "lab.sqlite3"
    xor = LabConfig(store=store, task="xor")
    digits = LabConfig(store=store, task="digits")
    _save_reference(xor, Box(update="adam"))
    _save_reference(digits, Box(update="lion"))
    assert _reference(xor).update == "adam"
    assert _reference(digits).update == "lion"
    assert _reference(xor).key() != _reference(digits).key()


def test_a_graph_task_control_is_its_first_legal_box(tmp_path: Path) -> None:
    """A graph task cannot read the empty box: its control is the graph."""
    from computronium.lab.cell import CellSpec
    from computronium.lab.rungs import compatibility_rule

    reference = _reference(LabConfig(store=tmp_path / "lab.sqlite3", task="citeseer"))

    assert reference.geometry == "graph"
    spec = CellSpec(box=reference, task="citeseer", seed=0, epochs=2)
    assert compatibility_rule(spec) is None


def test_a_flat_task_control_stays_the_empty_box(tmp_path: Path) -> None:
    assert _reference(LabConfig(store=tmp_path / "lab.sqlite3", task="xor")) == Box()


def test_every_treatment_differs_from_its_reference_in_one_axis() -> None:
    reference = Box()
    boxes = star(
        reference,
        {
            "substrate": ["analog"],
            "geometry": ["recurrent"],
            "dynamics": ["recurrent"],
            "plasticity": ["hebbian"],
            "credit": ["target_inversion"],
            "update": ["adam"],
        },
    )
    assert boxes[0] == reference
    for box in boxes[1:]:
        assert (
            len([
                axis for axis in AXES if getattr(box, axis) != getattr(reference, axis)
            ])
            == 1
        )
