"""F3 — the baseline names a regression: old value, new value and both boxes."""

from __future__ import annotations

import argparse
from pathlib import Path

from computronium.lab import health
from computronium.lab.cli import _health_verdict
from computronium.lab.health import Health, check, render_regressions, write

ROOT = Path(__file__).resolve().parents[3]


def _row(kind: str, value: float, box: str) -> Health:
    return Health(
        axis="update",
        primitive="adam",
        task="digits",
        status="ok" if kind != "error" else "error",
        kind=kind,  # type: ignore[arg-type]
        value=value,
        bar=0.1,
        box=box,
    )


def test_a_regressed_primitive_fails_the_check(tmp_path: Path) -> None:
    baseline = [_row("healthy", 0.9420, "old-box")]
    current = [_row("below_bar", 0.1310, "new-box")]

    regressions = check(current, baseline)

    assert len(regressions) == 1
    text = render_regressions(regressions)
    assert "0.9420" in text and "0.1310" in text
    assert "old-box" in text and "new-box" in text

    path = tmp_path / "health_baseline.json"
    write(path, baseline)
    args = argparse.Namespace(write_baseline=False, check=True, baseline=path)
    assert _health_verdict(args, current) == 1
    assert _health_verdict(args, baseline) == 0


def test_the_committed_baseline_is_a_floor() -> None:
    """A gate with no floor passes everything: F3 needs a written baseline."""
    rows = health.read(ROOT / health.BASELINE)

    assert rows
    assert any(row.kind == "healthy" for row in rows)
