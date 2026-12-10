"""Lock W10: a claim's guard reads the ledger, not only the claim's store.

A pair measured in another store is post-hoc for a margin written now. The
page reads every store it is given, so a guard that read only the claim's own
store passed a pair the page then refused (W9). ``--ledger`` names the stores
the claim was discovered in; the default is the claim store's directory.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab import cli, registration
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

REFERENCE = Box()
TREATMENT = Box(credit="target_inversion")
SCORES = ((0.80, 0.90), (0.82, 0.95), (0.81, 0.92))


def _cell(box: Box, seed: int, score: float) -> CellResult:
    spec = CellSpec(box=box, task="xor", seed=seed, epochs=1, threads=1)
    return CellResult(spec=spec, status="ok", metrics={"val_acc": score})


def _registration(root: Path) -> Path:
    """A margin written after the cells: every cell for its arms predates it."""
    return registration.register(
        registration.Registration(
            claim="target_inversion beats gradient on xor",
            task="xor",
            kind="axis",
            metric="val_acc",
            direction="maximize",
            margin=0.01,
            n_max=5,
            alpha=0.05,
            reference=REFERENCE.to_dict(),
            treatment=TREATMENT.to_dict(),
            created="2999-01-01T00:00:00+00:00",
        ),
        root,
    )


def _measured(path: Path) -> Store:
    store = Store(path)
    store.append_many([
        _cell(box, seed, score)
        for seed, (control, treatment) in enumerate(SCORES)
        for box, score in ((REFERENCE, control), (TREATMENT, treatment))
    ])
    return store


def test_a_pair_measured_in_another_store_is_refused(tmp_path: Path) -> None:
    claim = Store(tmp_path / "claimed" / "lab.sqlite3")
    discovered = _measured(tmp_path / "discovered" / "lab.sqlite3")
    path = _registration(tmp_path / "registrations")

    code = cli.main([
        "claim",
        "--store",
        str(claim.path),
        "--task",
        "xor",
        "--registration",
        str(path),
        "--ledger",
        str(discovered.path.parent),
    ])

    assert code == 1
    assert claim.results() == []


def test_the_default_ledger_is_the_claim_stores_directory(tmp_path: Path) -> None:
    claim = Store(tmp_path / "claimed" / "lab.sqlite3")
    _measured(claim.path.parent / "discovered.sqlite3")
    path = _registration(tmp_path / "registrations")

    code = cli.main([
        "claim",
        "--store",
        str(claim.path),
        "--task",
        "xor",
        "--registration",
        str(path),
    ])

    assert code == 1
    assert claim.results() == []
