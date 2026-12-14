"""Lock: a confirm batch spends the looks it needs, not the frozen `n_max`.

The header is frozen before the first job: the seed order, the look count and
the margin. The pairs then run in that order, and the first look whose
boundary decides stops the batch. A decisive effect pays two looks; a null
pays every look and reports the same interval either way.

The executor is injected: this lock is about the schedule and the stop, not
about a training run.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from computronium.experiment.schema.coordinate import DEFAULT_AXES, Coordinate
from computronium.measure.batch import ExperimentBatch, Result, scan_batches
from computronium.measure.claims import evaluate_claims
from computronium.measure.loop import _write_confirm_pass

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from computronium.measure.runner import Job
    from computronium.measure.runner import Result as Row

_SEEDS = [[10, 11, 12, 13, 14], [20, 21, 22, 23, 24]]


@pytest.fixture(scope="module")
def systems() -> tuple[Coordinate, Coordinate]:
    reference = Coordinate(**DEFAULT_AXES, params={})
    treatment = Coordinate(**{**DEFAULT_AXES, "plasticity": "hebbian"}, params={})
    return treatment, reference


def _value(treatment: Coordinate, job: Job, effect: float, spread: float) -> float:
    """One cell's metric: the effect plus the arm's own seed spread."""
    offset = ((job.schedule.seed % 7) - 3) / 3.0
    if job.coordinate.cell_key() == treatment.cell_key():
        return 0.60 + effect + spread * offset
    return 0.60


def _fake_executor(
    treatment: Coordinate, effect: float, spread: float, seen: list[int]
) -> object:
    """A stand-in for ``execute_jobs``: ok rows for the jobs it was given."""

    def _run(
        batch: ExperimentBatch,
        jobs: Iterable[Job],
        **_: object,
    ) -> list[Row]:
        rows: list[Row] = []
        for job in jobs:
            seen.append(job.schedule.seed)
            row = Result(
                key=job.key,
                system=job.coordinate.to_dict(),
                system_hash=job.coordinate.cell_key(),
                task="xor",
                seed=job.schedule.seed,
                status="ok",
                metric="val_acc",
                metrics={
                    "val_acc": _value(treatment, job, effect, spread),
                    "train_loss": 0.5,
                },
                bar=0.5,
                curve=({"train_loss": 1.0}, {"train_loss": 0.5}),
                epochs_run=2,
                param_count=10,
            )
            batch.append(row)
            rows.append(row)
        return rows

    return _run


def _pass(
    tmp_path: Path,
    systems: tuple[Coordinate, Coordinate],
    monkeypatch: pytest.MonkeyPatch,
    effect: float,
    seen: list[int],
    spread: float = 0.002,
) -> Path:
    treatment, reference = systems
    monkeypatch.setattr(
        "computronium.measure.loop.execute_jobs",
        _fake_executor(treatment, effect, spread, seen),
    )
    outcome = _write_confirm_pass(
        tmp_path,
        1,
        "xor",
        treatment,
        reference,
        _SEEDS,
        [10, 10],
        workers=1,
        device="cpu",
        timeout_for=None,
    )
    assert outcome.stage == "confirm"
    return outcome.path


def _claim(path: Path) -> dict[str, object]:
    claims = evaluate_claims(scan_batches(path))
    assert len(claims) == 1
    return cast("dict[str, object]", claims[0])


def test_a_decisive_effect_stops_before_n_max(
    tmp_path: Path,
    systems: tuple[Coordinate, Coordinate],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One effect pays two looks; the batch says why it stopped."""
    seen: list[int] = []
    path = _pass(tmp_path, systems, monkeypatch, effect=0.30, seen=seen)
    claim = _claim(path)
    assert claim["stop_reason"] == "sequential"
    n = int(cast("int", claim["n"]))
    assert 2 <= n < 10, f"the decisive effect ran {n} of the 10 declared pairs"
    assert int(cast("int", claim["looks"])) == 10
    assert len(seen) < 20, "the pairs after the stop were never built"
    assert n <= len(seen) // 2, "the look read pairs the batch did not spend"


def test_a_null_runs_to_the_frozen_n_max(
    tmp_path: Path,
    systems: tuple[Coordinate, Coordinate],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An interval that never clears the margin spends every declared pair."""
    seen: list[int] = []
    path = _pass(tmp_path, systems, monkeypatch, effect=0.0, seen=seen, spread=0.04)
    claim = _claim(path)
    assert claim["stop_reason"] == "n_max"
    assert claim["n"] == 10
    assert len(seen) == 20, "a batch that never decides spends all 20 jobs"


def test_the_header_declares_the_schedule_before_the_first_job(
    tmp_path: Path,
    systems: tuple[Coordinate, Coordinate],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The freeze is the licence to stop: looks and margin precede the data."""
    seen: list[int] = []
    path = _pass(tmp_path, systems, monkeypatch, effect=0.30, seen=seen)
    header = scan_batches(path)[0].header
    confirm = cast("dict[str, object]", header["confirm"])
    assert confirm["looks"] == 10
    assert confirm["sequential"] is True
    assert confirm["confirm_seeds"] == _SEEDS
    assert header["max_results"] == 20


def test_a_stopped_claim_reads_at_the_look_it_reached(
    tmp_path: Path,
    systems: tuple[Coordinate, Coordinate],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The stopped interval is the deciding look's, never the full batch's."""
    seen: list[int] = []
    path = _pass(tmp_path, systems, monkeypatch, effect=0.30, seen=seen)
    claim = _claim(path)
    n = int(cast("int", claim["n"]))
    assert claim["side"] == "claim"
    assert float(cast("float", claim["lo"])) > 0.01
    assert isinstance(claim["mde"], float)
    assert n < int(cast("int", claim["looks"]))


def test_every_look_spends_one_pair_per_list(
    tmp_path: Path,
    systems: tuple[Coordinate, Coordinate],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A look is one seed index across the frozen lists, in seed order."""
    seen: list[int] = []
    _pass(tmp_path, systems, monkeypatch, effect=0.0, seen=seen, spread=0.04)
    assert seen[:4] == [10, 20, 10, 20], "the first look spends the first seeds"
    seeds = [seed for one in _SEEDS for seed in one]
    assert sorted(seen) == sorted(seeds * 2)


def test_the_seed_lists_are_frozen_not_repaired(
    tmp_path: Path,
    systems: tuple[Coordinate, Coordinate],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stopped batch keeps the lists it declared, even when short."""
    seen: list[int] = []
    path = _pass(tmp_path, systems, monkeypatch, effect=0.30, seen=seen)
    snap = scan_batches(path)[0]
    confirm = cast("dict[str, object]", snap.header["confirm"])
    assert confirm["confirm_seeds"] == _SEEDS
    assert len(snap.results) < 20


def test_the_rows_a_batch_wrote_are_one_per_seed(
    tmp_path: Path,
    systems: tuple[Coordinate, Coordinate],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two lists, no shared seed: the freeze holds under a stopped stop."""
    seen: list[int] = []
    path = _pass(tmp_path, systems, monkeypatch, effect=0.30, seen=seen)
    snap = scan_batches(path)[0]
    pairs = {(row.system_hash, row.seed) for row in snap.results}
    assert len(pairs) == len(snap.results), "an attempt was written twice"
