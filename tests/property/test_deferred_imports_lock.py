"""A deferred import must resolve: a dead one fails only on the path that uses it.

Module-level imports already fail at import time, which the declared-packages
lock catches. A ``from computronium.X import Y`` inside a function or a
``TYPE_CHECKING`` guard fails only when that path runs, so it rots silently:
measured 2026-12-07, 74 such references pointed at modules archived with the
SEC loop (TODO124), and pyright did not see them because the target module
imports fine -- only the name is gone.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "computronium"


class _Deferred(ast.NodeVisitor):
    """Collect ``from computronium...`` imports that are not at module scope."""

    def __init__(self) -> None:
        self.depth = 0
        self.found: list[tuple[int, str, list[str]]] = []

    @staticmethod
    def _is_type_checking(test: ast.AST) -> bool:
        return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
            isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
        )

    def visit_If(self, node: ast.If) -> None:
        if self._is_type_checking(node.test):
            self.depth += 1
            for statement in node.body:
                self.visit(statement)
            self.depth -= 1
            for statement in node.orelse:
                self.visit(statement)
            return
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.depth += 1
        self.generic_visit(node)
        self.depth -= 1

    visit_AsyncFunctionDef = visit_FunctionDef  # ruff: ignore[mixed-case-variable-in-class-scope] - the ast API's name

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.depth += 1
        self.generic_visit(node)
        self.depth -= 1

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if self.depth and node.module:
            self.found.append((
                node.lineno,
                node.module,
                [alias.name for alias in node.names],
            ))


def _is_submodule(module: str, name: str) -> bool:
    """Whether ``name`` is a module of ``module`` rather than an attribute.

    ``from pkg import submodule`` is a valid deferred import even though the
    package has no attribute of that name until it is imported.
    """
    try:
        importlib.import_module(f"{module}.{name}")
    except Exception:  # ruff: ignore[blind-except] - not a submodule either
        return False
    return True


def _dead_references() -> list[str]:
    dead: list[str] = []
    for path in sorted(PACKAGE.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError, UnicodeDecodeError:
            continue
        collector = _Deferred()
        collector.visit(tree)
        for lineno, module, names in collector.found:
            if not module.startswith("computronium"):
                continue
            try:
                target = importlib.import_module(module)
            except Exception as exc:  # ruff: ignore[blind-except] - the lock lists every failure
                dead.append(f"{path.relative_to(ROOT)}:{lineno} {module}: {exc}")
                continue
            for name in names:
                if name == "*":
                    continue
                try:
                    present = hasattr(target, name)
                except Exception as exc:  # ruff: ignore[blind-except] - a lazy __getattr__ that raises
                    dead.append(
                        f"{path.relative_to(ROOT)}:{lineno} {module}.{name}: {exc}"
                    )
                    continue
                if not present and not _is_submodule(module, name):
                    dead.append(
                        f"{path.relative_to(ROOT)}:{lineno} {module}.{name}: missing"
                    )
    return dead


@pytest.mark.timeout(300)
def test_every_deferred_import_resolves() -> None:
    dead = _dead_references()

    assert not dead, "dead deferred imports:\n" + "\n".join(dead)
