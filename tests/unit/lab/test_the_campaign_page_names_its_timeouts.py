"""Lock V9: the campaign's page names a timeout, never a closed cycle.

A timeout spends a chunk and appends no cell key: a run that names it as a
closed cycle shrinks the ledger while the law is unchanged. The page reads
the ledger's own rows, so the watchdog's mechanism is the name.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab.cli import _campaign_page
from computronium.lab.config import LabConfig
from computronium.lab.defects import Defect, open_defects, record
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path


def test_a_timeout_is_named_and_appends_no_cell(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    record(
        store,
        Defect(
            task="cartpole",
            box=Box().to_dict(),
            cause="error",
            mechanism="the cell's cost model / watchdog",
            probe="uv run comp pilot --task cartpole",
            test="tests/unit/lab/test_pilot.py::test_a_watchdog_is_twice_the_price",
        ),
    )
    page = _campaign_page(
        LabConfig(task="cartpole"),
        [("cartpole", "thin")],
        store,
        errors=0,
        last_error="",
    )
    assert "timeouts: 1" in page
    assert "a timeout appends no cell key" in page
    assert "cells: 0" in page
    assert len(open_defects(store)) == 1


def test_a_page_without_a_timeout_names_zero(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    page = _campaign_page(
        LabConfig(task="cartpole"),
        [("cartpole", "thin")],
        store,
        errors=0,
        last_error="",
    )
    assert "timeouts: 0" in page
    assert "errors: 0" in page


def test_a_second_campaign_declares_the_cumulative_spend(tmp_path: Path) -> None:
    """The page names the store's declared spend, not only the last run's."""
    from computronium.lab.schedule import declared_hours

    store = Store(tmp_path / "lab.sqlite3")
    page = _campaign_page(
        LabConfig(store=store.path, hours=0.1),
        [("spiral", "untouched")],
        store,
        errors=0,
        last_error="",
        declared=1.1,
    )
    (tmp_path / "campaign.md").write_text(page, encoding="utf-8")

    assert "1.1 h declared (0.1 h this run)" in page
    assert declared_hours(store.path, 0.0) == 1.1
