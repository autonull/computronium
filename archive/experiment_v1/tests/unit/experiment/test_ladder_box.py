"""The box ladder: rungs 0-2 stop at the first definitive outcome (TODO117 P1).

Rung 0 is composition and one dry step, rung 1 is one L0 cell (does it train?),
rung 2 is the law's knob at L1. The cells are faked here: this lock is the
wiring, and the GPU pays for the numbers.
"""

from __future__ import annotations

import pytest

from computronium.experiment.kernel.evaluate import CellEvaluation
from computronium.experiment.sec_ladder import run_box_ladder, rung_zero

_BOX = {
    "substrate": "digital",
    "geometry": "feedforward",
    "dynamics": "instantaneous",
    "plasticity": "null",
    "credit": "target_inversion",
    "update": "euclidean",
    "geometry.hidden_dim": 128,
    "geometry.num_layers": 2,
    "credit.feedback_scale": 0.01,
    "update.step_size": 0.01,
    "fidelity": "L2",
    "epochs": 20,
    "batch_limit": 0,
    "batch_size": 32,
    "steps_per_task": 0,
    "budget_id": "base-vision",
    "task_id": "mnist",
    "param_budget": 150000,
    "device": "cpu",
    "precision": "fp32",
    "num_workers": 0,
}


def _box(**overrides: object) -> dict[str, object]:
    return {**_BOX, **overrides}


def _evaluate(val_acc: float = 0.6):
    def evaluate(coordinate, schedule):
        return CellEvaluation(
            metrics={"val_acc": val_acc},
            params={},
            param_count=1,
            walltime_s=0.1,
            epochs_completed=schedule.epochs,
            task_id=schedule.task_id,
        )

    return evaluate


def test_a_phantom_box_is_refused_at_rung_zero() -> None:
    """The space refuses the box before a cell: rung 0 is seconds, CPU."""
    ladder = run_box_ladder(_box(credit="pc_alm"), device="cpu")
    assert ladder.rung == 0
    assert ladder.verdict == "refused"
    assert ladder.level is None
    assert ladder.record is None


def test_an_unwired_box_stops_at_rung_zero_with_a_defect(monkeypatch) -> None:
    """A composed box whose law writes no update is a defect at rung 0."""
    from computronium.experiment.kernel import compose

    monkeypatch.setattr(
        compose,
        "_dry_run_trainable",
        lambda **_kwargs: (False, "all-zero pseudo-gradients (no-op)"),
    )
    zero = rung_zero(_box(), device="cpu")
    assert zero.status == "defective"
    assert zero.reason is not None
    assert "all-zero pseudo-gradients" in zero.reason
    ladder = run_box_ladder(_box(), device="cpu", evaluate=_evaluate())
    assert ladder.rung == 0
    assert ladder.verdict == "defective"


def test_a_wired_box_climbs_to_the_knob_ladder() -> None:
    """Rung 1 trains and rung 2 ladders the law's knob."""
    ladder = run_box_ladder(_box(), device="cpu", evaluate=_evaluate())
    assert ladder.rung == 2
    assert ladder.verdict == "tuned"
    assert ladder.level is not None
    assert ladder.level.status == "measured"
    assert ladder.record is not None
    assert ladder.record.knob == "credit.feedback_scale"
    assert ladder.record.verdict == "tuned"


def test_a_box_with_an_unread_knob_is_refused() -> None:
    """A knob the law declares unread would measure the control twice."""
    ladder = run_box_ladder(
        _box(),
        device="cpu",
        evaluate=_evaluate(),
        knob="credit.credit_norm",
    )
    assert ladder.rung == 2
    assert ladder.verdict == "refused"
    assert ladder.record is not None
    assert ladder.record.verdict == "unimplemented"
    assert ladder.record.reason is not None
    assert "not read" in ladder.record.reason


def test_the_rung_three_price_is_the_claim_fidelity_arms_and_seeds() -> None:
    """The price is the measured pilot cell at the claim's own fidelity."""
    from computronium.experiment.schema.registries import claim_price_seconds

    ladder = run_box_ladder(_box(), device="cpu", evaluate=_evaluate())
    assert ladder.price_s == pytest.approx(
        claim_price_seconds(
            0.1,
            pilot_epochs=5,
            claim_epochs=20,
            arms=2,
            seeds=5,
        )
    )


def test_the_ladder_command_refuses_a_phantom_box(tmp_path) -> None:
    """``comp ladder --box`` exits 2 on a box the space refuses."""
    import json
    from argparse import Namespace

    from computronium.experiment.surface._cli._ladder import _cmd_ladder

    path = tmp_path / "box.json"
    path.write_text(json.dumps(_box(credit="pc_alm")), encoding="utf-8")
    out = tmp_path / "record.json"
    args = Namespace(
        box=path, knob=None, values=None, device="cpu", out=out, dry_run=False
    )
    assert _cmd_ladder(args) == 2
    assert json.loads(out.read_text(encoding="utf-8"))["verdict"] == "refused"


def test_a_missing_cell_is_a_rung_one_defect() -> None:
    """A cell that cannot finish is a defect, not a knob ladder."""

    def crashed(coordinate, schedule):
        raise RuntimeError("all-zero pseudo-gradient")

    ladder = run_box_ladder(_box(), device="cpu", evaluate=crashed)
    assert ladder.rung == 1
    assert ladder.verdict == "defective"
    assert ladder.level is not None
    assert ladder.level.status == "crashed"
    assert ladder.record is None
