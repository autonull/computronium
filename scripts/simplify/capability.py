"""Regenerate or check the capability freeze (TODO128).

``uv run python scripts/simplify/capability.py`` rewrites
``configs/lab/capability.json`` from the tree; ``--check`` exits 1 when the
committed freeze differs. The generation lives in
``computronium.experiment.capability`` — this script is the command the rounds run.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from computronium.experiment.capability import FREEZE_PATH, build, canonical


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    text = canonical(build())
    if "--check" in args:
        current = (
            FREEZE_PATH.read_text(encoding="utf-8") if FREEZE_PATH.exists() else ""
        )
        if current != text:
            print(
                f"capability freeze stale: {FREEZE_PATH} differs from the tree; "
                "regenerate with `uv run python scripts/simplify/capability.py` "
                "and name the change in the round's page"
            )
            return 1
        print(f"capability freeze current: {FREEZE_PATH}")
        return 0
    FREEZE_PATH.parent.mkdir(parents=True, exist_ok=True)
    FREEZE_PATH.write_text(text, encoding="utf-8")
    print(f"capability freeze written: {FREEZE_PATH} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
