"""Lock I17: a lab artifact belongs to its store, not to a global path.

Measured 2026-12-08 (round 3d): a probe with
``--store /tmp/.../i10probe/s.sqlite3`` and the default report wrote its
three rows over ``results/lab/health.json``, the 205-row matrix of another
store. The rows were the store's (D20's fix); the *file* was not — the
matrix, reference and round files were derived from the report's path, and
the pilot from a fixed default. Same class as I15, one level out: an
artifact is addressed by the store that owns it.

Planted defects, watched to fail: the matrix derived from the report
(``_health_file`` back to ``config.report``), and the pilot kept at a fixed
default path (``pilot_path`` returning ``DEFAULT``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab.cli import _health_file, _reference_file, _round_path
from computronium.lab.config import LabConfig

if TYPE_CHECKING:
    from pathlib import Path


def _scratch(tmp_path: Path) -> LabConfig:
    return LabConfig(store=tmp_path / "scratch" / "lab.sqlite3")


def test_every_artifact_follows_its_store(tmp_path: Path) -> None:
    """The measured case: a scratch store, the default report's directory."""
    config = LabConfig(
        store=tmp_path / "scratch" / "lab.sqlite3",
        report=tmp_path / "shared" / "report.md",
        pilot=tmp_path / "shared" / "pilot.json",
    )
    root = config.store.parent

    for path in (
        _health_file(config),
        _reference_file(config),
        _round_path(config),
        config.store.with_name("patterns.md"),
    ):
        assert path.parent == root, f"{path} is not beside {config.store}"
    assert config.report_path.parent == tmp_path / "shared"
    assert config.pilot_path.parent == tmp_path / "shared"


def test_the_default_store_keeps_its_canonical_files() -> None:
    config = LabConfig()

    assert config.pilot_path.parent == config.store.parent
    assert config.report_path.parent == config.store.parent
    assert _health_file(config) == config.store.with_name("health.json")


def test_an_operator_may_name_artifacts_explicitly(tmp_path: Path) -> None:
    named = tmp_path / "elsewhere" / "pilot.json"
    config = LabConfig(store=tmp_path / "s.sqlite3", pilot=named)

    assert config.pilot_path == named


def test_a_narrowed_write_never_touches_another_store(tmp_path: Path) -> None:
    """The measured failure: a scratch store wrote the default store's matrix."""
    from computronium.lab import cli
    from computronium.lab.cell import CellResult, CellSpec
    from computronium.lab.space import Box

    config = _scratch(tmp_path)
    stored = [
        CellResult(
            spec=CellSpec(box=Box(), task="xor", seed=0, epochs=1),
            status="ok",
            metrics={"val_acc": 1.0},
            ruler="val_acc",
        )
    ]

    cli._write_matrix(config, stored)  # pyright: ignore[reportPrivateUsage]

    assert _health_file(config).is_file()
    assert _health_file(config) != _health_file(LabConfig())
