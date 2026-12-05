"""Run the release's stage list: one command, base lane first.

The stage list is data (``configs/gates.toml``); this module is the one place
each step's commands live. A stage runs in order, a red step stops the release,
and the log names the stage and step that failed.

The release used to be a shell sequence of pytest calls, so the suite order was
a property of a script: adding a suite meant editing shell, and a stage could
not be named in a failure. The base lane runs first because a full environment
cannot prove the cell path is family-free: a red base stops the release before
the full env pays the property shard.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

__all__ = ["STEPS", "main"]

ROOT: Final = Path(__file__).resolve().parent.parent
GATES: Final = ROOT / "configs" / "gates.toml"
BASE_LANE: Final = ".venv-base"
READINESS_CONFIG: Final = "configs/readiness_campaign.yaml"
COVERAGE_JSON: Final = "logs/coverage.json"
COVERAGE_FILE: Final = ROOT / "logs" / ".coverage"

type Command = tuple[list[str], dict[str, str]]
type Stage = tuple[str, tuple[str, ...]]


def _run(argv: list[str], env: dict[str, str] | None = None) -> Command:
    return argv, env or {}


def _coverage() -> bool:
    return os.environ.get("COVERAGE") == "1"


def _coverage_opts() -> list[str]:
    if not _coverage():
        return ["-n", "4"]
    return [
        "--cov=computronium",
        "--cov-context=test",
        "--cov-append",
        "--cov-report=",
        "--durations=0",
        "--durations-min=0",
        "-n",
        "0",
    ]


def _suite(*paths: str, extra: tuple[str, ...] = ()) -> Command:
    return _run([
        "uv",
        "run",
        "python",
        "-m",
        "pytest",
        *paths,
        *_coverage_opts(),
        "-q",
        "-rf",
        "--tb=line",
        *extra,
    ])


def _format() -> list[Command]:
    return [_run(["uv", "run", "ruff", "format", "--check", "."])]


def _lint() -> list[Command]:
    return [_run(["uv", "run", "ruff", "check", "."])]


def _pyright_ratchet() -> list[Command]:
    return [_run(["uv", "run", "python", "scripts/check_pyright_ratchet.py"])]


def _identity_locks() -> list[Command]:
    return [
        _run([
            "uv",
            "run",
            "python",
            "-m",
            "pytest",
            "tests/property/test_gate_order_lock.py",
            "tests/property/test_lint_count_ratchet.py",
            "tests/unit/test_github_workflows_disabled.py",
            "tests/test_timeout_marker_policy.py",
            "-q",
        ])
    ]


def _sync_dev() -> list[Command]:
    return [_run(["uv", "sync", "--dev"], {_base_env(): BASE_LANE})]


def _fast_suite() -> list[Command]:
    return [_run(["bash", "scripts/run_fast_gates.sh"], {_base_env(): BASE_LANE})]


def _import_lock() -> list[Command]:
    return [
        _run(
            [
                "uv",
                "run",
                "python",
                "-m",
                "pytest",
                "tests/property/test_layering_lock.py",
                "-q",
            ],
            {_base_env(): BASE_LANE},
        )
    ]


def _sync_test_full() -> list[Command]:
    return [_run(["uv", "sync", "--dev", "--group", "test-full"])]


def _property() -> list[Command]:
    if _coverage():
        for path in COVERAGE_FILE.parent.glob(".coverage*"):
            path.unlink(missing_ok=True)
    store = _readiness_store()
    store.unlink(missing_ok=True)
    return [
        _suite(
            "tests/property",
            "tests/integration/test_gallery_lock.py::test_figure_lock",
            extra=("--ignore=tests/property/test_experiment_invariants.py",),
        ),
        _run([
            "uv",
            "run",
            "comp",
            "run",
            "--spec",
            READINESS_CONFIG,
            "--store",
            str(store),
            "--device",
            "cpu",
            "--max-workers",
            "1",
        ]),
        _suite(
            "tests/property/test_experiment_invariants.py",
            extra=("--experiment-db", str(store)),
        ),
    ]


def _rest() -> list[Command]:
    return [
        _suite("tests/primitives"),
        _suite("tests/acceleration"),
        _suite("tests/unit"),
        _suite("tests/integration", extra=("-m", "demo")),
        _suite(
            "tests/acceptance",
            extra=(
                "--ignore=tests/acceptance/test_campaign_lock.py",
                "--ignore=tests/acceptance/test_campaign_evidence_lock.py",
                "--deselect=tests/acceptance/test_todo63_scientific_validation.py"
                "::TestFromScratchTest",
            ),
        ),
    ]


def _serial() -> list[Command]:
    return [
        _run([
            "uv",
            "run",
            "python",
            "-m",
            "pytest",
            "tests/acceptance/test_todo63_scientific_validation.py"
            "::TestFromScratchTest",
            "-q",
            "-rf",
            "--tb=line",
            "-n",
            "1",
        ]),
        _run([
            "uv",
            "run",
            "python",
            "-m",
            "pytest",
            "tests/acceptance/test_campaign_lock.py",
            "tests/acceptance/test_campaign_evidence_lock.py",
            "-q",
            "-rf",
            "--tb=line",
            "-n",
            "1",
        ]),
        _run(["bash", "scripts/run_experiment_smoke.sh"]),
    ]


def _coverage_step() -> list[Command]:
    if not _coverage():
        return []
    return [_run(["uv", "run", "coverage", "json", "-o", COVERAGE_JSON])]


def _coverage_ratchet() -> list[Command]:
    if not _coverage():
        return []
    return [
        _run([
            "uv",
            "run",
            "python",
            "scripts/check_coverage_ratchet.py",
            "--coverage-json",
            COVERAGE_JSON,
        ])
    ]


def _audit() -> list[Command]:
    return [_run(["uv", "run", "pip-audit"])]


def _build() -> list[Command]:
    return [_run(["uv", "run", "python", "-m", "build"])]


def _docs() -> list[Command]:
    return [
        _run(["uv", "run", "python", "scripts/generate_docs.py", "--all", "--check"])
    ]


STEPS: Final[dict[str, Callable[[], list[Command]]]] = {
    "format": _format,
    "lint": _lint,
    "pyright-ratchet": _pyright_ratchet,
    "identity-locks": _identity_locks,
    "sync-dev": _sync_dev,
    "fast-suite": _fast_suite,
    "import-lock": _import_lock,
    "sync-test-full": _sync_test_full,
    "property": _property,
    "rest": _rest,
    "serial": _serial,
    "coverage": _coverage_step,
    "coverage-ratchet": _coverage_ratchet,
    "audit": _audit,
    "build": _build,
    "docs": _docs,
}


def _base_env() -> str:
    return "UV_PROJECT_ENVIRONMENT"


def _readiness_store() -> Path:
    return (
        Path(os.environ.get("TMPDIR", "/tmp")) / "computronium_release_readiness.duckdb"
    )


def _read_stages() -> list[Stage]:
    data = tomllib.loads(GATES.read_text(encoding="utf-8"))
    return [(stage["name"], tuple(stage["steps"])) for stage in data["stage"]]


def _parser(stages: Sequence[str]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run_gates.py",
        description="Run the release's stage list from configs/gates.toml.",
    )
    parser.add_argument(
        "stages",
        nargs="*",
        choices=stages,
        help="stages to run, in the declared order (default: every stage)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="print the stage list and exit",
    )
    return parser


def _selected(stages: list[Stage], names: list[str]) -> list[Stage]:
    return [stage for stage in stages if not names or stage[0] in names]


def main(argv: list[str] | None = None) -> int:
    """Run the stage list, stopping at the first red step."""
    stages = _read_stages()
    args = _parser([name for name, _ in stages]).parse_args(argv)
    if args.list:
        for name, steps in stages:
            print(f"{name}: {', '.join(steps)}")
        return 0

    os.environ.setdefault("UV_LINK_MODE", "copy")
    cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    cache = cache / "computronium" / "torchinductor"
    cache.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("TORCHINDUCTOR_CACHE_DIR", str(cache))

    for name, steps in _selected(stages, args.stages):
        for step in steps:
            commands = STEPS[step]()
            print(f"\n=== {name}: {step} ===", flush=True)
            if not commands:
                print("(no command: gated by COVERAGE)", flush=True)
                continue
            for command, env in commands:
                completed = subprocess.run(
                    command,
                    cwd=ROOT,
                    env=os.environ | env,
                    check=False,
                )
                if completed.returncode != 0:
                    print(f"\nlocal gates: FAIL ({name}: {step})", file=sys.stderr)
                    return completed.returncode

    print("\nlocal gates: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
