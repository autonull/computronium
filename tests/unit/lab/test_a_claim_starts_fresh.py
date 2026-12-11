"""Lock: a claim starts at two fresh boxes, and the registration comes first.

The pair is registered before its cells; a registration written after them is
post-hoc and spends no cell. The planted defect is the ordering: the guard
reads every cell's timestamp against the registration's, not the count.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.lab import cli, registration
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

REFERENCE = Box()
TREATMENT = Box(credit="target_inversion")
SCORES = ((0.80, 0.90), (0.82, 0.95), (0.81, 0.92), (0.83, 0.94), (0.80, 0.93))


def _registration(*, created: str | None = None) -> registration.Registration:
    return registration.Registration(
        claim="target_inversion beats gradient on xor",
        task="xor",
        kind="axis",
        metric="val_acc",
        direction="maximize",
        margin=0.01,
        n_max=registration.MIN_SEEDS,
        alpha=0.05,
        reference=REFERENCE.to_dict(),
        treatment=TREATMENT.to_dict(),
        **({} if created is None else {"created": created}),
    )


def _append(store: Store) -> None:
    store.append_many([
        CellResult(
            spec=CellSpec(box=box, task="xor", seed=seed, epochs=3, threads=1),
            status="ok",
            metrics={"val_acc": score},
        )
        for seed, (control, moved) in enumerate(SCORES)
        for box, score in ((REFERENCE, control), (TREATMENT, moved))
    ])


@pytest.mark.timeout(300)
def test_a_fresh_pair_measures_a_claim(tmp_path: Path) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    reg = _registration()
    _append(store)
    rows = store.results(task="xor")
    assert not registration.post_hoc(reg, rows)
    measured = registration.contrast(reg, rows, "xor")
    assert measured is not None
    assert measured.n == registration.MIN_SEEDS
    assert measured.verdict == "claim", measured.to_dict()
    assert measured.p_value is not None
    assert measured.p_value < reg.alpha


def test_a_fresh_store_has_no_ledger_yet(tmp_path: Path) -> None:
    """A first claim's store has no directory: the guard reads nothing."""
    store = tmp_path / "fresh" / "lab.sqlite3"
    ledger = cli._ledger(store, None)
    assert ledger == [store]
    assert [row for path in ledger for row in Store(path).results()] == []


def test_a_named_ledger_that_names_nothing_is_refused(tmp_path: Path) -> None:
    """A misnamed ledger is not skipped: skipping it passes a post-hoc pair."""
    store = Store(tmp_path / "claimed" / "lab.sqlite3")
    store.connect().close()
    path = registration.register(_registration(), tmp_path / "registrations")

    code = cli.main([
        "claim",
        "--store",
        str(store.path),
        "--task",
        "xor",
        "--registration",
        str(path),
        "--ledger",
        str(tmp_path / "nowhere"),
    ])

    assert code == 2
    assert store.results() == []


def test_a_registration_after_the_cells_spends_no_cell(tmp_path: Path) -> None:
    store = Store(tmp_path / "claimed" / "lab.sqlite3")
    _append(store)
    before = store.results(task="xor")
    path = registration.register(
        _registration(created="2999-01-01T00:00:00+00:00"),
        tmp_path / "registrations",
    )

    code = cli.main([
        "claim",
        "--store",
        str(store.path),
        "--task",
        "xor",
        "--registration",
        str(path),
    ])

    assert code == 1
    assert store.results(task="xor") == before
