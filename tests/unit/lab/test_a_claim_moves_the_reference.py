"""Lock: a claim writes the treatment as the task's reference; a coordinate not.

Round 3 of the loop: the pair is measured once, and only a claim moves the
reference. The planted defect is the save guard: a coordinate's interval
written back makes every later run compare against an effect it never found.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Literal

import pytest

from computronium.lab import registration
from computronium.lab.cli import _reference, _save_reference
from computronium.lab.config import LabConfig
from computronium.lab.space import Box
from computronium.lab.stats import Contrast
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path

REFERENCE = Box()
TREATMENT = Box(credit="target_inversion")
SCORES = ((0.80, 0.90), (0.82, 0.95), (0.81, 0.92), (0.83, 0.94), (0.80, 0.93))


def _registration() -> registration.Registration:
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
    )


def _measured(reg: registration.Registration, tmp_path: Path) -> Contrast:
    from computronium.lab.cell import CellResult, CellSpec

    store = Store(tmp_path / "lab.sqlite3")
    store.append_many([
        CellResult(
            spec=CellSpec(box=box, task="xor", seed=seed, epochs=3, threads=1),
            status="ok",
            metrics={"val_acc": score},
        )
        for seed, (control, moved) in enumerate(SCORES)
        for box, score in ((REFERENCE, control), (TREATMENT, moved))
    ])
    measured = registration.contrast(reg, store.results(task="xor"), "xor")
    assert measured is not None
    return measured


def _config(tmp_path: Path) -> LabConfig:
    store = Store(tmp_path / "lab.sqlite3")
    store.connect().close()
    return LabConfig(store=store.path, task="xor")


def _verdict(kind: Literal["claim", "coordinate"]) -> Contrast:
    return Contrast(
        label="credit=target_inversion",
        n=registration.MIN_SEEDS,
        effect=0.1,
        lo=0.05,
        hi=0.15,
        p_value=0.01,
        mde=0.02,
        verdict=kind,
    )


@pytest.mark.timeout(300)
def test_a_claim_writes_the_treatment_as_the_reference(tmp_path: Path) -> None:
    config = _config(tmp_path)
    _save_reference(config, REFERENCE)
    reg = _registration()
    measured = _measured(reg, tmp_path)
    assert measured.verdict == "claim", measured.to_dict()

    moved = registration.moved_reference(reg, measured)
    assert moved is not None
    assert moved == TREATMENT
    _save_reference(config, moved)

    saved = json.loads((config.store.parent / "reference.json").read_text("utf-8"))
    assert saved["xor"] == TREATMENT.to_dict()
    assert _reference(config) == TREATMENT


def test_a_coordinate_writes_nothing(tmp_path: Path) -> None:
    config = _config(tmp_path)
    _save_reference(config, REFERENCE)

    assert registration.moved_reference(_registration(), _verdict("coordinate")) is None
    assert _reference(config) == REFERENCE
    saved = json.loads((config.store.parent / "reference.json").read_text("utf-8"))
    assert saved["xor"] == REFERENCE.to_dict()
