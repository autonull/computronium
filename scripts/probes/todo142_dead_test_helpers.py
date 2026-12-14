"""Dead helpers in the test support modules: the census behind TODO142.

TODO139 walked only ``computronium/``. This walks the test support modules —
``conftest.py``, ``_*.py`` helpers — and counts each top-level def/class
name's references outside its own definition, across ``computronium``,
``tests`` and ``scripts``. ``pytest_*`` hook names are skipped: pytest calls
them by name, not by a reference.

Measured 2026-12-14 at ``57809ef1``: 8 dead helpers.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCOPES = ("computronium", "tests", "scripts")
_SUFFIXES = frozenset({".py", ".md", ".toml", ".sh"})


def _corpus() -> dict[str, str]:
    corpus: dict[str, str] = {}
    for top in SCOPES:
        for path in sorted((ROOT / top).rglob("*")):
            if path.is_file() and path.suffix in _SUFFIXES:
                corpus[str(path.relative_to(ROOT))] = path.read_text(
                    encoding="utf-8", errors="ignore"
                )
    return corpus


def _support_modules() -> list[Path]:
    modules: list[Path] = []
    for path in sorted((ROOT / "tests").rglob("*.py")):
        if path.name == "conftest.py" or path.name.startswith("_"):
            modules.append(path)
    return modules


def _top_level(module: Path) -> list[ast.AST]:
    tree = ast.parse(module.read_text(encoding="utf-8"))
    return [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
        and not node.name.startswith(("__", "pytest_", "Test"))
    ]


def _outside_span(text: str, name: str, start: int, end: int) -> int:
    lines = text.splitlines()
    outside = "\n".join(lines[: start - 1] + lines[end:])
    return len(re.findall(rf"\b{re.escape(name)}\b", outside))


def main() -> None:
    corpus = _corpus()
    rows: list[tuple[str, int, str, str]] = []
    for module in _support_modules():
        rel = str(module.relative_to(ROOT))
        text = corpus[rel]
        for node in _top_level(module):
            name = node.name
            refs = _outside_span(text, name, node.lineno, node.end_lineno)
            refs += sum(
                len(re.findall(rf"\b{re.escape(name)}\b", other))
                for path, other in corpus.items()
                if path != rel
            )
            if refs == 0:
                kind = "class" if isinstance(node, ast.ClassDef) else "def"
                rows.append((rel, node.lineno, kind, name))
    print(f"support modules: {len(_support_modules())}; dead helpers: {len(rows)}")
    for rel, line, kind, name in rows:
        print(f"{rel}:{line} {kind} {name}")


if __name__ == "__main__":
    main()
