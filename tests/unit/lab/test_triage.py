"""Triage: a low cell is a defect probe, and a gap is not a verdict."""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.space import Box
from computronium.lab.triage import triage


def _result(**changes: object) -> CellResult:
    spec = CellSpec(box=Box(), task="xor", seed=1, epochs=1, threads=1)
    base: dict[str, object] = {
        "spec": spec,
        "status": "ok",
        "metrics": {"val_acc": 0.9},
        "epochs": 1,
        "ruler": "val_acc",
        "direction": "maximize",
        "bar": 0.5,
    }
    base.update(changes)
    return CellResult(**base)  # type: ignore[arg-type]


def test_above_the_bar_is_a_coordinate() -> None:
    answer = triage(_result())
    assert answer.kind == "coordinate"
    assert not answer.is_work


def test_at_the_bar_is_a_defect_at_rung_one() -> None:
    answer = triage(_result(metrics={"val_acc": 0.5}), rung=1)
    assert answer.kind == "defect"
    assert answer.mechanism is not None
    assert answer.probe is not None
    assert answer.test is not None


def test_an_error_blind_credit_at_chance_is_a_coordinate() -> None:
    answer = triage(_result(metrics={"val_acc": 0.5}), rung=1, error_blind=True)
    assert answer.kind == "coordinate"


def test_a_short_cell_is_unattributed() -> None:
    answer = triage(_result(epochs=0, metrics={}))
    assert answer.kind == "unattributed"
    assert answer.probe is not None


def test_a_timeout_names_the_cost_model() -> None:
    answer = triage(_result(status="timeout", metrics={}))
    assert answer.kind == "defect"
    assert "cost model" in (answer.mechanism or "")
    assert "pilot" in (answer.probe or "")


def test_a_crash_names_the_worker() -> None:
    answer = triage(_result(status="crash", exit_code=-9, metrics={}))
    assert answer.kind == "defect"
    assert "worker" in (answer.mechanism or "")


def test_an_unimplemented_primitive_is_a_capability_gap() -> None:
    answer = triage(
        _result(status="error", error="primitive X is not implemented", metrics={})
    )
    assert answer.kind == "capability_gap"
    assert answer.is_work


def test_a_widening_spread_is_an_insufficient_n() -> None:
    answer = triage(_result(), variance=0.1, margin=0.01)
    assert answer.kind == "coordinate"
    assert "n is insufficient" in answer.reason


def test_below_the_best_point_is_a_defect() -> None:
    answer = triage(_result(metrics={"val_acc": 0.2}), rung=2)
    assert answer.kind == "defect"
    assert "ladder" in (answer.probe or "")
