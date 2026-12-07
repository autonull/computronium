"""The plan's scoreboard in one command: the rows a session must read first.

The scoreboard is measured from five sources, and a session that reads them by
hand pays the cost the command removes. Every row is read from the command or
file that owns it — the family table for the environment, the reader for the
defect queue, the ratchet file for coverage, the claims artifact for the claim
count and the atlas artifact for the map. A row with no artifact names the
command that writes it; the command never parses the plan (TODO122 X2/X4).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from typing import Final, TypedDict

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[3]
ATLAS_COMMAND: Final = "comp plan status --atlas"
ATLAS_ARTIFACT: Final = "results/coverage/atlas.json"
CLAIMS_ARTIFACT: Final = "results/sec_claims/claims.json"
REGISTRATIONS: Final = "configs/preregistrations"
PLANS: Final = "configs/plans"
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


class Claims(TypedDict):
    """The committed claim records: the verdicts they replay to.

    ``unpriced`` is a record whose pair carries no numbers: it is a capability
    gap, not a verdict, and the row counts it instead of dropping it.
    """

    claims: int
    marginals: int
    coordinates: int
    refusals: int
    defects: int
    unpriced: int
    total: int
    artifact: str | None


class Registrations(TypedDict):
    """The committed registrations, classed apart from the campaign plans."""

    registrations: int
    plans: int


class Atlas(TypedDict):
    """The atlas artifact: its measurements, or why this read has none."""

    command: str
    artifact: str
    read: bool
    measurements: int | None
    pairs: int | None
    gaps: int | None
    holes: int | None
    tasks: int | None
    records: int | None
    reason: str | None


class Status(TypedDict):
    """The scoreboard, one row per source."""

    environment: Environment
    base_lane: BaseLane
    defects: Defects
    coverage: Coverage
    claims: Claims
    registrations: Registrations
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


def _claims(root: Path) -> Claims:
    """The committed claim records, counted by the verdict they replay to."""
    from computronium.experiment.sec_claims import claim_records, replay_claim

    records = claim_records(root / CLAIMS_ARTIFACT)
    priced = [record for record in records if record.get("effect") is not None]
    verdicts = [replay_claim(record) for record in priced]
    return {
        "claims": verdicts.count("claim"),
        "marginals": verdicts.count("marginal"),
        "coordinates": verdicts.count("coordinate"),
        "refusals": verdicts.count("refused"),
        "defects": verdicts.count("defect"),
        "unpriced": len(records) - len(priced),
        "total": len(records),
        "artifact": CLAIMS_ARTIFACT if records else None,
    }


def _registrations(root: Path) -> Registrations:
    """The registrations and campaign plans, classed by their declared keys."""
    from computronium.validation.preregistration import registration_kind

    kinds = [
        registration_kind(json.loads(path.read_text(encoding="utf-8")))
        for directory in (REGISTRATIONS, PLANS)
        for path in sorted((root / directory).glob("*.json"))
    ]
    return {
        "registrations": sum(1 for kind in kinds if kind != "plan"),
        "plans": kinds.count("plan"),
    }


def _atlas(root: Path) -> Atlas:
    """The atlas artifact, or the reason this read has none."""
    report: Atlas = {
        "command": ATLAS_COMMAND,
        "artifact": ATLAS_ARTIFACT,
        "read": False,
        "measurements": None,
        "pairs": None,
        "gaps": None,
        "holes": None,
        "tasks": None,
        "records": None,
        "reason": f"no atlas artifact; {ATLAS_COMMAND} writes it",
    }
    path = root / ATLAS_ARTIFACT
    if not path.exists():
        return report
    data = json.loads(path.read_text(encoding="utf-8"))
    report.update({
        "read": True,
        "reason": None,
        "measurements": data.get("measurements"),
        "pairs": len(data.get("pairs") or {}),
        "gaps": len(data.get("pair_gaps") or {}),
        "holes": len(data.get("pair_holes") or ()),
        "tasks": len(data.get("untouched_tasks") or ()),
        "records": data.get("records"),
    })
    return report


def _write_atlas(root: Path) -> Atlas:
    """Measure the corpus once and commit the atlas artifact."""
    from computronium.experiment.evidence.corpus import (
        default_store_paths,
        scan_corpus,
    )

    coverage = scan_corpus(default_store_paths(root), root=root)
    payload = coverage.to_dict()
    path = root / ATLAS_ARTIFACT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return _atlas(root)


def _status(root: Path) -> Status:
    """Every scoreboard row a read can produce, measured from its source."""
    return {
        "environment": _environment(),
        "base_lane": {
            "environment": ".venv-base",
            "present": (root / ".venv-base").exists(),
        },
        "defects": _defects(root),
        "coverage": _coverage(root),
        "claims": _claims(root),
        "registrations": _registrations(root),
        "atlas": _atlas(root),
    }


def _render(status: Status) -> None:
    """Print the scoreboard, one row per source, aligned on its label."""
    environment = status["environment"]
    installed = environment["installed"]
    missing = environment["missing"]
    coverage = status["coverage"]
    defects = status["defects"]
    claims = status["claims"]
    registrations = status["registrations"]
    atlas = status["atlas"]
    claims_row = (
        f"{claims['claims']} claims, {claims['marginals']} marginals, "
        f"{claims['coordinates']} coordinates, "
        f"{claims['refusals']} refused, {claims['defects']} defects, "
        f"{claims['unpriced']} unpriced ({claims['artifact'] or 'no artifact'})"
    )
    atlas_row = (
        f"{atlas['measurements']} measurements / {atlas['pairs']} pairs; "
        f"{atlas['gaps']} named gaps, {atlas['holes']} holes, "
        f"{atlas['tasks']} untouched tasks; {atlas['records']} records"
        if atlas["read"]
        else atlas["reason"] or f"not read; {atlas['command']}"
    )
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
        "claims": claims_row,
        "registrations": (
            f"{registrations['registrations']} registrations + "
            f"{registrations['plans']} plans"
        ),
        "atlas": atlas_row,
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
    parser.add_argument(
        "--atlas",
        action="store_true",
        help="measure the corpus and commit the atlas artifact first (42 s)",
    )
    parser.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Print the scoreboard that TODO121's first action reads."""
    args = _parser().parse_args(argv)
    if args.atlas:
        _write_atlas(args.root)
    status = _status(args.root)
    if args.format == "json":
        print(json.dumps(status, indent=2))
    else:
        _render(status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
