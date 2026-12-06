"""The plan's scoreboard in one command: the rows a session must read first.

The scoreboard is measured from five sources, and a session that reads them by
hand pays the cost the command removes. Every row is read from the command or
file that owns it — the family table for the environment, the reader for the
defect queue, the ratchet file for coverage, the registration directory for
the claim count — and the command never parses the plan. The atlas is named
with its own command: it reads the stores and is not a first-second row.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from typing import Final, TypedDict

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[3]
ATLAS_COMMAND: Final = "comp coverage report --corpus"
FAMILIES: Final = "configs/preregistrations"
RATCHET: Final = "configs/coverage_ratchet.json"


class Environment(TypedDict):
    """The family packages the current env has, and the ones it is missing."""

    declared: int
    installed: list[str]
    missing: list[str]


class BaseLane(TypedDict):
    """Whether the base lane's environment exists."""

    environment: str
    present: bool


class Defects(TypedDict):
    """The defect queue's shape: rows, classes, and the record gaps."""

    total: int
    unfiled: int
    statusless: int
    unregistered: int
    classes: int


class Coverage(TypedDict):
    """The committed coverage ratchet."""

    percent: float | None
    statements: int | None
    covered: int | None
    measured: str | None


class Atlas(TypedDict):
    """The atlas row: its command, and whether this read paid for it."""

    command: str
    read: bool


class Status(TypedDict):
    """The scoreboard, one row per source."""

    environment: Environment
    base_lane: BaseLane
    defects: Defects
    coverage: Coverage
    registrations: int
    atlas: Atlas


def _environment() -> Environment:
    """The family packages the current env has, and the ones it is missing."""
    from computronium._dependencies import FAMILY_DEPENDENCIES

    installed: list[str] = []
    missing: list[str] = []
    for package in FAMILY_DEPENDENCIES:
        try:
            present = importlib.util.find_spec(package) is not None
        except ImportError, ModuleNotFoundError, ValueError:
            present = False
        (installed if present else missing).append(package)
    return {
        "declared": len(FAMILY_DEPENDENCIES),
        "installed": installed,
        "missing": missing,
    }


def _defects(root: Path) -> Defects:
    """The defect queue: rows, classes, and the record gaps."""
    from computronium.experiment.evidence.reader import read_corpus
    from computronium.experiment.surface.defects import cluster_screens

    corpus = read_corpus(root, stores=False)
    rows = corpus.defective()
    clusters = cluster_screens(rows)
    return {
        "total": len(rows),
        "unfiled": len(corpus.unfiled()),
        "statusless": sum(1 for row in corpus.screens if "status" not in row.screen),
        "unregistered": sum(
            1 for cluster in clusters if cluster["defect_class"] == "unregistered"
        ),
        "classes": len(clusters),
    }


def _coverage(root: Path) -> Coverage:
    """The committed coverage ratchet: its percent and the run that produced it."""
    data = json.loads((root / RATCHET).read_text(encoding="utf-8"))
    return {
        "percent": data.get("percent"),
        "statements": data.get("statements"),
        "covered": data.get("covered"),
        "measured": data.get("measured"),
    }


def _registrations(root: Path) -> int:
    """How many claims are committed under ``configs/preregistrations``."""
    return sum(1 for _ in (root / FAMILIES).glob("*.json"))


def _status(root: Path) -> Status:
    """Every scoreboard row a fast read can produce, and the atlas's command."""
    return {
        "environment": _environment(),
        "base_lane": {
            "environment": ".venv-base",
            "present": (root / ".venv-base").exists(),
        },
        "defects": _defects(root),
        "coverage": _coverage(root),
        "registrations": _registrations(root),
        "atlas": {"command": ATLAS_COMMAND, "read": False},
    }


def _render(status: Status) -> None:
    """Print the scoreboard, one row per source, aligned on its label."""
    environment = status["environment"]
    installed = environment["installed"]
    missing = environment["missing"]
    coverage = status["coverage"]
    defects = status["defects"]
    rows = {
        "family packages": (
            f"{len(installed)} of {environment['declared']} installed"
            + (f"; missing: {', '.join(missing)}" if missing else "")
        ),
        "base lane": (
            "environment present: .venv-base"
            if status["base_lane"]["present"]
            else "absent"
        ),
        "defects": (
            f"{defects['total']} rows, {defects['classes']} classes, "
            f"{defects['unfiled']} unfiled, {defects['statusless']} status-less, "
            f"{defects['unregistered']} unregistered"
        ),
        "coverage ratchet": (
            f"{coverage['percent'] or 0.0:.2f}% "
            f"({coverage['covered']} / {coverage['statements']}, "
            f"measured {coverage['measured']})"
        ),
        "registrations": f"{status['registrations']} in {FAMILIES}",
        "atlas": f"not read; {ATLAS_COMMAND}",
    }
    print("Computronium plan status")
    print("=" * 25)
    for label, value in rows.items():
        print(f"{label:<18} {value}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="comp plan",
        description="The plan's scoreboard, measured in one command.",
    )
    parser.add_argument(
        "plan_command",
        nargs="?",
        default="status",
        choices=("status",),
        help="status: the scoreboard's rows (default)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="Repository root holding results/ and configs/ (default: the repo)",
    )
    parser.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Print the scoreboard that TODO121's first action reads."""
    args = _parser().parse_args(argv)
    status = _status(args.root)
    if args.format == "json":
        print(json.dumps(status, indent=2))
    else:
        _render(status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
