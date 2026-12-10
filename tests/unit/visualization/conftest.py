"""TODO131 W0 fixture: a store with a claim, a screen, a law fix and a campaign.

The store is the page's only input: five paired seeds at the reference and
at its one-axis move, two resolved defects (one moved close, one quarantine)
and one open arm. The freeze and the campaign's declaration are files, so
the page names them without a second store.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect, record, resolve
from computronium.lab.space import Box
from computronium.lab.store import Store
from computronium.visualization.lab_report import LabReport, render_lab_report

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

REFERENCE = (0.80, 0.82, 0.81, 0.83, 0.80)
TREATMENT = (0.90, 0.95, 0.92, 0.94, 0.93)
FREEZE = {
    "axes": {
        "substrate": {"digital": {}},
        "geometry": {"feedforward": {}, "attention": {}},
        "dynamics": {"instantaneous": {}},
        "plasticity": {"null": {}},
        "credit": {"gradient": {}},
        "update": {"euclidean": {}, "adam": {}},
    },
    "primitives": {"adam": {}, "euclidean": {}},
    "tasks": {"digits": {}},
}


def _cell(box: Box, seed: int, score: float) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="digits", seed=seed, epochs=1),
        status="ok",
        metrics={"val_acc": score},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _defect(store: Store, box: Box, evidence: str | None = None) -> None:
    defect = Defect(
        task="digits",
        box=box.to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task digits",
        test="tests/unit/lab/test_triage.py",
    )
    record(store, defect)
    if evidence is not None:
        resolve(store, defect.key, evidence)


def _register(tmp_path: Path, reference: Box, moved: Box) -> Path:
    from computronium.lab.registration import Registration, register

    root = tmp_path / "registrations"
    register(
        Registration(
            claim="geometry=attention beats the feedforward control on digits",
            task="digits",
            kind="axis",
            metric="val_acc",
            direction="maximize",
            margin=0.01,
            n_max=5,
            alpha=0.05,
            reference=reference.to_dict(),
            treatment=moved.to_dict(),
            created="2026-01-01T00:00:00+00:00",
        ),
        root,
    )
    return root


def _sources(tmp_path: Path) -> tuple[Path, dict[str, object], Path]:
    store_path = tmp_path / "lab.sqlite3"
    store = Store(store_path)
    reference = Box()
    moved = reference.with_(geometry="attention")
    store.append_many([
        _cell(box, seed, score)
        for seed, (control, treatment) in enumerate(zip(REFERENCE, TREATMENT))
        for box, score in ((reference, control), (moved, treatment))
    ])
    (tmp_path / "reference.json").write_text(
        json.dumps({"digits": reference.to_dict()}), encoding="utf-8"
    )
    (tmp_path / "campaign.md").write_text(
        "# Campaign: 1 task(s), 8 h\n", encoding="utf-8"
    )
    moved_cell = next(
        row for row in store.results(task="digits") if row.spec.box == moved
    )
    own_cell = next(
        row for row in store.results(task="digits") if row.spec.box == reference
    )
    _defect(store, reference, moved_cell.spec.key())
    _defect(store, reference, own_cell.spec.key())
    open_box = reference.with_(update="adam")
    _defect(store, open_box)
    return store_path, FREEZE, _register(tmp_path, reference, moved)


@pytest.fixture
def render_report(tmp_path: Path) -> Callable[[str], LabReport]:
    """Render the same store into a named directory, with the same inputs."""
    store, freeze, registrations = _sources(tmp_path)

    def render(name: str = "out") -> LabReport:
        return render_lab_report(
            [store],
            tmp_path / name,
            capability=freeze,
            registrations=registrations,
        )

    return render
