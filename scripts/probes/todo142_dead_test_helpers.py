"""Dead helpers in the test support modules: the census behind TODO142.

TODO139 walked only ``computronium/``. This walks the test support modules —
``conftest.py``, ``_*.py`` helpers — and counts each top-level def/class
name's references outside its own definition, across ``computronium``,
``tests`` and ``scripts``.

A flat text count calls five shapes wrong, so this census reads the AST:

* ``pytest_*`` and ``Test*`` names, and any fixture declaring
  ``autouse=True``. pytest calls those by hook or by marker, not by name: the
  thread pin in ``tests/integration/conftest.py`` is an autouse fixture.
* A helper reached only by a dead helper. ``conforms`` is a one-line
  re-export of ``_conforms``; both are dead, and a flat count sees the
  reference and keeps the private one. The count iterates to a fixpoint.
* A name two modules define. ``SimpleMLP`` is defined in
  ``tests/conftest.py`` and again in ``tests/integration/test_new_domains.py``;
  a flat count credits the first with the second's uses. A Python reference
  counts for a module only when that module imports it, or is the module
  itself.
* A local variable that shadows a fixture. ``seeded`` binds
  ``cuda_available``; a flat count reads the binding as a fixture request.
  Bindings inside a scope that declares them are not references.
* A string that happens to name a fixture. ``cross_domain.py`` lists a task
  id ``"synthetic_classification"``. Only a string a fixture-request call
  reads counts (``getfixturevalue``, ``usefixtures``, ``parametrize``).

The census reads no prose of its own: this docstring names the helpers it
finds, and a census that reads itself keeps every name it writes about alive.

Measured 2026-12-14: 29 dead helpers over 21 support modules at ``57809ef1``;
0 over 19 after the deletion (``logs/todo142_test_helper_census.log``).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parents[2]
SCOPES = ("computronium", "tests", "scripts")
_SUFFIXES = frozenset({".py", ".md", ".toml", ".sh"})
_NAME = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")
_REQUEST_CALLS = frozenset({"getfixturevalue", "usefixtures", "parametrize"})

Kind = Literal["arg", "name", "attr", "request", "text", "shadowed"]
Occurrence = tuple[str, int, Kind]

FIXTURE_REFERENCES = frozenset({"arg", "name", "attr", "request", "text"})
HELPER_REFERENCES = frozenset({"name", "attr", "request", "text"})


def _corpus() -> dict[str, str]:
    """Every file a reference may live in, but not this probe's own prose."""
    own = Path(__file__).resolve().relative_to(ROOT)
    corpus: dict[str, str] = {}
    for top in SCOPES:
        for path in sorted((ROOT / top).rglob("*")):
            if path.is_file() and path.suffix in _SUFFIXES:
                rel = path.relative_to(ROOT)
                if rel != own:
                    corpus[str(rel)] = path.read_text(encoding="utf-8", errors="ignore")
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


def _fixture(node: ast.AST) -> bool:
    """Whether the node is a fixture, which pytest requests by name."""
    return any(
        _targets_fixture(decorator) for decorator in getattr(node, "decorator_list", ())
    )


def _targets_fixture(decorator: ast.expr) -> bool:
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    return (isinstance(target, ast.Name) and target.id == "fixture") or (
        isinstance(target, ast.Attribute) and target.attr == "fixture"
    )


def _autouse(node: ast.AST) -> bool:
    """Whether the node is a fixture pytest runs without a request."""
    return any(
        isinstance(keyword, ast.keyword)
        and keyword.arg == "autouse"
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is True
        for decorator in getattr(node, "decorator_list", ())
        for keyword in ast.walk(decorator)
    )


def _bound(node: ast.stmt | ast.expr) -> set[str]:
    """The names a statement binds in its own scope."""
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return {node.name}
    if isinstance(node, ast.Import | ast.ImportFrom):
        return {alias.asname or alias.name.split(".")[0] for alias in node.names}
    if isinstance(node, ast.Global | ast.Nonlocal):
        return set()
    targets: list[ast.expr] = []
    if isinstance(node, ast.Assign):
        targets = list(node.targets)
    elif isinstance(
        node,
        ast.AnnAssign | ast.AugAssign | ast.For | ast.NamedExpr | ast.comprehension,
    ):
        targets = [node.target]
    else:
        return set()
    names: set[str] = set()
    for target in targets:
        names.update(
            child.id for child in ast.walk(target) if isinstance(child, ast.Name)
        )
    return names


def _shadow_spans(tree: ast.Module) -> list[tuple[str, int, int]]:
    """Per scope that binds a name, the scope's span."""
    spans: list[tuple[str, int, int]] = []
    for scope in ast.walk(tree):
        if not isinstance(scope, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            continue
        bound: set[str] = set()
        if isinstance(scope, ast.FunctionDef | ast.AsyncFunctionDef):
            arguments = scope.args
            bound.update(
                argument.arg
                for argument in ast.walk(arguments)
                if isinstance(argument, ast.arg)
            )
        for statement in scope.body:
            bound.update(_bound(statement))
            if isinstance(statement, ast.stmt) and not isinstance(
                statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
            ):
                for child in ast.walk(statement):
                    bound.update(_bound(child))
        spans.extend((name, scope.lineno, scope.end_lineno) for name in bound)
    return spans


def _requested(node: ast.Call) -> set[str]:
    """The fixture names a fixture-request call names."""
    target = node.func
    name = (
        target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
    )
    if name not in _REQUEST_CALLS or not node.args:
        return set()
    first = node.args[0]
    if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
        return set()
    return {part.strip() for part in first.value.split(",")}


def _occurrences(corpus: dict[str, str]) -> dict[str, list[Occurrence]]:
    """Per name, every place a reference to it could live."""
    found: dict[str, list[Occurrence]] = {}

    def add(name: str, rel: str, line: int, kind: Kind) -> None:
        found.setdefault(name, []).append((rel, line, kind))

    for rel, text in corpus.items():
        if not rel.endswith(".py"):
            for line, content in enumerate(text.splitlines(), start=1):
                for name in set(_NAME.findall(content)):
                    add(name, rel, line, "text")
            continue
        tree = ast.parse(text)
        spans = _shadow_spans(tree)
        for node in ast.walk(tree):
            match node:
                case ast.arg():
                    add(node.arg, rel, node.lineno, "arg")
                case ast.Name(ctx=ast.Load()):
                    shadowed = any(
                        name == node.id and start <= node.lineno <= end
                        for name, start, end in spans
                    )
                    add(node.id, rel, node.lineno, "shadowed" if shadowed else "name")
                case ast.Attribute():
                    add(node.attr, rel, node.lineno, "attr")
                case ast.Call():
                    for name in _requested(node):
                        add(name, rel, node.lineno, "request")
                case _:
                    pass
    return found


def _dotted(rel: str) -> str:
    return rel.removesuffix(".py").replace("/", ".")


def _import_bases(rel: str, node: ast.Import | ast.ImportFrom) -> set[str]:
    """The dotted modules an import statement binds to ``rel``."""
    if isinstance(node, ast.Import):
        return {alias.name for alias in node.names}
    package = _dotted(rel).split(".")[:-1]
    base = list(package[: len(package) - (node.level - 1)]) if node.level else []
    if node.module:
        base.append(node.module)
    dotted = ".".join(base)
    return {dotted, *(f"{dotted}.{alias.name}" for alias in node.names)}


def _importers(corpus: dict[str, str]) -> dict[str, set[str]]:
    """Per dotted module, the Python files that import it."""
    importers: dict[str, set[str]] = {}
    for rel, text in corpus.items():
        if not rel.endswith(".py"):
            continue
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import | ast.ImportFrom):
                for base in _import_bases(rel, node):
                    importers.setdefault(base, set()).add(rel)
    return importers


def _dead_helpers(
    corpus: dict[str, str], nodes: list[tuple[str, ast.AST]]
) -> tuple[list[tuple[str, ast.AST]], list[tuple[str, ast.AST]]]:
    """Split the helpers into dead ones and autouse roots, to a fixpoint."""
    found = _occurrences(corpus)
    importers = _importers(corpus)
    roots = [(rel, node) for rel, node in nodes if _autouse(node)]
    dead: dict[tuple[str, str], tuple[str, ast.AST]] = {}
    dead_lines: set[tuple[str, int]] = set()

    def refs(rel: str, node: ast.AST) -> list[Occurrence]:
        fixture = _fixture(node)
        kinds = FIXTURE_REFERENCES if fixture else HELPER_REFERENCES
        readable: set[str] | None = (
            None if fixture else importers.get(_dotted(rel), set()) | {rel}
        )
        return [
            (path, line, kind)
            for path, line, kind in found.get(node.name, ())
            if kind in kinds
            and (
                readable is None
                or path == rel
                or not path.endswith(".py")
                or path in readable
            )
            and not (path == rel and node.lineno <= line <= node.end_lineno)
            and (path, line) not in dead_lines
        ]

    changed = True
    while changed:
        changed = False
        for rel, node in nodes:
            if _autouse(node) or (rel, node.name) in dead:
                continue
            if not refs(rel, node):
                dead[rel, node.name] = (rel, node)
                dead_lines.update(
                    (rel, line) for line in range(node.lineno, node.end_lineno + 1)
                )
                changed = True

    return [dead[key] for key in sorted(dead)], roots


def main() -> None:
    corpus = _corpus()
    modules = _support_modules()
    nodes = [
        (str(module.relative_to(ROOT)), node)
        for module in modules
        for node in _top_level(module)
    ]
    dead, roots = _dead_helpers(corpus, nodes)
    print(f"support modules: {len(modules)}; dead helpers: {len(dead)}")
    for rel, node in dead:
        kind = "class" if isinstance(node, ast.ClassDef) else "def"
        print(f"{rel}:{node.lineno} {kind} {node.name}")
    print(f"autouse roots: {len(roots)}")
    for rel, node in roots:
        print(f"{rel}:{node.lineno} def {node.name}")


if __name__ == "__main__":
    main()
