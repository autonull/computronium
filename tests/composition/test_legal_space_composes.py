"""G0 — the full stratified composition gate over the declared-legal space.

The invariant: a cell the space declares legal must run one step, or the space
must refuse it by name. This test is the "all defects fixed" evidence; an empty
raise list *is* the result. It is slow (minutes) because it sweeps the
interaction layers, so it runs at a fix batch or round close, never per commit.
"""

from __future__ import annotations

import pytest

from computronium.experiment.evidence.composition_gate import (
    LAYERS,
    Verdict,
    gate_verdicts,
    layer_cells,
)

pytestmark = [
    pytest.mark.slow,
    pytest.mark.timeout(1800),
]


@pytest.fixture(scope="module")
def verdicts() -> tuple[Verdict, ...]:
    return gate_verdicts()


def test_every_declared_legal_cell_composes_or_is_refused(
    verdicts: tuple[Verdict, ...],
) -> None:
    """Every declared-legal cell in the stratified gate runs one step."""
    raises = [v for v in verdicts if v.status == "raises"]
    assert not raises, "\n".join(
        f"{v.layer} {v.task} "
        + ", ".join(f"{axis}={name}" for axis, name in v.selection)
        + f": {v.defect}"
        for v in raises
    )


def test_the_gate_sweeps_every_interaction_layer() -> None:
    """Each layer the defects span contributes at least one legal cell."""
    for layer in LAYERS:
        assert list(layer_cells(layer)), layer.name


def test_every_reproducer_is_in_the_gate_evidence(
    verdicts: tuple[Verdict, ...],
) -> None:
    """The reproducers ride the gate's evidence, not a second list."""
    names = {v.layer for v in verdicts}
    assert {"D1", "D2", "D3", "D4", "D5"} <= names
