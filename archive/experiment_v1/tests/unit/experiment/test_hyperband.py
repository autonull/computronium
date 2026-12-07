"""Hyperband bracket lock (TODO116 P1): schedule, promotion, budget, defect."""

from __future__ import annotations

import pytest

from computronium.experiment.execution.hyperband import (
    HyperbandArm,
    HyperbandBracket,
    Rung,
    run_bracket,
)

_RUNGS = (Rung("L0", 1), Rung("L1", 5), Rung("L2", 20))


def _bracket(
    scores: dict[str, float],
    *,
    budget_s: float = 1_000_000.0,
    prices_s: dict[str, float] | None = None,
    floor: int = 3,
    reduction_factor: int = 3,
    rungs: tuple[Rung, ...] = _RUNGS,
) -> HyperbandBracket:
    return HyperbandBracket(
        arms=tuple(HyperbandArm(name) for name in scores),
        rungs=rungs,
        prices_s=prices_s or {"L0": 1.0, "L1": 5.0, "L2": 20.0},
        budget_s=budget_s,
        reduction_factor=reduction_factor,
        floor=floor,
    )


def _evaluator(
    scores: dict[str, float],
    calls: list[tuple[str, str, int]],
    *,
    defective: frozenset[str] = frozenset(),
):
    def evaluate(arm: HyperbandArm, fidelity: str, epochs: int) -> dict[str, object]:
        calls.append((arm.name, fidelity, epochs))
        if arm.name in defective:
            return {"status": "defect", "val_acc": None, "walltime_s": 0.0}
        return {
            "status": "measured",
            "val_acc": scores[arm.name] + 1e-4 * epochs,
            "walltime_s": float(epochs),
            "reason": None,
        }

    return evaluate


def test_top_third_promotes_each_rung_with_the_floor() -> None:
    scores = {str(index): index / 10 for index in range(1, 10)}
    calls: list[tuple[str, str, int]] = []
    result = run_bracket(_bracket(scores), _evaluator(scores, calls))
    assert result.status == "completed"
    assert [len(rung.cells) for rung in result.rungs] == [9, 3, 3]
    assert result.rungs[0].promoted == ("9", "8", "7")
    assert result.rungs[1].promoted == ("9", "8", "7")
    assert result.rungs[2].promoted == ("9", "8", "7")
    assert len(calls) == 15
    assert result.best is not None
    assert (result.best.arm, result.best.fidelity) == ("9", "L2")
    assert result.spent_s == pytest.approx(9 * 1 + 3 * 5 + 3 * 20)
    assert result.stop_reason is None


def test_budget_stops_before_an_overrun() -> None:
    scores = {str(index): index / 10 for index in range(1, 10)}
    calls: list[tuple[str, str, int]] = []
    result = run_bracket(_bracket(scores, budget_s=12.0), _evaluator(scores, calls))
    assert result.status == "budget-exhausted"
    assert [rung.fidelity for rung in result.rungs] == ["L0"]
    assert result.spent_s == pytest.approx(9.0)
    assert result.remaining_s == pytest.approx(3.0)
    assert result.best is not None and result.best.fidelity == "L0"
    assert "L1" in (result.stop_reason or "")
    assert len(calls) == 9


def test_a_defect_cell_is_not_promoted() -> None:
    scores = {str(index): index / 10 for index in range(1, 10)}
    calls: list[tuple[str, str, int]] = []
    result = run_bracket(
        _bracket(scores),
        _evaluator(scores, calls, defective=frozenset({"9"})),
    )
    assert result.status == "completed"
    assert "9" not in result.rungs[0].promoted
    assert result.best is not None and result.best.arm == "8"


def test_a_rung_with_no_measured_cell_is_a_defect() -> None:
    scores = {str(index): 0.5 for index in range(1, 10)}
    calls: list[tuple[str, str, int]] = []
    result = run_bracket(
        _bracket(scores),
        _evaluator(scores, calls, defective=frozenset(scores)),
    )
    assert result.status == "defect"
    assert result.rungs == ()
    assert result.best is None
    assert "L0" in (result.stop_reason or "")


def test_floor_beats_the_fraction() -> None:
    scores = {str(index): float(index) for index in range(1, 5)}
    bracket = _bracket(scores, rungs=(Rung("L0", 1), Rung("L1", 5)), floor=3)
    assert bracket.promote_count(4) == 3
    calls: list[tuple[str, str, int]] = []
    result = run_bracket(bracket, _evaluator(scores, calls))
    assert result.rungs[0].promoted == ("4", "3", "2")
    assert len(result.rungs[1].cells) == 3


def test_a_tie_goes_to_the_declared_order() -> None:
    """A tie is not a change: the pre-registered order picks, not the name."""
    scores = {"b": 0.9, "a": 0.9}
    calls: list[tuple[str, str, int]] = []
    result = run_bracket(
        _bracket(scores, rungs=(Rung("L0", 1),), floor=1),
        _evaluator(scores, calls),
    )
    assert result.best is not None
    assert result.best.arm == "b"


def test_the_pre_registration_round_trips_and_validates() -> None:
    bracket = _bracket({"a": 1.0, "b": 2.0, "c": 3.0})
    assert HyperbandBracket.from_dict(bracket.to_dict()) == bracket


def test_an_unpriced_rung_is_refused() -> None:
    with pytest.raises(ValueError, match="declared price"):
        _bracket({"a": 1.0}, prices_s={"L0": 1.0, "L1": 5.0})


def test_rungs_must_increase_in_epochs() -> None:
    with pytest.raises(ValueError, match="strictly increase"):
        _bracket(
            {"a": 1.0},
            rungs=(Rung("L1", 5), Rung("L0", 1)),
        )


def test_arm_names_must_be_unique() -> None:
    with pytest.raises(ValueError, match="unique"):
        HyperbandBracket(
            arms=(HyperbandArm("a"), HyperbandArm("a")),
            rungs=(Rung("L0", 1),),
            prices_s={"L0": 1.0},
            budget_s=10.0,
        )
