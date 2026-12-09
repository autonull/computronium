"""The lab end to end: a star run, a stored census and a rendered report.

The two star runs are ``slow``: a full bracket is minutes, not seconds, and
the per-commit lane skips it. Their timeout is a ceiling under load, not a
budget: the short search below is the fast smoke test.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.lab.cli import main
from computronium.lab.search import Knob, SearchPlan, search
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.slow
@pytest.mark.timeout(600)
def test_a_star_run_writes_rows_and_a_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "lab.sqlite3"
    report = tmp_path / "report.md"
    code = main([
        "star",
        "--task",
        "xor",
        "--seeds",
        "1",
        "--workers",
        "2",
        "--limit",
        "1",
        "--store",
        str(store),
        "--report",
        str(report),
    ])
    assert code == 0
    rows = Store(store).results(task="xor")
    assert len(rows) >= 3
    assert any(row.status == "ok" for row in rows)
    text = report.read_text(encoding="utf-8")
    assert "## Census" in text
    assert "## Star contrasts" in text
    assert "## Pareto" in text
    assert "coordinate" in text or "claim" in text
    assert "running" in capsys.readouterr().out


@pytest.mark.slow
@pytest.mark.timeout(600)
def test_a_star_rerun_measures_nothing_twice(tmp_path: Path) -> None:
    store = tmp_path / "lab.sqlite3"
    report = tmp_path / "report.md"
    args = [
        "star",
        "--task",
        "xor",
        "--seeds",
        "1",
        "--workers",
        "1",
        "--limit",
        "1",
        "--store",
        str(store),
        "--report",
        str(report),
    ]
    assert main(args) == 0
    first = len(Store(store).results(task="xor"))
    assert main(args) == 0
    assert len(Store(store).results(task="xor")) == first


@pytest.mark.timeout(300)
def test_a_short_search_carries_its_best_box() -> None:
    report = search(
        "xor",
        Box(),
        {"update.step_size": Knob(1e-4, 1e-1, log=True)},
        SearchPlan(
            trials=2,
            workers=2,
            epochs=1,
            batch_limit=1,
            promotion_epochs=1,
            timeout_s=120,
        ),
    )
    assert report.trials == 2
    assert report.metric == "val_acc"
    assert report.results
    assert report.best is not None
    assert report.best_score is not None
