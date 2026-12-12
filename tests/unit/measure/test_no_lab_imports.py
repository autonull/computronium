"""Nothing in the tree imports the lab or duckdb: both are deleted.

The lab ban (TODO135 round 6) covers ``computronium/``, ``tests/``,
``scripts/reports/`` and — since the nine lab-importing historical
probes were deleted on 2026-12-12 — ``scripts/probes/`` as well. The
duckdb ban (the evidence store's retirement) covers ``computronium/``
and ``tests/``; measure's SQLite ExperimentBatch files are the one
persistence system.
"""

from __future__ import annotations

import ast
from pathlib import Path


def _banned_imports(path: Path, prefixes: tuple[str, ...]) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(
                alias.name for alias in node.names if alias.name.startswith(prefixes)
            )
        elif (
            isinstance(node, ast.ImportFrom)
            and node.module is not None
            and node.module.startswith(prefixes)
        ):
            found.append(node.module)
    return found


def _offenders(
    roots: tuple[str, ...], prefixes: tuple[str, ...]
) -> dict[str, list[str]]:
    offenders: dict[str, list[str]] = {}
    for root in roots:
        for path in sorted(Path(root).rglob("*.py")):
            imported = _banned_imports(path, prefixes)
            if imported:
                offenders[str(path)] = imported
    return offenders


def test_no_lab_imports() -> None:
    assert (
        _offenders(
            ("computronium", "tests", "scripts/reports", "scripts/probes"),
            ("computronium.lab",),
        )
        == {}
    )


def test_no_duckdb_imports() -> None:
    assert _offenders(("computronium", "tests"), ("duckdb",)) == {}
