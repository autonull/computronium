"""Nothing in measure, core or validation imports the lab.

Measure imports the existing legality, task registry and kernel code;
the lab is deleted in round 6 and nothing may reach for it meanwhile.
"""

from __future__ import annotations

import ast
from pathlib import Path

_ROOTS = ("computronium/measure", "computronium/validation", "computronium/core")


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
