"""The lab's pool: a timeout and a crash are rows, not exceptions."""

from __future__ import annotations

import pytest

from computronium.lab.cell import CellSpec
from computronium.lab.pool import Pool
from computronium.lab.space import Box


@pytest.mark.timeout(120)
def test_a_cell_over_its_watchdog_is_a_timeout_row() -> None:
    spec = CellSpec(box=Box(), task="xor", seed=1, timeout_s=0.001, threads=1)
    result = Pool(workers=1).run(spec)
    assert result.status == "timeout"
    assert result.error is not None
    assert "0.001" in result.error


@pytest.mark.timeout(120)
def test_an_unknown_task_is_an_error_row() -> None:
    spec = CellSpec(box=Box(), task="no_such_task", seed=1, timeout_s=60, threads=1)
    result = Pool(workers=1).run(spec)
    assert result.status == "error"
    assert result.error


@pytest.mark.timeout(300)
def test_two_cells_run_and_both_land() -> None:
    specs = [
        CellSpec(
            box=Box(),
            task="xor",
            seed=seed,
            epochs=1,
            batch_limit=1,
            timeout_s=120,
            threads=1,
        )
        for seed in (11, 12)
    ]
    results = list(Pool(workers=2).map(specs))
    assert len(results) == 2
    assert {result.spec.seed for result in results} == {11, 12}
    assert all(result.status == "ok" for result in results)
    assert all("val_acc" in result.metrics for result in results)
