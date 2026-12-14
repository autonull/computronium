"""Dead private top-level defs: the census behind TODO139.

An AST walk over ``computronium/**/*.py`` counts each ``_``-prefixed
top-level def/class name's literal occurrences across ``computronium``,
``tests``, ``scripts``, ``docs`` and ``configs``. One occurrence means the
definition itself is the name's only mention. A test or probe reference is a
caller and is reported in its own column, not as dead.

Measured 2026-12-14 at ``5df2c82f``: 10 zero-ref private top-level defs;
three more have test or probe callers. Re-run::

    uv run python scripts/probes/todo139_dead_privates_diag.py
"""

from __future__ import annotations

import ast
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "computronium"
SCOPES = ("computronium", "tests", "scripts", "docs", "configs")
SUFFIXES = frozenset({".py", ".md", ".toml", ".sh"})
# Archives and pilot logs are records of past plans, not callers.
HISTORICAL = ("docs/archive/", "docs/pilot/")
_WORD = re.compile(r"\b_[A-Za-z0-9_]*[A-Za-z0-9]\b")


def _corpus() -> dict[str, str]:
    corpus: dict[str, str] = {}
    for top in SCOPES:
        for path in sorted((ROOT / top).rglob("*")):
            rel = str(path.relative_to(ROOT))
            if rel.startswith(HISTORICAL):
                continue
            if path.is_file() and path.suffix in SUFFIXES:
                corpus[rel] = path.read_text(encoding="utf-8", errors="ignore")
    return corpus


def _counts(corpus: dict[str, str]) -> tuple[Counter[str], Counter[str]]:
    total: Counter[str] = Counter()
    tests_probes: Counter[str] = Counter()
    for path, text in corpus.items():
        total.update(_WORD.findall(text))
        if path.startswith(("tests/", "scripts/probes/")):
            tests_probes.update(_WORD.findall(text))
    return total, tests_probes


def _top_level_defs() -> list[tuple[str, str, int, str]]:
    rows: list[tuple[str, str, int, str]] = []
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(
                node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
            ):
                continue
            name = node.name
            if not name.startswith("_") or name.startswith("__"):
                continue
            kind = "class" if isinstance(node, ast.ClassDef) else "def"
            rows.append((str(path.relative_to(ROOT)), name, node.lineno, kind))
    return rows


def _self_mentions(site: str, name: str) -> int:
    """Occurrences of the name inside its own definition's span."""
    text = (ROOT / site).read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in tree.body:
        if getattr(node, "name", None) != name:
            continue
        lines = text.splitlines()
        span = "\n".join(lines[node.lineno - 1 : node.end_lineno])
        return len(re.findall(rf"\b{re.escape(name)}\b", span))
    return 0


def main() -> None:
    corpus = _corpus()
    total, tests_probes = _counts(corpus)
    rows = _top_level_defs()
    print(f"private top-level defs: {len(rows)}")
    dead = [
        (site, line, kind, name, tests_probes[name])
        for site, name, line, kind in rows
        if total[name] - _self_mentions(site, name) == 0
    ]
    print(f"zero-ref defs: {len(dead)}")
    for site, line, kind, name, callers in dead:
        print(f"{site}:{line} {kind} {name}  test-probe refs={callers}")


if __name__ == "__main__":
    main()
