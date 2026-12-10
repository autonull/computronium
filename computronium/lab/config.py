"""The lab's declaration: one validated file, no hidden defaults.

A config is an I/O boundary, so it is pydantic. Flags override the file;
the file overrides the model's defaults.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    field_validator,
    model_validator,
)

from computronium.lab.space import SCREEN_SEEDS

__all__ = ["MAX_WORKER_THREADS", "KnobConfig", "LabConfig", "load"]

#: The lab's one worker-thread configuration: four threads per pool, and a
#: run never asks for more (the first repair measured an out-of-memory cell
#: at four workers on a 9.66 GiB device, so the pool's ceiling is the rule).
MAX_WORKER_THREADS: Final = 4


class KnobConfig(BaseModel):
    """One searched hyperparameter's bounded range."""

    lo: float
    hi: float
    log: bool = False


class LabConfig(BaseModel):
    """Everything one lab run declares, before it spends a cell.

    Unknown keys are refused: a declaration the model drops is a run that
    measures something else (measured 2026-12-07: a campaign file's
    ``"tasks"`` was silently ignored and the campaign ran its default list).
    """

    model_config = ConfigDict(extra="forbid")

    task: str = "xor"
    #: The tasks a multi-task command spans; empty means "derive" — the
    #: campaign's default list, or the store's own census for a report.
    tasks: list[str] = Field(default_factory=list)
    metric: str | None = None
    reference: dict[str, Any] = Field(default_factory=dict)
    levels: dict[str, list[str]] = Field(default_factory=dict)
    knobs: dict[str, KnobConfig] = Field(default_factory=dict)
    seed: int = 0
    #: The screen's replicate count; a claim names ``MIN_SEEDS`` (5) itself.
    seeds: PositiveInt = SCREEN_SEEDS
    workers: PositiveInt = 4
    threads: PositiveInt = 1
    epochs: PositiveInt = 1
    fidelity: str = "L0"
    batch_limit: NonNegativeInt = 0
    batch_size: PositiveInt = 32
    param_budget: PositiveInt = 50_000
    trials: PositiveInt = 32
    level_limit: NonNegativeInt = 0
    promotion_epochs: PositiveInt = 3
    timeout_s: float | None = None
    device: str = "auto"
    store: Path = Path("results/lab/lab.sqlite3")
    #: Artifacts follow their store unless the operator names them: a
    #: scratch store wrote its three rows over the shared matrix because
    #: the file came from the report's path (TODO127 I17, measured).
    report: Path | None = None
    pilot: Path | None = None
    registration: Path | None = None
    #: Points on a primitive's own step ladder. Five is one decade per step
    #: across the two decades each way the ladder spans: three points jump two
    #: decades at a time, and muon's only working step (0.1 of a 1e-4..1.0
    #: ladder centred on 0.01) fell between them -- it read 0.169 where the
    #: five-point ladder finds 0.925 (measured 2026-12-07, digits/L1/10 epochs).
    ladder_points: PositiveInt = 5
    campaign_tasks: PositiveInt = 3
    campaign_cells: PositiveInt = 60
    #: The campaign's budget in hours; none is one in-process pass.
    hours: float | None = None

    @field_validator("tasks", mode="before")
    @classmethod
    def _split_tasks(cls, value: object) -> object:
        """Accept ``"a,b,c"`` as well as a list: the flag and the file agree."""
        if isinstance(value, str):
            return [name.strip() for name in value.split(",") if name.strip()]
        return value

    @model_validator(mode="after")
    def _one_task_source(self) -> LabConfig:
        """A named ``task`` must be one of ``tasks``: two sources cannot disagree.

        ``task`` is the single-task subject (star, ladder, probe, claim,
        search); ``tasks`` is the multi-task list (campaign, patterns). A file
        that names both and disagrees would run one and report the other, so
        the disagreement is refused here instead of measured. An omitted
        ``task`` is not a second opinion: it follows the first subject.
        """
        if not self.tasks:
            return self
        if "task" not in self.model_fields_set:
            object.__setattr__(self, "task", self.tasks[0])
        elif self.task not in self.tasks:
            msg = (
                f"task {self.task!r} is not in tasks {self.tasks}; a multi-task "
                "run names its subjects once"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _at_most_four_threads(self) -> LabConfig:
        """A run's threads are its workers times its threads, capped at four."""
        if self.workers * self.threads > MAX_WORKER_THREADS:
            msg = (
                f"{self.workers} workers x {self.threads} threads exceeds the "
                f"{MAX_WORKER_THREADS}-thread cap; the lab uses at most "
                f"{MAX_WORKER_THREADS} worker threads"
            )
            raise ValueError(msg)
        return self

    @property
    def report_path(self) -> Path:
        """The report's file: the operator's, else beside the store."""
        return self.report or self.store.with_name("report.md")

    @property
    def pilot_path(self) -> Path:
        """The pilot's file: the operator's, else beside the store."""
        return self.pilot or self.store.with_name("pilot.json")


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
