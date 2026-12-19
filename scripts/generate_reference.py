"""Generate ``docs/reference/primitives.md`` from the primitive registry.

The table joins the registry's own columns (axis, public symbol, config
factory, kernel status and generated page) with the capability inventory's
legal-task count, so the reference and ``comp capabilities`` cannot disagree
about which tasks a primitive serves.

    uv run python scripts/generate_reference.py
    uv run python scripts/generate_reference.py --check
    uv run python scripts/generate_reference.py --results results/exp
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from computronium.measure.capabilities import capabilities, render_reference

DEFAULT_OUTPUT = Path("docs/reference/primitives.md")
DEFAULT_RESULTS = Path("results/exp")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument(
        "--check",
        action="store_true",
        help="report a stale or missing table instead of writing it",
    )
    args = parser.parse_args()

    content = render_reference(capabilities(args.results))
    if args.check:
        current = (
            args.output.read_text(encoding="utf-8") if args.output.is_file() else ""
        )
        if current != content:
            print(f"stale: {args.output}")
            return 1
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(content, encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
