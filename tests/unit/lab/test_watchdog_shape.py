"""A watchdog is priced for the run's shape: its box and its worker count.

Measured 2026-12-07 on digits: muon's cell costs 11 s alone and 45 s in a
three-worker pool, while the reference costs 3.8 s. A cap priced from the
reference at one worker recorded four healthy update rules as `timeout`.
"""

from __future__ import annotations

import pytest

from computronium.lab import cli, pilot
from computronium.lab.config import LabConfig
from computronium.lab.space import Box


def test_the_watchdog_charges_the_worker_count() -> None:
    price = pilot.Price(
        task="digits", fidelity="L0", epochs=10, startup_s=6.0, cell_s=4.0
    )

    solo = price.watchdog_for(10, workers=1)
    pooled = price.watchdog_for(10, workers=3)

    assert solo == pytest.approx(20.0)
    assert pooled == pytest.approx(60.0)


def test_the_watchdog_defaults_to_one_worker() -> None:
    price = pilot.Price(
        task="digits", fidelity="L0", epochs=10, startup_s=6.0, cell_s=4.0
    )

    assert price.watchdog_for(10) == pytest.approx(price.watchdog_for(10, workers=1))


def test_the_cell_timeout_charges_the_run_worker_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    price = pilot.Price(
        task="digits", fidelity="L1", epochs=10, startup_s=6.0, cell_s=12.0
    )
    monkeypatch.setattr(cli, "_price", lambda *args, **kwargs: price)
    config = LabConfig(task="digits", workers=3)

    assert cli._timeout(config, 10, Box()) == pytest.approx(
        price.watchdog_for(10, workers=3)
    )
