"""Lock W8: the page names the registrations, not the reference's move.

A registration is the claim's evidence. The page reads every committed
registration and says what each one is worth: a claim with its interval, a
refusal because a cell predates it, or a plan without cells. A claim that no
registration names is named as a gap.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.registration import Registration, register
from computronium.lab.space import Box
from computronium.lab.store import Store
from computronium.visualization.lab_report import render_lab_report

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.timeout(300)

CONTROL = (0.80, 0.82, 0.81, 0.83, 0.80)
TREATMENT = (0.90, 0.95, 0.92, 0.94, 0.93)


def _cell(box: Box, seed: int, score: float) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="digits", seed=seed, epochs=1),
        status="ok",
        metrics={"val_acc": score},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _registration(**changes: object) -> Registration:
    reference = Box()
    base: dict[str, object] = {
        "claim": "geometry=attention beats the feedforward control on digits",
        "task": "digits",
        "kind": "axis",
        "metric": "val_acc",
        "direction": "maximize",
        "margin": 0.01,
        "n_max": 5,
        "alpha": 0.05,
        "reference": reference.to_dict(),
        "treatment": reference.with_(geometry="attention").to_dict(),
        "created": "2026-01-01T00:00:00+00:00",
    }
    base.update(changes)
    return Registration(**base)  # type: ignore[arg-type]


def _defect(store: Store, box: Box, evidence: str | None = None) -> None:
    from computronium.lab.defects import Defect, record, resolve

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


def _store(tmp_path: Path, reference: Box, moved: Box) -> Path:
    store = Store(tmp_path / "lab.sqlite3")
    store.append_many([
        _cell(box, seed, score)
        for seed, (control, treatment) in enumerate(zip(CONTROL, TREATMENT))
        for box, score in ((reference, control), (moved, treatment))
    ])
    (tmp_path / "reference.json").write_text(
        json.dumps({"digits": reference.to_dict()}), encoding="utf-8"
    )
    moved_cell = next(
        row for row in store.results(task="digits") if row.spec.box == moved
    )
    _defect(store, reference, moved_cell.spec.key())
    _defect(store, reference.with_(update="adam"))
    return tmp_path


@pytest.fixture
def render(tmp_path: Path):
    """A store with one measured registration, plus the given registrations."""
    reference = Box()
    moved = reference.with_(geometry="attention")
    root = tmp_path / "registrations"
    _store(tmp_path, reference, moved)

    def render_into(*registrations: Registration):
        for reg in registrations:
            path = register(reg, root)
            assert path.is_file()
        return render_lab_report(
            [tmp_path / "lab.sqlite3"],
            tmp_path / "out",
            registrations=root,
        )

    return render_into


def test_the_page_names_every_committed_registration(render) -> None:
    first = _registration()
    second = _registration(
        claim="update=adam beats the euclidean control on digits",
        treatment=Box(update="adam").to_dict(),
        created="2026-01-02T00:00:00+00:00",
    )
    page = render(first, second).markdown
    for reg in (first, second):
        assert reg.move() in page
    assert "2 committed" in page


def test_a_claim_names_its_registration_and_its_interval(render) -> None:
    reg = _registration()
    page = render(reg).markdown
    assert "**The first claim**" in page
    assert "`geometry=attention` at `digits`" in page
    assert "p=" in page
    assert "5 paired seeds" in page
    assert reg.path().name in page


def test_a_registration_without_cells_is_a_plan(render) -> None:
    plans = _registration(
        claim="update=adam beats the euclidean control on digits",
        treatment=Box(update="adam").to_dict(),
        created="2026-01-02T00:00:00+00:00",
    )
    page = render(plans).markdown
    assert "**A pre-registration without cells** — `update=adam` at `digits`" in page
    assert "1 without cells" in page


def test_a_cell_before_the_registration_cannot_carry_a_claim(render) -> None:
    late = _registration(created="2999-01-01T00:00:00+00:00")
    page = render(late).markdown
    assert "**A post-hoc margin**" in page
    assert "**The first claim**" not in page
    assert "**A claim no registration names**" in page


def test_a_claim_no_registration_names_is_a_gap(render) -> None:
    page = render().markdown
    assert (
        "**A claim no registration names** — `geometry=attention` at `digits`" in page
    )
    assert "1 unregistered" in page
