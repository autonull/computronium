"""Nothing in the tree imports the lab: the lab is deleted (TODO135 round 6).

The ban covers ``computronium/``, ``tests/`` and ``scripts/reports/``;
historical probe scripts under ``scripts/probes/`` are exempt by design.
"""

from __future__ import annotations

import ast
from pathlib import Path

_ROOTS = ("computronium", "tests", "scripts/reports")


def _lab_imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(
                alias.name
                for alias in node.names
                if alias.name.startswith("computronium.lab")
            )
        elif (
            isinstance(node, ast.ImportFrom)
            and node.module is not None
            and node.module.startswith("computronium.lab")
        ):
            found.append(node.module)
    return found


def test_no_lab_imports() -> None:
    offenders: dict[str, list[str]] = {}
    for root in _ROOTS:
        for path in sorted(Path(root).rglob("*.py")):
            imported = _lab_imports(path)
            if imported:
                offenders[str(path)] = imported
    assert offenders == {}
