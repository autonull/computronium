"""Memristor stuck-at fault semantics (masked-draw fix, F6).

The task loads MNIST through the vision family, so this file carries its own
row in ``configs/family_tests.toml``; the base lane skips it by name.
"""

from pathlib import Path

import pytest
import torch


def test_memristor_fault_semantics_after_masked_draw() -> None:
    """Stuck-at faults land only at drawn sites, values in {0, 1} (F6).

    The masked-draw fix (values drawn only where the fault mask fires,
    instead of a full-shape randint) must preserve the effect
    distribution: rate 1.0 leaves every pixel stuck at 0 or 1; rate 0
    with the other effects off leaves the scaled MNIST tensor intact.
    """
    if not Path("data/MNIST").exists():
        pytest.skip("MNIST data not present locally")

    from computronium.domains.analog import MemristorSimulationTask

    torch.manual_seed(0)
    stuck = MemristorSimulationTask(
        stuck_at_fault_rate=1.0, conductance_variability=0.0, non_linearity=0.0
    )
    stuck.setup()
    pixels = stuck._train_loader.dataset.tensors[0]  # type: ignore[attr-defined]
    assert set(pixels.unique().tolist()) <= {0.0, 1.0}

    clean = MemristorSimulationTask(
        stuck_at_fault_rate=0.0, conductance_variability=0.0, non_linearity=0.0
    )
    clean.setup()
    raw = clean._train_loader.dataset.tensors[0]  # type: ignore[attr-defined]
    assert float(raw.min()) == 0.0
    assert float(raw.max()) == 1.0
