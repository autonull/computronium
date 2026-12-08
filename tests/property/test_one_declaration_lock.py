"""Lock I2: one declaration per knob — one range, one union, no name split.

Measured 2026-12-08: the lab keeps a declared ladder per axis in
``hyperparameters()``, and a second range, a per-primitive split or a second
union is a second source that drifts from it. ``acceleration/coordinate``
unioned ``hyperparameters()`` beside the schema, and the update axis's split
on a primitive name could never fire — harvest passes the axis name, so every
rule was declared one range and five rules read their working point outside it
(TODO127 D18). The scans fail on the next one.
"""

from __future__ import annotations

import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[2] / "computronium"

#: The one function that reads every axis's declaration: the schema's harvest.
UNION_SITE = ("experiment/schema/harvest.py", "harvest_schema")

#: A knob's declared range is this dict shape, inside ``hyperparameters()``.
RANGE_KEY = "domain"


def _trees() -> list[tuple[Path, ast.Module]]:
    return [
        (path, ast.parse(path.read_text(encoding="utf-8")))
        for path in sorted(PACKAGE.rglob("*.py"))
    ]


def _scope(tree: ast.Module) -> list[tuple[str, ast.AST]]:
    """Every function and module body with the name it declares, innermost last."""
    out: list[tuple[str, ast.AST]] = []

    class _Scopes(ast.NodeVisitor):
        def __init__(self) -> None:
            self.names: list[str] = []

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self._enter(node)

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self._enter(node)

        def _enter(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            self.names.append(node.name)
            self.generic_visit(node)
            self.names.pop()

        def generic_visit(self, node: ast.AST) -> None:
            out.append((self.names[-1] if self.names else "", node))
            super().generic_visit(node)

    _Scopes().visit(tree)
    return out


def _ranges() -> list[str]:
    """A numeric range declared outside ``hyperparameters()``."""
    found: list[str] = []
    for path, tree in _trees():
        for scope, node in _scope(tree):
            if scope == "hyperparameters" or not isinstance(node, ast.Dict):
                continue
            for key, value in zip(node.keys, node.values, strict=True):
                if (
                    isinstance(key, ast.Constant)
                    and key.value == RANGE_KEY
                    and isinstance(value, ast.Tuple | ast.List)
                ):
                    found.append(f"{path.relative_to(PACKAGE.parent)}:{node.lineno}")
    return found


def _splits() -> list[str]:
    """A knob range split on a primitive name, inside ``hyperparameters()``."""
    found: list[str] = []
    for path, tree in _trees():
        for scope, node in _scope(tree):
            if scope != "hyperparameters" or not isinstance(node, ast.If):
                continue
            for inner in ast.walk(node.test):
                if not isinstance(inner, ast.Compare):
                    continue
                for comparator in inner.comparators:
                    if isinstance(comparator, ast.Set | ast.Tuple | ast.List) and all(
                        isinstance(element, ast.Constant)
                        and isinstance(element.value, str)
                        for element in comparator.elts
                    ):
                        found.append(
                            f"{path.relative_to(PACKAGE.parent)}:{inner.lineno}"
                        )
    return found


def _unions() -> list[str]:
    """A function that unions ``hyperparameters()`` outside the schema."""
    found: list[str] = []
    for path, tree in _trees():
        relative = str(path.relative_to(PACKAGE))
        for scope, node in _scope(tree):
            if not isinstance(node, ast.Call):
                continue
            callee = node.func
            if not (
                isinstance(callee, ast.Attribute) and callee.attr == "hyperparameters"
            ):
                continue
            if (relative, scope) != UNION_SITE:
                found.append(f"{path.relative_to(PACKAGE.parent)}:{node.lineno}")
    return found


def test_a_range_is_declared_only_by_hyperparameters() -> None:
    ranges = _ranges()

    assert not ranges, "a second table of ranges:\n" + "\n".join(ranges)


def test_no_split_on_a_name_harvest_does_not_pass() -> None:
    splits = _splits()

    assert not splits, "a split that cannot fire:\n" + "\n".join(splits)


def test_one_function_unions_the_declarations() -> None:
    unions = _unions()

    assert not unions, "a second union of the declarations:\n" + "\n".join(unions)
