"""Paths named by the live pages, and whether the tree has them.

Walks ``README.md``, ``docs/*.md``, ``docs/readme/*.md`` and
``docs/slides/*.md`` and extracts every ``tests/``, ``scripts/``,
``computronium/`` and ``docs/`` path. ``docs/index.md``/``index.html`` are
gitignored artifacts and are skipped; ``docs/archive`` is not scanned. A page
that opens with a ``> **Record.**`` note is a record of a past audit, not a
live claim, and is skipped too.

Measured 2026-12-14 at ``3d780287``: 69 pages, 29 missing paths, including
five of the developer guide's six never-bypassed lock tests.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGES = (
    ROOT / "README.md",
    *sorted((ROOT / "docs").glob("*.md")),
    *sorted((ROOT / "docs/readme").glob("*.md")),
    *sorted((ROOT / "docs/slides").glob("*.md")),
)
SKIP = {"docs/index.md"}
RECORD = "> **Record.**"
PATH = re.compile(
    r"\b((?:tests|scripts|computronium|docs)/[\w./-]+\.(?:py|md|svg|txt|json|toml))"
)


def main() -> None:
    missing: dict[str, set[str]] = {}
    scanned = 0
    for page in PAGES:
        rel = str(page.relative_to(ROOT))
        if rel in SKIP:
            continue
        text = page.read_text(encoding="utf-8", errors="ignore")
        if RECORD in "\n".join(text.splitlines()[:40]):
            continue
        scanned += 1
        for token in PATH.findall(text):
            if not (ROOT / token).exists():
                missing.setdefault(token, set()).add(rel)
    print(f"pages scanned: {scanned}; missing paths: {len(missing)}")
    for token, pages in sorted(missing.items()):
        print(f"{token}  <- {', '.join(sorted(pages))}")


if __name__ == "__main__":
    main()
