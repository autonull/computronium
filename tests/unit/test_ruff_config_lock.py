"""The lint gate reads the config the toolchain's ruff accepts (TODO119 T7).

``[tool.ruff.lint]`` selects by rule *name* (``line-too-long``, ``no-self-use``)
under ``preview``, which is RUF201's preferred form. Ruff 0.15 rejects the
whole ``pyproject.toml`` for it: ``Unknown rule selector``, exit 2, and no rule
runs. A session that reached for the PATH binary (0.15.9) read that rejection
as a broken config, so the gate must read the *toolchain's* binary and the
dev extra's floor must be a release that parses the file.
"""

from __future__ import annotations

import pathlib
import subprocess
import sys
import tomllib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
#: The first release whose parser accepts names in selectors under preview.
RULES_UNDERSTOOD_FROM = (0, 17)


def _ruff() -> pathlib.Path:
    """The venv's ruff, never the PATH's: the checklist runs the toolchain."""
    binary = pathlib.Path(sys.executable).parent / "ruff"
    if not binary.exists():
        pytest.skip("ruff is not installed in this environment")
    return binary


def test_the_lint_gate_parses_and_passes_on_the_checkout() -> None:
    """The config parses and the checkout lints clean, the CI gate's order."""
    completed = subprocess.run(
        [str(_ruff()), "check"],
        capture_output=True,
        text=True,
        check=False,
        cwd=ROOT,
    )
    assert completed.returncode == 0, completed.stdout[-2000:]


def test_the_declared_floor_parses_the_config() -> None:
    """The dev extra's floor is a release that understands the selectors."""
    declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    specs = declared["project"]["optional-dependencies"]["dev"]
    floor = next(spec for spec in specs if spec.startswith("ruff"))
    version = tuple(int(part) for part in floor.split(">=")[1].split(".")[:2])
    assert version >= RULES_UNDERSTOOD_FROM, floor
