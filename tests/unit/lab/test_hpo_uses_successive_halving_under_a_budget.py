"""Lock V3: the HPO bracket is successive halving under a total cell budget."""

from __future__ import annotations

import itertools

from computronium.lab.cell import CellResult
from computronium.lab.search import (
    Choice,
    Knob,
    SearchPlan,
    _halving_sizes,
    _spec,
    search,
)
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


def test_a_choice_draws_a_primitive_into_the_box() -> None:
    """TPE samples an axis's primitives, then the numeric knobs on that box."""
    import optuna

    study = optuna.create_study()
    trial = study.ask()
    spec = _spec(
        trial,
        Box(),
        {"geometry": Choice(("feedforward", "conv"))},
        "xor",
        0,
        SearchPlan(),
        fidelity="L0",
        epochs=1,
    )
    assert spec.box.geometry in {"feedforward", "conv"}
    assert trial.params["geometry"] == spec.box.geometry


def test_the_search_explores_the_axes_as_choices() -> None:
    class _ChoicePool:
        def __init__(self) -> None:
            self.seen: list[object] = []

        def map(self, specs):
            self.seen.extend(specs)
            return [
                CellResult(spec=spec, status="ok", metrics={"val_acc": 0.5})
                for spec in specs
            ]

    pool = _ChoicePool()
    report = search(
        "xor",
        Box(),
        {"geometry": Choice(("feedforward", "conv"))},
        SearchPlan(trials=16, epochs=1, promotion_epochs=3, eta=2),
        pool=pool,
    )
    assert report.best is not None
    assert report.best.box.geometry in {"feedforward", "conv"}
    assert {spec.box.geometry for spec in pool.seen} <= {"feedforward", "conv"}


def test_the_search_spends_only_on_legal_boxes() -> None:
    """An illegal categorical draw is refused for free, never measured."""
    from computronium.lab.rungs import compatibility_rule

    class _LegalPool:
        def __init__(self) -> None:
            self.seen: list[object] = []

        def map(self, specs):
            self.seen.extend(specs)
            return [
                CellResult(spec=spec, status="ok", metrics={"val_acc": 0.5})
                for spec in specs
            ]

    pool = _LegalPool()
    report = search(
        "citeseer",
        Box(),
        {"geometry": Choice(("feedforward", "graph"))},
        SearchPlan(trials=8, epochs=1, promotion_epochs=3, eta=2),
        pool=pool,
    )
    assert pool.seen
    assert all(compatibility_rule(spec) is None for spec in pool.seen)
    assert report.best is not None


def test_the_space_choices_respect_the_level_limit() -> None:
    from computronium.lab.cli import _config, _parser, _space_knobs

    args = _parser().parse_args(["search", "--space", "--limit", "2"])
    knobs = _space_knobs(args, _config(args))
    choices = [knob for knob in knobs.values() if isinstance(knob, Choice)]
    assert choices and all(len(knob.values) <= 2 for knob in choices)


def test_a_study_is_named_by_its_space() -> None:
    """A changed choice set is a new study; the sampler never mixes them."""
    from computronium.lab.cli import _study_name

    store = __import__("pathlib").Path("digits.sqlite3")
    two = _study_name("digits", store, {"geometry": Choice(("a", "b"))})
    three = _study_name("digits", store, {"geometry": Choice(("a", "b", "c"))})
    assert two != three
    assert two == _study_name("digits", store, {"geometry": Choice(("a", "b"))})


def test_a_warm_start_is_the_first_trial() -> None:
    pool = _Pool()
    search(
        "xor",
        Box(),
        {"update.step_size": Knob(1e-3, 1.0, log=True)},
        SearchPlan(
            trials=8,
            epochs=1,
            promotion_epochs=3,
            eta=2,
            warm_start={"update.step_size": 0.01},
        ),
        pool=pool,
    )
    first = pool.seen[0]
    assert first.box.params_dict()["update.step_size"] == 0.01


def test_the_tuned_box_is_the_store_best_at_the_prefix(tmp_path) -> None:
    from computronium.lab.cell import CellSpec
    from computronium.lab.cli import _tunable_box
    from computronium.lab.store import Store

    store = Store(tmp_path / "lab.sqlite3")
    low = Box(geometry="feedforward", params=(("update.step_size", 0.1),))
    high = Box(geometry="conv", params=(("update.step_size", 0.01),))
    for box, score in ((low, 0.4), (high, 0.9)):
        store.append(
            CellResult(
                spec=CellSpec(box=box, task="xor", seed=0, epochs=3),
                status="ok",
                metrics={"val_acc": score},
                ruler="val_acc",
                direction="maximize",
            )
        )
    box, params = _tunable_box(store, "xor", high.key()[:8], None)
    assert box == high
    assert params["update.step_size"] == 0.01
