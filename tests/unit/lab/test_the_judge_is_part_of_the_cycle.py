"""Lock: the judge is part of the cycle, not a separate command.

Measured 2026-12-09: a `digits` campaign cycle spent 25 cells and queued
no defect, so its page said "open defects: 0" while the cells it measured
were below the bar. The star and the campaign cycle now write the ledger
they print; `comp triage` remains the command that re-judges a store.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import cli
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.config import LabConfig
from computronium.lab.defects import open_defects
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def _row(value: float) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(), task="digits", seed=0, epochs=1),
        status="ok",
        metrics={"val_acc": value},
        ruler="val_acc",
        direction="maximize",
        bar=0.5,
        epochs=1,
    )


def test_only_a_work_row_reaches_the_ledger(tmp_path: Path) -> None:
    store = Store(tmp_path / "run.sqlite3")
    config = LabConfig(task="digits")

    queued = cli._queue_defects(config, store, [_row(0.2), _row(0.9)], rung=3)

    assert queued == 1
    assert [defect.task for defect in open_defects(store)] == ["digits"]


def test_a_campaign_star_queues_the_defects_it_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store_path = tmp_path / "run.sqlite3"
    store = Store(store_path)
    monkeypatch.setattr(cli, "_tune_reference", lambda *_a, **_k: Box())
    monkeypatch.setattr(cli, "_levels", lambda *_a, **_k: {})
    monkeypatch.setattr(
        cli, "_tune_arms", lambda _config, _store, boxes, _knobs, **_k: boxes
    )
    monkeypatch.setattr(cli, "_run", lambda *_a, **_k: [_row(0.2)])
    monkeypatch.setattr(cli, "_write_report", lambda *_a, **_k: "")

    cli._campaign_star(LabConfig(store=store_path, task="digits"), store, "digits")

    defects = open_defects(store)
    assert len(defects) == 1
    assert defects[0].test.endswith("::test_below_the_best_point_is_a_defect")
