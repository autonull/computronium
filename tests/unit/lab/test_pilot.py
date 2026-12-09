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


@pytest.mark.timeout(300)
def test_a_warm_pool_pays_the_startup_once() -> None:
    """R8 lock: on a warm lane the median priced startup is at most 2 s.

    Measured 2026-12-08 before B4: a cold pilot priced 6.31 s of startup
    (worker spawn plus torch/ontology import) and every priced box in a
    sweep paid it again. The pool now warms its workers once, outside every
    watchdog; only the first price on the lane carries the cold import.
    """
    from statistics import median

    from computronium.lab.pool import Pool

    pool = Pool(workers=1, timeout_s=300)
    try:
        prices = [
            pilot.price(
                "xor",
                Box(),
                epochs=1,
                batch_limit=1,
                threads=1,
                bootstrap_s=300,
                pool=pool,
            )
            for _ in range(3)
        ]
    finally:
        pool.close()
    startups = [price.startup_s for price in prices]
    assert median(startups) <= 2.0
    assert startups[-1] < startups[0]
