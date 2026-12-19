"""A claim needs fresh confirmation seeds, checked against every earlier file.

The direction-check batch spends seeds 0-4 on both systems. A confirm batch
reusing those seeds is descriptive however large its effect; the same effect
on two fresh lists, with matched tuning, is a claim. Confirmation lists that
disagree defeat the claim the same way.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from computronium.measure.batch import ExperimentBatch, Result, scan_batches
from computronium.measure.claims import (
    evaluate_claims,
    exploratory_comparisons,
    freeze_confirm,
)
from computronium.measure.loop import _confirm_pass
from computronium.measure.systems import one_axis_systems, reference_system

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from computronium.experiment.schema.coordinate import Coordinate


@pytest.fixture(scope="module")
def systems() -> tuple[Coordinate, Coordinate]:
    reference = reference_system("xor", device="cpu")
    treatment = one_axis_systems("xor", reference, legal_only=True, device="cpu")[1]
    return treatment, reference


def _row(system: Coordinate, seed: int, value: float) -> Result:
    return Result(
        key=f"{system.cell_key()}-{seed}-{value}",
        system=system.to_dict(),
        system_hash=system.cell_key(),
        task="xor",
        seed=seed,
        status="ok",
        metric="val_acc",
        metrics={"val_acc": value, "train_loss": 0.5},
        bar=0.5,
        curve=({"train_loss": 1.0}, {"train_loss": 0.5}),
        epochs_run=2,
        param_count=10,
    )


def _explore_header() -> dict[str, object]:
    return {
        "kind": "explore",
        "seeds": list(range(5)),
        "epochs": 2,
        "fidelity": "L1",
        "max_results": 50,
        "declared": {"systems": []},
        "tasks": ["xor"],
        "question": "direction check",
        "proposed_by": "test",
    }


def _write(
    path: Path,
    header: dict[str, object],
    rows: Sequence[Result],
) -> None:
    batch = ExperimentBatch.create(path, header, version="v1")
    for row in rows:
        batch.append(row)
    batch.close()


def _scenario(
    tmp_path: Path,
    confirm_lists: list[list[int]],
    second_list_treatment: float,
    systems: tuple[Coordinate, Coordinate],
    *,
    tuning: Sequence[int] = (10, 10),
) -> list[dict[str, object]]:
    treatment, reference = systems
    direction_rows = [
        _row(treatment, seed, 0.85 + 0.01 * seed) for seed in range(5)
    ] + [_row(reference, seed, 0.60 + 0.01 * (seed % 3)) for seed in range(5)]
    _write(tmp_path / "a-direction.sqlite3", _explore_header(), direction_rows)

    header = _explore_header()
    header["kind"] = "confirm"
    header["question"] = "claim"
    header.pop("seeds")
    block = freeze_confirm(
        "xor",
        [treatment, reference],
        confirm_lists,
        tuning_results=[0] * len(systems),
    )
    # A stored batch from before the pre-run rule, or a foreign writer: the
    # audit still has to read the budgets it declares and refuse a claim.
    for member, amount in zip(
        cast("list[dict[str, object]]", block["systems"]), tuning, strict=True
    ):
        member["tuning_results"] = int(amount)
    header["confirm"] = block
    rows: list[Result] = []
    for list_index, seeds in enumerate(confirm_lists):
        base = second_list_treatment if list_index == 1 else 0.90
        rows.extend(_row(treatment, seed, base + 0.01 * (seed % 4)) for seed in seeds)
        rows.extend(_row(reference, seed, 0.60 + 0.01 * (seed % 3)) for seed in seeds)
    _write(tmp_path / "b-confirm.sqlite3", header, rows)
    return evaluate_claims(scan_batches(tmp_path))


def _check(claim: dict[str, object], name: str) -> dict[str, object]:
    checks = claim["checks"]
    assert isinstance(checks, list)
    found = [
        c
        for c in cast("list[object]", checks)
        if isinstance(c, dict) and c.get("name") == name
    ]
    assert found
    return cast("dict[str, object]", found[0])


def test_a_claim_on_two_fresh_lists(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    claims = _scenario(
        tmp_path, [list(range(10, 15)), list(range(20, 25))], 0.90, systems
    )
    assert len(claims) == 1
    claim = claims[0]
    assert claim["verdict"] == "claim"
    checks = cast("list[dict[str, object]]", claim["checks"])
    assert all(bool(c["passed"]) for c in checks)


def test_an_untuned_pair_can_claim_on_two_fresh_lists(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    claims = _scenario(
        tmp_path,
        [list(range(10, 15)), list(range(20, 25))],
        0.90,
        systems,
        tuning=(0, 0),
    )
    assert len(claims) == 1
    claim = claims[0]
    assert claim["verdict"] == "claim"
    assert _check(claim, "tuning_matched")["passed"]


def test_one_sided_tuning_defeats_the_claim(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    claims = _scenario(
        tmp_path,
        [list(range(10, 15)), list(range(20, 25))],
        0.90,
        systems,
        tuning=(10, 0),
    )
    assert len(claims) == 1
    claim = claims[0]
    assert claim["verdict"] != "claim"
    assert not _check(claim, "tuning_matched")["passed"]


def test_reused_confirmation_seeds_defeat_the_claim(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    claims = _scenario(tmp_path, [list(range(5)), list(range(20, 25))], 0.90, systems)
    assert len(claims) == 1
    claim = claims[0]
    assert claim["verdict"] != "claim"
    freshness = _check(claim, "two_fresh_disjoint_lists")
    assert not freshness["passed"]


def test_exploratory_comparisons_carry_q_values(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    _scenario(tmp_path, [list(range(10, 15)), list(range(20, 25))], 0.90, systems)
    entries = exploratory_comparisons(scan_batches(tmp_path))
    assert entries
    for entry in entries:
        p_value = entry["p_value"]
        q_value = entry["q_value"]
        assert isinstance(p_value, float)
        assert isinstance(q_value, float)
        assert p_value <= q_value <= 1.0


def test_the_loop_confirm_stage_names_a_short_budget(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    treatment, reference = systems
    rows = [_row(treatment, 0, 0.9), _row(reference, 0, 0.6)]
    _write(tmp_path / "a-direction.sqlite3", _explore_header(), rows)
    passed, reason = _confirm_pass(
        tmp_path,
        0,
        [{"task": "xor"}],
        scan_batches(tmp_path),
        1,
        workers=1,
        device="cpu",
        timeout_for=None,
    )
    assert passed is None
    assert "budget short" in reason
    assert scan_batches(tmp_path)[0].header["kind"] == "explore"


def test_disagreeing_confirmation_lists_defeat_the_claim(
    tmp_path: Path, systems: tuple[Coordinate, Coordinate]
) -> None:
    claims = _scenario(
        tmp_path, [list(range(10, 15)), list(range(20, 25))], 0.40, systems
    )
    assert len(claims) == 1
    claim = claims[0]
    assert claim["verdict"] != "claim"
    agree = _check(claim, "lists_agree")
    assert not agree["passed"]
