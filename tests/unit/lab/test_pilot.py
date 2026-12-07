"""The cost model: a watchdog is twice the measured cell, startup included."""

from __future__ import annotations

import pytest

from computronium.lab import pilot
from computronium.lab.space import Box


def test_a_watchdog_is_twice_the_price_with_the_startup() -> None:
    measured = pilot.Price(
        task="xor", fidelity="L0", epochs=1, startup_s=4.0, cell_s=0.5
    )
    assert measured.walltime_s == pytest.approx(4.5)
    assert measured.watchdog_for(1) == pytest.approx(9.0)
    assert measured.watchdog_for(3) == pytest.approx(11.0)


def test_a_pilot_measures_both_terms() -> None:
    measured = pilot.price(
        "xor", Box(), epochs=1, batch_limit=1, threads=1, bootstrap_s=300
    )
    assert measured.startup_s > 0
    assert measured.cell_s > 0
    assert measured.watchdog_for(1) > measured.walltime_s
