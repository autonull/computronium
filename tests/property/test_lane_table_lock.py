"""The family test declaration is one table (TODO121 R4).

The base lane used to declare a family import at each test module's top:
eighteen files repeated ``pytest.importorskip`` for a package the base lane
does not install. A renamed file and a table were two sources; the table is
now the one declaration (``configs/family_tests.toml``), and the collection
hook in ``tests/conftest.py`` skips by name.
"""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

import pytest

from computronium._dependencies import FAMILY_DEPENDENCIES

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / "configs" / "family_tests.toml"
TESTS = ROOT / "tests"


def _rows() -> dict[str, tuple[str, ...]]:
    data = tomllib.loads(TABLE.read_text(encoding="utf-8"))
    return {name: tuple(deps) for name, deps in data.get("family", {}).items()}


def test_every_row_names_a_test_file_and_a_family_package() -> None:
    """A row for a file that is gone is a skip that never fires."""
    rows = _rows()
    assert rows
    missing = sorted(name for name in rows if not (ROOT / name).is_file())
    assert not missing, f"family rows without a file: {missing}"
    unknown = sorted(
        {package for deps in rows.values() for package in deps}
        - set(FAMILY_DEPENDENCIES)
    )
    assert not unknown, f"rows name a non-family package: {unknown}"


def test_no_test_declares_a_family_import_at_module_scope() -> None:
    """The table is the one skip declaration; a per-file import is a second."""
    offenders: list[str] = []
    for path in sorted(TESTS.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.Expr):
                continue
            call = node.value
            if not isinstance(call, ast.Call):
                continue
            func = call.func
            if not (
                isinstance(func, ast.Attribute)
                and func.attr == "importorskip"
                and isinstance(func.value, ast.Name)
                and func.value.id == "pytest"
            ):
                continue
            if call.args and isinstance(call.args[0], ast.Constant):
                package = str(call.args[0].value)
                if package in FAMILY_DEPENDENCIES:
                    offenders.append(f"{path.relative_to(ROOT)}: {package}")
    assert not offenders, f"family importorskip calls: {offenders}"


def test_the_hook_reads_the_table() -> None:
    """A table no hook reads is a declaration nothing enforces."""
    conftest = (TESTS / "conftest.py").read_text(encoding="utf-8")
    assert "family_tests.toml" in conftest
    assert "pytest_collection_modifyitems" in conftest


@pytest.mark.parametrize("row", sorted(_rows()))
def test_the_row_reads_an_installable_package(row: str) -> None:
    """Every declared package is a distribution the env can install."""
    packages = _rows()[row]
    assert packages
    assert all(package in FAMILY_DEPENDENCIES for package in packages)
