"""The optional package a task family owns, loaded where that family runs.

A cell imports every domain module to compose its task, so a module-level import
of a family's optional dependency is paid by every cell, whatever family it
runs: an RL package in a vision cell's process is dead weight, and the API it
reaches at import time was never the cell's. The table is the one declaration
of which extra installs a package, and :func:`require` is the one accessor a
family uses, with the extra named in the error a missing install raises.
"""

from __future__ import annotations

import importlib
from types import MappingProxyType, ModuleType
from typing import Final

__all__ = ["FAMILY_DEPENDENCIES", "require"]

#: The optional package, and the extra that installs it. A package that is a
#: hard dependency has no row: the cell path may import it at module level.
FAMILY_DEPENDENCIES: Final[MappingProxyType[str, str]] = MappingProxyType({
    "gymnasium": "rl",
    "torch_geometric": "graphs",
    "torchvision": "vision",
    "transformers": "lm",
    "datasets": "lm",
    "snntorch": "spiking",
})


def require(module: str) -> ModuleType:
    """Import a family's optional module, or name the extra that installs it.

    Args:
        module: A dotted module path whose top package is declared in
            :data:`FAMILY_DEPENDENCIES`.

    Returns:
        The imported module.

    Raises:
        KeyError: The top package is not a declared family dependency.
        ImportError: The package is not installed; the message names its extra.
    """
    package = module.partition(".")[0]
    extra = FAMILY_DEPENDENCIES.get(package)
    if extra is None:
        msg = f"{package} is not a declared family dependency"
        raise KeyError(msg)
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        msg = (
            f"{module} is the {extra} family's dependency: "
            f"install it with `uv sync --extra {extra}`"
        )
        raise ImportError(msg) from exc
