"""Pre-registration: committed before the seed, refused when it cannot claim."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.lab import registration
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path


def _registration(**changes: object) -> registration.Registration:
    base = {
        "claim": "target_inversion beats gradient on xor",
        "task": "xor",
        "kind": "axis",
        "metric": "val_acc",
        "direction": "maximize",
        "margin": 0.01,
        "n_max": 5,
        "alpha": 0.05,
        "reference": Box().to_dict(),
        "treatment": Box(credit="target_inversion").to_dict(),
    }
    base.update(changes)
    return registration.Registration(**base)  # type: ignore[arg-type]


def test_a_registration_round_trips(tmp_path: Path) -> None:
    reg = _registration()
    path = registration.register(reg, tmp_path)
    assert path.exists()
    assert registration.load(path) == reg


def test_a_second_registration_is_refused(tmp_path: Path) -> None:
    reg = _registration()
    registration.register(reg, tmp_path)
    with pytest.raises(ValueError, match="already committed"):
        registration.register(reg, tmp_path)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"n_max": 3}, "below the claim floor"),
        ({"margin": 0.0}, "margin must be positive"),
        ({"treatment": Box().to_dict()}, "same box"),
        (
            {
                "treatment": Box(
                    credit="target_inversion", geometry="attention"
                ).to_dict()
            },
            "exactly one differing axis",
        ),
        ({"metric": "forgetting_rate"}, "is not measured"),
    ],
)
def test_a_registration_that_cannot_claim_is_refused(
    changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _registration(**changes).verify()


def test_a_cell_before_the_registration_makes_it_post_hoc(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    spec = CellSpec(box=Box(), task="xor", seed=1, epochs=1, threads=1)
    store.append(CellResult(spec=spec, status="ok", metrics={"val_acc": 0.5}))
    reg = _registration(created="2999-01-01T00:00:00+00:00")
    assert registration.post_hoc(reg, store.results(task="xor"))


def test_a_plan_beside_a_registration_is_not_a_claim(tmp_path: Path) -> None:
    registration.register(_registration(), tmp_path)
    (tmp_path / "capability.json").write_text('{"axes": {}}', encoding="utf-8")
    assert [reg.claim for reg in registration.load_all(tmp_path)] == [
        "target_inversion beats gradient on xor"
    ]


def test_the_claim_is_the_registered_pair(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    reg = _registration()
    control = (0.80, 0.82, 0.81, 0.83, 0.80)
    treatment = (0.90, 0.95, 0.92, 0.94, 0.93)
    for seed, (baseline, moved) in enumerate(zip(control, treatment)):
        for box, score in (
            (reg.reference_box(), baseline),
            (reg.treatment_box(), moved),
        ):
            spec = CellSpec(box=box, task="xor", seed=seed, epochs=1, threads=1)
            store.append(CellResult(spec=spec, status="ok", metrics={"val_acc": score}))
    rows = store.results(task="xor")
    claim = registration.contrast(reg, rows, "xor")
    assert claim is not None
    assert claim.verdict == "claim"
    assert claim.n == 5
    assert claim.label == "credit=target_inversion"


def test_a_registration_without_cells_measures_nothing(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    spec = CellSpec(box=Box(), task="xor", seed=1, epochs=1, threads=1)
    store.append(CellResult(spec=spec, status="ok", metrics={"val_acc": 0.5}))
    assert registration.contrast(_registration(), store.results(task="xor")) is None


def test_a_claim_is_fixed_n(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    reg = _registration(n_max=5)
    for seed in range(7):
        for box, score in (
            (reg.reference_box(), 0.80 + 0.01 * seed),
            (reg.treatment_box(), 0.90 + 0.01 * seed),
        ):
            spec = CellSpec(box=box, task="xor", seed=seed, epochs=1, threads=1)
            store.append(CellResult(spec=spec, status="ok", metrics={"val_acc": score}))
    claim = registration.contrast(reg, store.results(task="xor"), "xor")
    assert claim is not None
    assert claim.n == reg.n_max
