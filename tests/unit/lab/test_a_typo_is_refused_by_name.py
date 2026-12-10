"""Lock: a declaration typo is one named line, not a traceback.

Measured 2026-12-10: ``comp campaign --tasks nope`` and ``comp sec --task
nope`` printed a traceback from the registry instead of a refusal, so an
operator's typo read as a crash. The declaration boundaries already raise
``ValueError`` with the names; ``main`` prints that line and exits 2.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from computronium.lab.cli import main

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_an_unknown_task_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main([
        "campaign",
        "--tasks",
        "nope",
        "--store",
        str(tmp_path / "lab.sqlite3"),
    ])
    assert code == 2
    out = capsys.readouterr().out
    assert "campaign: unknown task(s) ['nope']" in out
    assert "Traceback" not in out
