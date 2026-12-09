"""Lock V3: the HPO bracket is successive halving under a total cell budget."""

from __future__ import annotations

import itertools

from computronium.lab.cell import CellResult
from computronium.lab.search import Knob, SearchPlan, _halving_sizes, search
from computronium.lab.space import Box


class _Pool:
    """A pool that measures a score without spending a cell."""

    def __init__(self) -> None:
        self.seen: list[object] = []

    def map(self, specs):
        self.seen.extend(specs)
        return [
            CellResult(
                spec=spec,
                status="ok",
                metrics={
                    "val_acc": 1.0
                    - abs(float(spec.box.params_dict()["update.step_size"]) - 0.1)
                },
            )
            for spec in specs
        ]


def test_the_bracket_spends_no_more_cells_than_its_budget() -> None:
    sizes = _halving_sizes(16, 2, 2)
    assert sum(sizes) <= 16
    assert all(
        following <= (previous + 1) // 2
        for previous, following in itertools.pairwise(sizes)
    )


def test_the_search_promotes_the_best_arm_to_the_higher_rung() -> None:
    pool = _Pool()
    report = search(
        "xor",
        Box(),
        {"update.step_size": Knob(1e-3, 1.0, log=True)},
        SearchPlan(trials=16, epochs=1, promotion_epochs=3, eta=2),
        pool=pool,
    )
    assert report.rungs
    assert report.rungs[0].promoted > 0
    assert report.best is not None
    assert report.best.epochs == 3
    assert len(pool.seen) <= 16
    assert len(report.results) <= 16
