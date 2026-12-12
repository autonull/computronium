"""Write or check the legality-drift census (TODO128 R3).

``uv run python scripts/simplify/legality_drift.py`` rewrites
``configs/lab/legality_drift.json`` from the freeze and the tree's
registry; ``--check`` exits 1 when the committed census differs. A drift
that grew is a second legality rule; a drift that shrank is progress and
re-baselines in the same commit.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from computronium.experiment.capability import build
from computronium.experiment.legality_drift import CENSUS_PATH, census, drift, probed


def _text() -> str:
    payload = build()
    found = drift(payload)
    return json.dumps(census(found, probed(payload)), indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    text = _text()
    if "--check" in args:
        current = (
            CENSUS_PATH.read_text(encoding="utf-8") if CENSUS_PATH.exists() else ""
        )
        if current != text:
            print(
                f"legality drift stale: {CENSUS_PATH} differs from the tree; "
                "regenerate with `uv run python scripts/simplify/legality_drift.py` "
                "and name the change in the round's page"
            )
            return 1
        print(f"legality drift current: {CENSUS_PATH}")
        return 0
    CENSUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    CENSUS_PATH.write_text(text, encoding="utf-8")
    print(f"legality drift written: {CENSUS_PATH} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
