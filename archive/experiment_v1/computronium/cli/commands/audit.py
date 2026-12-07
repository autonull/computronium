"""The audit: the loop's FALSIFY step, one command (TODO122 I2).

T1 replays every recorded claim at its registration's box. T2 swaps the
arms and proves the replay turns red on them: a claim that replays as a claim
with its arms swapped is the defect. The varied knob is not a box field
(TODO122 X1), so the arms, not the control box, are the fault injection.
T5 censuses the locks, the registrations, the gap table and the defect queue.
A red check names its defect, and the exit code is the verdict.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, TypedDict

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[3]
CLAIMS: Final = "results/sec_claims/claims.json"
REGISTRATIONS: Final = "configs/preregistrations"
PLANS: Final = "configs/plans"


class Replay(TypedDict):
    """One recorded claim replayed at its registration's box."""

    primitive: str
    recorded: str
    replayed: str
    injected: str | None
    agrees: bool
    detects: bool


class Defects(TypedDict):
    """The defect queue's census: its rows and its record gaps."""

    rows: int
    classes: int
    unfiled: int
    statusless: int


class Report(TypedDict):
    """The audit's three checks and its verdict."""

    replays: list[Replay]
    defects: Defects
    dead_locks: list[str]
    locks: int
    registrations: int
    plans: int
    gaps: int
    green: bool
    red: list[str]


def _replay(record: Mapping[str, Any], *, injected: bool) -> str:
    """The claim's verdict at its registration's box, or with the arms swapped."""
    from computronium.experiment.sec_claims import (
        recorded_registration,
        replay_box,
        replay_claim,
    )
    from computronium.experiment.sec_deep_dive import claim_verdict
    from computronium.validation.preregistration import PairedComparison

    if not injected:
        return replay_claim(record)
    effect = record.get("effect")
    if effect is None:
        return "coordinate"
    paired = PairedComparison(
        n=int(effect["n"]),
        mean_diff=-float(effect["mean_diff"]),
        ci_lower=-float(effect["ci_upper"]),
        ci_upper=-float(effect["ci_lower"]),
        p_value=float(effect["p_value"]),
        cohens_dz=-float(effect["cohens_dz"]),
    )
    return claim_verdict(paired, recorded_registration(record), replay_box(record))


def _replays(records: tuple[Mapping[str, Any], ...]) -> list[Replay]:
    """T1 and T2: each claim replays, and the swapped arms turn it red."""
    replays: list[Replay] = []
    for record in records:
        recorded = str(record.get("verdict") or "")
        replayed = _replay(record, injected=False)
        injected = _replay(record, injected=True) if record.get("effect") else None
        replays.append({
            "primitive": str((record.get("candidate") or {}).get("primitive") or ""),
            "recorded": recorded,
            "replayed": replayed,
            "injected": injected,
            "agrees": replayed == recorded,
            # A claim that replays as a claim with its arms swapped means the
            # replay cannot tell the arms apart (TODO122 X9).
            "detects": replayed != "claim" or injected != "claim",
        })
    return replays


def _defects(root: Path) -> Defects:
    from computronium.experiment.evidence.reader import read_corpus
    from computronium.experiment.surface.defects import cluster_screens

    corpus = read_corpus(root, stores=False)
    rows = corpus.defective()
    return {
        "rows": len(rows),
        "classes": len(cluster_screens(rows)),
        "unfiled": len(corpus.unfiled()),
        "statusless": sum(1 for row in corpus.screens if "status" not in row.screen),
    }


def audit(root: Path = ROOT) -> Report:
    """The audit's three checks, measured from the artifacts and the register."""
    from computronium.experiment.locks import declared_locks, unresolved_locks
    from computronium.experiment.schema.gaps import GAPS
    from computronium.experiment.sec_claims import claim_records
    from computronium.validation.preregistration import registration_kind

    records = claim_records(root / CLAIMS)
    replays = _replays(records)
    # The locks live in the source tree: ``--root`` names the data directory.
    dead = list(unresolved_locks(ROOT))
    kinds = [
        registration_kind(json.loads(path.read_text(encoding="utf-8")))
        for directory in (REGISTRATIONS, PLANS)
        for path in sorted((root / directory).glob("*.json"))
    ]
    red = [f"{lock}: no such test" for lock in dead]
    red.extend(
        f"{replay['primitive']}: replays {replay['replayed']}, recorded "
        f"{replay['recorded']}"
        for replay in replays
        if not replay["agrees"]
    )
    red.extend(
        f"{replay['primitive']}: the swapped arms replay as a claim"
        for replay in replays
        if not replay["detects"]
    )
    return {
        "replays": replays,
        "defects": _defects(root),
        "dead_locks": dead,
        "locks": len(declared_locks()),
        "registrations": sum(1 for kind in kinds if kind != "plan"),
        "plans": kinds.count("plan"),
        "gaps": len(GAPS),
        "green": not red,
        "red": red,
    }


def _render(report: Report) -> None:
    print("Computronium audit")
    print("=" * 18)
    print(f"T1 replay: {len(report['replays'])} recorded claim(s)")
    for replay in report["replays"]:
        injected = "n/a" if replay["injected"] is None else str(replay["injected"])
        print(
            f"  {replay['primitive']}: {replay['recorded']} -> "
            f"{replay['replayed']} (arms swapped: {injected})"
        )
    defects = report["defects"]
    print(
        f"T5 census: {report['locks']} locks, {len(report['dead_locks'])} dead; "
        f"{report['registrations']} registrations + {report['plans']} plans; "
        f"{report['gaps']} capability gaps"
    )
    print(
        f"  defects: {defects['rows']} rows, {defects['classes']} classes, "
        f"{defects['unfiled']} unfiled, {defects['statusless']} status-less"
    )
    print("verdict: GREEN" if report["green"] else "verdict: RED")
    for line in report["red"]:
        print(f"  {line}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="comp audit",
        description="The loop's FALSIFY step: replay, fault injection, census.",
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
    """Print the audit's verdict: exit 1 when a check is red."""
    args = _parser().parse_args(argv)
    report = audit(args.root)
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        _render(report)
    return 0 if report["green"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
