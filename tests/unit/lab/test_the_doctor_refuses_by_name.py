"""Lock R1 (TODO128): the doctor answers before any spend, by name.

``comp doctor`` refuses — each refusal named — for a missing baseline, a
baseline that predates the instrument classification, a stale matrix, an
unpriced or fallback-priced box, a foreign artifact path, a requested device
that does not exist, and a lab source that imports outside the core or
hardcodes a ``results/`` path. A fresh clone (no store, no artifacts)
reads READY.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from computronium.lab import cli, health, pilot
from computronium.lab import doctor as doctor_module
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.health import Health
from computronium.lab.pilot import Price
from computronium.lab.space import Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    import pytest

ROOT = Path(__file__).resolve().parents[3]
BASELINE = ROOT / "configs/lab/health_baseline.json"
LAB_DIR = ROOT / "computronium/lab"


def _verdict(primitive: str) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(update=primitive), task="digits", seed=1),
        status="ok",  # type: ignore[arg-type]
        metrics={"val_acc": 0.9},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _doctor(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    *extra: str,
    store_name: str = "lab.sqlite3",
) -> tuple[int, str]:
    code = cli.main([
        "doctor",
        "--store",
        str(tmp_path / store_name),
        "--baseline",
        str(BASELINE),
        *extra,
    ])
    return code, capsys.readouterr().out


def test_a_fresh_clone_reads_ready(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(ROOT)

    code = cli.main(["doctor", "--store", str(tmp_path / "lab.sqlite3")])

    assert code == 0
    assert "READY" in capsys.readouterr().out
    # The doctor spends nothing and creates nothing.
    assert not (tmp_path / "lab.sqlite3").exists()


def test_a_missing_baseline_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main([
        "doctor",
        "--store",
        str(tmp_path / "lab.sqlite3"),
        "--baseline",
        str(tmp_path / "nope.json"),
    ])

    assert code == 1
    assert "REFUSED: baseline:" in capsys.readouterr().out


def test_a_baseline_older_than_the_instrument_classification_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    stale = Health(
        axis="dynamics",
        primitive="muon",
        task="digits",
        status="error",
        kind="error",
        value=None,
        bar=0.1,
        error="CUDA error: CUBLAS_STATUS_ALLOC_FAILED",
    )
    baseline = tmp_path / "baseline.json"
    health.write(baseline, [stale])

    code = cli.main([
        "doctor",
        "--store",
        str(tmp_path / "lab.sqlite3"),
        "--baseline",
        str(baseline),
    ])

    assert code == 1
    out = capsys.readouterr().out
    assert "baseline:" in out
    assert "predates the instrument classification" in out


def test_a_stale_matrix_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    Store(store_path).append(_verdict("verd0"))
    health.write(tmp_path / "health.json", [])

    code, out = _doctor(tmp_path, capsys)

    assert code == 1
    assert "matrix:" in out
    assert "stale" in out


def test_a_matrix_equal_to_its_rows_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    store = Store(store_path)
    store.append(_verdict("verd0"))
    health.write(tmp_path / "health.json", health.matrix(store.results()))

    code, out = _doctor(tmp_path, capsys)

    assert code == 0
    assert "READY" in out


def test_an_unpriced_box_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    Store(store_path).append(_verdict("verd0"))
    pilot.save(
        tmp_path / "pilot.json",
        [
            Price(
                task="digits",
                fidelity="L0",
                epochs=1,
                startup_s=1.0,
                cell_s=1.0,
                box="some-other-box",
            )
        ],
    )

    code, out = _doctor(tmp_path, capsys)

    assert code == 1
    assert "pilot:" in out
    assert "unpriced" in out
    assert Box(update="verd0").key() in out


def test_a_fallback_price_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    Store(store_path).append(_verdict("verd0"))
    pilot.save(
        tmp_path / "pilot.json",
        [
            Price(
                task="digits",
                fidelity="L0",
                epochs=1,
                startup_s=1.0,
                cell_s=1.0,
                box=Box(update="verd0").key(),
                measured=False,
            )
        ],
    )

    code, out = _doctor(tmp_path, capsys)

    assert code == 1
    assert "fallback" in out


def test_a_measured_price_for_the_stored_box_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    Store(store_path).append(_verdict("verd0"))
    pilot.save(
        tmp_path / "pilot.json",
        [
            Price(
                task="digits",
                fidelity="L0",
                epochs=1,
                startup_s=1.0,
                cell_s=1.0,
                box=Box(update="verd0").key(),
            )
        ],
    )

    code, out = _doctor(tmp_path, capsys)

    assert code == 0
    assert "READY" in out


def test_a_foreign_artifact_path_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _doctor(
        tmp_path, capsys, "--report", str(tmp_path / "elsewhere" / "report.md")
    )

    assert code == 1
    assert "report:" in out
    assert "foreign artifact path" in out


def test_a_requested_device_that_does_not_exist_is_refused(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(doctor_module, "_cuda_available", lambda: False)

    code, out = _doctor(tmp_path, capsys, "--device", "cuda")

    assert code == 1
    assert "device:" in out
    assert "cuda" in out


def test_a_planted_import_outside_the_core_is_refused(tmp_path: Path) -> None:
    package = tmp_path / "lab"
    package.mkdir()
    (package / "plant.py").write_text(
        "import computronium.algorithms\n", encoding="utf-8"
    )

    refusals = doctor_module.source_refusals(package)

    assert len(refusals) == 1
    assert "computronium.algorithms" in refusals[0]
    assert "outside" in refusals[0]


def test_a_planted_results_literal_is_refused(tmp_path: Path) -> None:
    package = tmp_path / "lab"
    package.mkdir()
    (package / "plant.py").write_text(
        'from pathlib import Path\nP = Path("results/lab/x.json")\n',
        encoding="utf-8",
    )

    refusals = doctor_module.source_refusals(package)

    assert len(refusals) == 1
    assert "results/" in refusals[0]


def test_config_alone_may_declare_the_results_default(tmp_path: Path) -> None:
    package = tmp_path / "lab"
    package.mkdir()
    (package / "config.py").write_text(
        'from pathlib import Path\nP = Path("results/lab/lab.sqlite3")\n',
        encoding="utf-8",
    )

    assert doctor_module.source_refusals(package) == []


def test_a_stale_freeze_is_refused_by_name(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from computronium.lab import capability

    stale = tmp_path / "capability.json"
    stale.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(capability, "FREEZE_PATH", stale)

    code, out = _doctor(tmp_path, capsys)

    assert code == 1
    assert "freeze:" in out
    assert "differs from the tree" in out


def test_the_lab_source_itself_is_inside_the_boundary() -> None:
    assert doctor_module.source_refusals(LAB_DIR) == []
