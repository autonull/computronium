"""The lab's declaration: one validated file, no hidden defaults.

A config is an I/O boundary, so it is pydantic. Flags override the file;
the file overrides the model's defaults.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, NonNegativeInt, PositiveInt

__all__ = ["KnobConfig", "LabConfig", "load"]


class KnobConfig(BaseModel):
    """One searched hyperparameter's bounded range."""

    lo: float
    hi: float
    log: bool = False


class LabConfig(BaseModel):
    """Everything one lab run declares, before it spends a cell."""

    task: str = "xor"
    metric: str | None = None
    reference: dict[str, Any] = Field(default_factory=dict)
    levels: dict[str, list[str]] = Field(default_factory=dict)
    knobs: dict[str, KnobConfig] = Field(default_factory=dict)
    seed: int = 0
    seeds: PositiveInt = 3
    workers: PositiveInt = 3
    threads: PositiveInt = 1
    epochs: PositiveInt = 1
    fidelity: str = "L0"
    batch_limit: NonNegativeInt = 0
    batch_size: PositiveInt = 32
    param_budget: PositiveInt = 50_000
    trials: PositiveInt = 32
    level_limit: NonNegativeInt = 0
    promote: NonNegativeInt = 4
    promotion_epochs: PositiveInt = 3
    timeout_s: float | None = None
    device: str = "auto"
    store: Path = Path("results/lab/lab.sqlite3")
    report: Path = Path("results/lab/report.md")
    pilot: Path = Path("results/lab/pilot.json")
    registration: Path | None = None
    ladder_points: PositiveInt = 3
    campaign_tasks: PositiveInt = 3
    campaign_cells: PositiveInt = 60


def load(path: Path) -> LabConfig:
    """Read a JSON or YAML declaration."""
    text = path.read_text(encoding="utf-8")
    data = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        msg = f"{path}: a lab config must be a mapping, got {type(data).__name__}"
        raise TypeError(msg)
    return LabConfig.model_validate(data)
