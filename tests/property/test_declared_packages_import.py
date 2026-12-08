"""A1 — every declared workspace package must import.

A dependency that cannot import is not a lab; it is dead weight with a
manifest entry (measured 2026-12-07: ``computronium-lab`` was a declared
dependency and all seven of its modules failed at the archived import
``computronium.experiment.execution.evaluate``). The old boundary lock
parsed ASTs and passed while the package was unimportable, so this one
imports every module the workspace declares.
"""

from __future__ import annotations

import importlib
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _members() -> list[Path]:
    """The workspace packages, read from the one source that declares them."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = (
        data.get("tool", {}).get("uv", {}).get("workspace", {}).get("members", [])
    )
    members: list[Path] = []
    for pattern in patterns:
        members.extend(sorted(path for path in ROOT.glob(pattern) if path.is_dir()))
    return members


def _modules(member: Path) -> list[str]:
    """Each package's importable top-level modules, from its ``src`` layout."""
    return sorted(
        source.name
        for source in (member / "src").glob("*")
        if source.is_dir() and (source / "__init__.py").is_file()
    )


def test_every_declared_package_imports() -> None:
    members = _members()
    assert members, "the workspace declares no package; the lock measured nothing"
    broken: list[str] = []
    for member in members:
        modules = _modules(member)
        assert modules, f"{member.name} declares no src module"
        for module in modules:
            try:
                importlib.import_module(module)
            except Exception as exc:  # ruff: ignore[blind-except] - the lock lists every failure
                broken.append(f"{member.name}/{module}: {type(exc).__name__}: {exc}")
    assert not broken, "declared packages do not import:\n" + "\n".join(broken)
