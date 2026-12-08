"""F1 — a pilot that cannot complete records a row, it does not abort the sweep."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.lab import cli, pilot
from computronium.lab.config import LabConfig
from computronium.lab.space import Box

if TYPE_CHECKING:
    from pathlib import Path


def test_a_failed_pilot_falls_back_instead_of_aborting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _raise(*args: object, **kwargs: object) -> pilot.Price:
        msg = "pilot digits: error: graph topology requires edge_index"
        raise ValueError(msg)

    monkeypatch.setattr(pilot, "price", _raise)
    config = LabConfig(
        task="digits",
        store=tmp_path / "lab.sqlite3",
        report=tmp_path / "report.md",
        pilot=tmp_path / "pilot.json",
    )

    price = cli._price(config, 10, Box(geometry="graph"))

    assert price.epochs == 10
    assert price.box == Box(geometry="graph").key()
    assert cli._timeout(config, 10, Box(geometry="graph")) == pytest.approx(
        cli.FALLBACK_WATCHDOG_S
    )
    assert not config.pilot.exists(), "a failed pilot is not a price"
