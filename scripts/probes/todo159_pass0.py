"""TODO159 pass 0: split the live store from the archive by code version.

The plan-start store holds 6,940 rows from 59 code versions; 84 rows at the
requalification version (``2d503d706ca3…``, TODO158's frozen HEAD) are the live
baseline and the rest is inventory. This probe moves every other batch, with
its WAL sidecars, to ``results/archive/<date>/`` and writes a manifest that
names the live version, the kept batches and every moved batch. ``--dry-run``
(the default) prints the split and writes nothing.

Run it from the repository root::

    uv run python scripts/probes/todo159_pass0.py --apply
"""

from __future__ import annotations

import argparse
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence


def _sidecars(path: Path) -> list[Path]:
    return [
        candidate
        for candidate in (
            path.with_name(path.name + "-wal"),
            path.with_name(path.name + "-shm"),
        )
        if candidate.exists()
    ]


def _describe(path: Path, version: str, rows: int, created: str) -> dict[str, object]:
    return {
        "file": path.name,
        "version": version,
        "rows": rows,
        "created": created,
    }


def split(
    results_dir: Path, live_version: str
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Live and archive batch descriptions, sorted by file name."""
    from computronium.measure.batch import scan_batches

    live: list[dict[str, object]] = []
    archive: list[dict[str, object]] = []
    for snapshot in scan_batches(results_dir):
        described = _describe(
            snapshot.path,
            snapshot.version,
            len(snapshot.results),
            snapshot.created,
        )
        target = live if snapshot.version == live_version else archive
        target.append(described)
    return live, archive


def move_batches(
    results_dir: Path, archive_dir: Path, batches: Sequence[dict[str, object]]
) -> None:
    """Move each batch and its sidecars, preserving the file name."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    for batch in batches:
        source = results_dir / str(batch["file"])
        for path in (source, *_sidecars(source)):
            if path.exists():
                shutil.move(str(path), str(archive_dir / path.name))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument(
        "--archive-dir", type=Path, default=Path("results/archive/2026-12-19")
    )
    parser.add_argument(
        "--live-version",
        default="2d503d706ca3dd9e7c80549c1c16e4cddc3ba8e5b0c7862b2df7d488361b6a19",
        help="the code version kept in the live store (TODO158's frozen HEAD)",
    )
    parser.add_argument(
        "--manifest", type=Path, default=Path("results/archive/2026-12-19.json")
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    live, archive = split(args.results_dir, args.live_version)
    live_rows = sum(int(batch["rows"]) for batch in live)
    archive_rows = sum(int(batch["rows"]) for batch in archive)
    print(
        f"live: {len(live)} batch(es), {live_rows} row(s); "
        f"archive: {len(archive)} batch(es), {archive_rows} row(s)"
    )
    manifest = {
        "created": datetime.now(UTC).isoformat(),
        "live_version": args.live_version,
        "live_batches": live,
        "live_rows": live_rows,
        "archive_batches": archive,
        "archive_rows": archive_rows,
        "archive_dir": str(args.archive_dir),
    }
    if not args.apply:
        print(json.dumps(manifest, indent=2, sort_keys=True))
        return 0
    move_batches(args.results_dir, args.archive_dir, archive)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"moved {len(archive)} batch(es) to {args.archive_dir}")
    print(f"manifest: {args.manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
