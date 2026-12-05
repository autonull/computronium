"""The release's one stage list (TODO121 R2).

The release used to be a ten-call shell sequence: the stage order lived in a
bash script, so a suite could be dropped and a failure could not name its
stage. ``configs/gates.toml`` is now the stage list, ``scripts/run_gates.py``
is its runner, and ``scripts/run_local_gates.sh`` is one command. This lock
keeps the three in agreement: the declared order, every step implemented
exactly once, and no suite running before the base lane.
"""

from __future__ import annotations

import importlib.util
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
GATES = ROOT / "configs" / "gates.toml"
RUNNER = ROOT / "scripts" / "run_gates.py"
RELEASE = ROOT / "scripts" / "run_local_gates.sh"

STAGES = ("static", "base", "full", "measure")
STEPS = {
    "static": ("format", "lint", "pyright-ratchet", "identity-locks"),
    "base": ("sync-dev", "fast-suite", "import-lock"),
    "full": ("sync-test-full", "property", "rest", "serial"),
    "measure": ("coverage", "coverage-ratchet", "audit", "build", "docs"),
}


def _stages() -> list[tuple[str, tuple[str, ...]]]:
    data = tomllib.loads(GATES.read_text(encoding="utf-8"))
    return [(stage["name"], tuple(stage["steps"])) for stage in data["stage"]]


def _runner() -> ModuleType:
    spec = importlib.util.spec_from_file_location("_release_gates", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_stage_order_is_the_plan_order() -> None:
    """A stage list that reorders the release is a second plan."""
    assert [name for name, _ in _stages()] == list(STAGES)


def test_every_stage_runs_its_steps_in_order() -> None:
    """The one stage list, one entry per stage, the plan's steps."""
    assert dict(_stages()) == STEPS


def test_every_step_is_implemented_once() -> None:
    """A declared step with no command is a stage that silently passes."""
    declared = [step for _, steps in _stages() for step in steps]
    assert len(declared) == len(set(declared))
    missing = sorted(set(declared) - set(_runner().STEPS))
    assert not missing, f"steps without a command: {missing}"


def test_the_base_lane_runs_before_the_full_lane() -> None:
    """A full env cannot prove the cell path is family-free."""
    names = [name for name, _ in _stages()]
    assert names.index("base") < names.index("full") < names.index("measure")


def test_the_release_is_one_command_not_a_shell_sequence() -> None:
    """The shell script delegates to the runner; it runs no suite itself."""
    script = RELEASE.read_text(encoding="utf-8")
    assert "run_gates.py" in script
    assert "pytest" not in script
