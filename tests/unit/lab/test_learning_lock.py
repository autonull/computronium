"""Lock: a feedforward gradient cell learns, and the kernel gate holds.

The lab's plumbing tests all passed while every feedforward cell sat at chance.
The missing lock is the outcome one: the composed cell must learn its task at a
workable box. Measured 2026-12-07, digits/feedforward/L1, lr 0.05, 20 epochs:
0.9222 without the algorithm kernel and 0.0778 with it — the kernel's
``update_weights`` is plain SGD, so it matches the composed step once and
diverges once the momentum buffer fills.
"""

from __future__ import annotations

import pytest

from computronium.lab.cell import CellSpec, run_cell
from computronium.lab.space import Box

WORKABLE_EPOCHS = 20
WORKABLE_STEP_SIZE = 0.05
#: Measured 0.9222 at seed 0; a re-attached kernel measures 0.0778 here.
LEARNING_BAR = 0.80


def _cell(**params: float) -> CellSpec:
    return CellSpec(
        box=Box(
            params=(
                ("update.step_size", WORKABLE_STEP_SIZE),
                *params.items(),
            )
        ),
        task="digits",
        seed=0,
        epochs=WORKABLE_EPOCHS,
        fidelity="L1",
        param_budget=50_000,
        threads=1,
    )


@pytest.mark.timeout(300)
def test_a_gradient_cell_learns_its_task() -> None:
    """The default box clears chance by a wide margin; a kernel rung does not."""
    result = run_cell(_cell())

    assert result.status == "ok", result.error
    accuracy = result.metrics.get("val_acc")
    assert accuracy is not None
    assert accuracy > LEARNING_BAR, (
        f"val_acc={accuracy:.4f}: the cell is not training. With the "
        f"backprop kernel attached this cell measures 0.0778"
    )


@pytest.mark.timeout(300)
def test_a_boolean_knob_reaches_the_config() -> None:
    """A box stores floats; a bool knob must still reach its config."""
    result = run_cell(_cell(**{"credit.train_biases": 1.0}))

    assert result.status == "ok", result.error
    accuracy = result.metrics.get("val_acc")
    assert accuracy is not None
    assert accuracy > LEARNING_BAR
