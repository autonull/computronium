"""The ladder's plan spends rung 0 only (TODO119 P4).

The ladder ran rungs 1-2 (~8 min) and only then printed the rung-3 price
(~64 min for `local_goodness`), so a session paid the ladder before it could
decide against the claim. The plan composes, names the knob and its points,
and prices the claim without a cell.
"""

from __future__ import annotations

from computronium.experiment.sec_ladder import plan_box_ladder

_BOX = {
    "substrate": "digital",
    "geometry": "feedforward",
    "dynamics": "instantaneous",
    "plasticity": "null",
    "credit": "local_goodness",
    "update": "euclidean",
    "geometry.hidden_dim": 128,
    "geometry.num_layers": 2,
    "update.step_size": 0.01,
    "credit.readout_error": True,
    "fidelity": "L2",
    "epochs": 1,
    "batch_limit": 1,
    "batch_size": 32,
    "steps_per_task": 0,
    "budget_id": "base-vision",
    "task_id": "mnist",
    "param_budget": 150000,
    "device": "cpu",
    "precision": "fp32",
    "num_workers": 0,
}


def test_the_plan_stats_rung_zero_and_prices_the_claim() -> None:
    plan = plan_box_ladder(_BOX, device="cpu")
    assert plan.zero.status == "composed"
    assert plan.price_s is not None
    assert plan.price_s > 0
    assert plan.to_dict()["rung3_price_s"] == plan.price_s


def test_the_plan_names_the_knob_and_its_points() -> None:
    plan = plan_box_ladder(_BOX, device="cpu")
    assert plan.knob == "credit.readout_error"
    assert plan.points
    assert all(isinstance(point, float) for point in plan.points)


def test_a_refused_box_has_no_plan() -> None:
    plan = plan_box_ladder(
        {**_BOX, "geometry": "feedforward", "credit": "surrogate"}, device="cpu"
    )
    assert plan.zero.status == "refused"
    assert plan.knob is None
    assert plan.points == ()
