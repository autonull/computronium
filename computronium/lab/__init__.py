"""The lab: one small experiment system over the six-axis space.

The public surface is deliberately five things: a box, a cell, a pool, a
store and a report. The schema, the trainer and the task registry are the
repository's existing assets; this package only schedules and records them.

Imports are lazy (TODO128 R8): ``comp`` parses its arguments before it
imports the command's world, so importing this package — and with it
``computronium.lab.cli`` — must not pull the cell, pool, store or report
machinery into every invocation.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from computronium.lab import fix, health, pilot, record, registration, sec
    from computronium.lab.cell import CellResult, CellSpec, run_cell
    from computronium.lab.pool import Pool
    from computronium.lab.space import AXES, Box, seed_plan, star
    from computronium.lab.stats import Contrast, margin_for, paired_contrast
    from computronium.lab.store import Store

__all__ = [
    "AXES",
    "Box",
    "CellResult",
    "CellSpec",
    "Contrast",
    "Pool",
    "Store",
    "fix",
    "health",
    "margin_for",
    "paired_contrast",
    "pilot",
    "record",
    "registration",
    "run_cell",
    "sec",
    "seed_plan",
    "star",
]

_SYMBOL_TO_MODULE: dict[str, str] = {  # ruff: ignore[non-empty-init-module] - lazy PEP 562 map
    "AXES": "computronium.lab.space",
    "Box": "computronium.lab.space",
    "seed_plan": "computronium.lab.space",
    "star": "computronium.lab.space",
    "CellResult": "computronium.lab.cell",
    "CellSpec": "computronium.lab.cell",
    "run_cell": "computronium.lab.cell",
    "Pool": "computronium.lab.pool",
    "Contrast": "computronium.lab.stats",
    "margin_for": "computronium.lab.stats",
    "paired_contrast": "computronium.lab.stats",
    "Store": "computronium.lab.store",
}

_SUBMODULES = frozenset({  # ruff: ignore[non-empty-init-module] - lazy PEP 562 map
    "fix",
    "health",
    "pilot",
    "record",
    "registration",
    "sec",
})


def __getattr__(name: str) -> Any:
    if name in _SUBMODULES:
        module = __import__(f"computronium.lab.{name}", fromlist=[name])
        globals()[name] = module
        return module
    module_name = _SYMBOL_TO_MODULE.get(name)
    if module_name is None:
        raise AttributeError(f"module 'computronium.lab' has no attribute '{name}'")
    module = __import__(module_name, fromlist=[name])
    value = getattr(module, name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return __all__
