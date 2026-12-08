"""The lab: one small experiment system over the six-axis space.

The public surface is deliberately five things: a box, a cell, a pool, a
store and a report. The schema, the trainer and the task registry are the
repository's existing assets; this package only schedules and records them.
"""

from __future__ import annotations

from computronium.lab import health, pilot, record, registration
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
    "health",
    "margin_for",
    "paired_contrast",
    "pilot",
    "record",
    "registration",
    "run_cell",
    "seed_plan",
    "star",
]
