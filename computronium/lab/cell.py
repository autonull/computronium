"""One cell: what to train, what it measured, and how it died.

A cell is a value, not a process. :func:`run_cell` is the only body that
touches the trainer; the pool runs it in a worker, so a cell cannot take the
report down with it. Every row carries its box, its ruler and a heartbeat —
including a row that fails.
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from computronium.lab.space import Box

type Status = Literal["ok", "error", "timeout", "crash"]
#: The heartbeat interval: a long cell writes one line while it runs.
HEARTBEAT_S = 15.0


@dataclass(frozen=True, slots=True)
class CellSpec:
    """One cell's declaration: its box, task, seed and budget."""

    box: Box
    task: str
    seed: int
    epochs: int = 1
    fidelity: str = "L0"
    batch_limit: int = 0
    batch_size: int = 32
    param_budget: int = 50_000
    device: str = "auto"
    deterministic: bool = False
    timeout_s: float = 600.0
    threads: int = 1
    gpu_fraction: float | None = None
    heartbeat_path: str | None = None
    n_seeds: int = 1

    def key(self) -> str:
        """The measurement's identity: the same declaration is the same row."""
        payload = {
            "box": self.box.key(),
            "task": self.task,
            "seed": self.seed,
            "epochs": self.epochs,
            "fidelity": self.fidelity,
            "batch_limit": self.batch_limit,
            "batch_size": self.batch_size,
            "param_budget": self.param_budget,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()[:20]

    def to_dict(self) -> dict[str, object]:
        return {
            "box": self.box.to_dict(),
            "task": self.task,
            "seed": self.seed,
            "epochs": self.epochs,
            "fidelity": self.fidelity,
            "batch_limit": self.batch_limit,
            "batch_size": self.batch_size,
            "param_budget": self.param_budget,
            "device": self.device,
            "deterministic": self.deterministic,
            "timeout_s": self.timeout_s,
            "threads": self.threads,
            "gpu_fraction": self.gpu_fraction,
            "heartbeat_path": self.heartbeat_path,
            "n_seeds": self.n_seeds,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> CellSpec:
        from computronium.lab.space import Box

        box = data.get("box") or {}
        if not isinstance(box, Mapping):
            msg = f"cell box must be a mapping, got {type(box).__name__}"
            raise TypeError(msg)
        return cls(
            box=Box.from_dict(box),
            task=str(data["task"]),
            seed=int(data["seed"]),  # type: ignore[arg-type]
            epochs=int(data.get("epochs", 1)),  # type: ignore[arg-type]
            fidelity=str(data.get("fidelity", "L0")),
            batch_limit=int(data.get("batch_limit", 0)),  # type: ignore[arg-type]
            batch_size=int(data.get("batch_size", 32)),  # type: ignore[arg-type]
            param_budget=int(data.get("param_budget", 50_000)),  # type: ignore[arg-type]
            device=str(data.get("device", "auto")),
            deterministic=bool(data.get("deterministic", False)),
            timeout_s=float(data.get("timeout_s", 600.0)),  # type: ignore[arg-type]
            threads=int(data.get("threads", 1)),  # type: ignore[arg-type]
            gpu_fraction=(
                None
                if data.get("gpu_fraction") is None
                else float(data["gpu_fraction"])  # type: ignore[arg-type]
            ),
            heartbeat_path=(
                None
                if data.get("heartbeat_path") is None
                else str(data["heartbeat_path"])
            ),
            n_seeds=int(data.get("n_seeds", 1)),  # type: ignore[arg-type]
        )


@dataclass(frozen=True, slots=True)
class CellResult:
    """One cell's outcome: its measurement, its ruler and its death."""

    spec: CellSpec
    status: Status
    metrics: Mapping[str, float] = field(default_factory=dict)
    param_count: int = 0
    walltime_s: float = 0.0
    epochs: int = 0
    error: str | None = None
    #: The evaluator's taxonomy code: ``illegal`` when the box cannot compose.
    cause: str | None = None
    exit_code: int | None = None
    ruler: str = ""
    direction: str = "maximize"
    bar: float | None = None
    nonfinite: tuple[str, ...] = ()
    curve: tuple[dict[str, float], ...] = ()
    heartbeat_age_s: float | None = None
    created: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def score(self, metric: str) -> float | None:
        """The named metric when the cell ran, else ``None``."""
        return self.metrics.get(metric) if self.status == "ok" else None

    def clears(self) -> bool:
        """Whether the cell clears its own bar: its ruler, direction and bar.

        A below-bar row at its own bar is the same defect, not a fix
        (measured 2026-12-09: V4's three "green retests" were two at the bar).
        """
        if self.status != "ok" or self.bar is None or self.ruler is None:
            return False
        value = self.score(self.ruler)
        if value is None:
            return False
        return value > self.bar if self.direction == "maximize" else value < self.bar

    def to_dict(self) -> dict[str, object]:
        return {
            "spec": self.spec.to_dict(),
            "status": self.status,
            "metrics": dict(self.metrics),
            "param_count": self.param_count,
            "walltime_s": self.walltime_s,
            "epochs": self.epochs,
            "error": self.error,
            "cause": self.cause,
            "exit_code": self.exit_code,
            "ruler": self.ruler,
            "direction": self.direction,
            "bar": self.bar,
            "nonfinite": list(self.nonfinite),
            "curve": [dict(step) for step in self.curve],
            "heartbeat_age_s": self.heartbeat_age_s,
            "created": self.created,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> CellResult:
        spec = data.get("spec") or {}
        metrics = data.get("metrics") or {}
        if not isinstance(spec, Mapping) or not isinstance(metrics, Mapping):
            msg = "a cell result needs a spec mapping and a metrics mapping"
            raise TypeError(msg)
        status = str(data.get("status", "error"))
        if status not in {"ok", "error", "timeout", "crash"}:
            msg = f"unknown cell status {status!r}"
            raise ValueError(msg)
        curve = data.get("curve") or ()
        return cls(
            spec=CellSpec.from_dict(spec),
            status=status,  # type: ignore[arg-type]
            metrics={str(k): float(v) for k, v in metrics.items()},  # type: ignore[arg-type]
            param_count=int(data.get("param_count", 0)),  # type: ignore[arg-type]
            walltime_s=float(data.get("walltime_s", 0.0)),  # type: ignore[arg-type]
            epochs=int(data.get("epochs", 0)),  # type: ignore[arg-type]
            error=None if data.get("error") is None else str(data["error"]),
            cause=None if data.get("cause") is None else str(data["cause"]),
            exit_code=(
                None if data.get("exit_code") is None else int(data["exit_code"])  # type: ignore[arg-type]
            ),
            ruler=str(data.get("ruler", "")),
            direction=str(data.get("direction", "maximize")),
            bar=None if data.get("bar") is None else float(data["bar"]),  # type: ignore[arg-type]
            nonfinite=tuple(str(name) for name in data.get("nonfinite") or ()),  # type: ignore[union-attr]
            curve=tuple(dict(step) for step in curve),  # type: ignore[arg-type]
            heartbeat_age_s=(
                None
                if data.get("heartbeat_age_s") is None
                else float(data["heartbeat_age_s"])  # type: ignore[arg-type]
            ),
            created=str(data.get("created") or datetime.now(UTC).isoformat()),
        )


def _coordinate(spec: CellSpec):
    from computronium.experiment.schema.coordinate import Coordinate

    return Coordinate(**spec.box.structural(), params=spec.box.params_dict())


def _schedule(spec: CellSpec):
    from computronium.experiment.schema.coordinate import Schedule

    return Schedule(
        fidelity=spec.fidelity,
        seed=spec.seed,
        n_seeds=spec.n_seeds,
        epochs=spec.epochs,
        batch_limit=spec.batch_limit,
        budget_id=f"{spec.fidelity}_lab",
        task_id=spec.task,
        batch_size=spec.batch_size,
        param_budget=spec.param_budget,
        device=spec.device,
        deterministic=spec.deterministic,
    )


def _ruler(task: str) -> tuple[str, str, float | None]:
    """The task's primary metric, its direction and its bar."""
    from computronium.experiment.registry.task_registry import (
        get_task_registry,
        primary_pass_bar,
    )

    bar = primary_pass_bar(get_task_registry().get(task))
    if bar is None:
        return "", "maximize", None
    return bar.metric_key, bar.direction, bar.value


def _start_heartbeat(path: str | None) -> threading.Event | None:
    """Write a heartbeat while the cell runs; the parent reads its age."""
    if not path:
        return None
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()

    def _beat() -> None:
        while not stop.wait(HEARTBEAT_S):
            try:
                target.write_text(datetime.now(UTC).isoformat(), encoding="utf-8")
            except OSError:
                return

    target.write_text(datetime.now(UTC).isoformat(), encoding="utf-8")
    threading.Thread(target=_beat, daemon=True).start()
    return stop


def _stop_heartbeat(stop: threading.Event | None, path: str | None) -> None:
    if stop is None or not path:
        return
    stop.set()
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        return


def run_cell(spec: CellSpec) -> CellResult:
    """Train one cell and measure it; a failure is a row, not a traceback.

    This is the worker's only entry point. It imports the trainer lazily so
    the parent process does not pay torch's import for a report or a design.
    """
    import torch

    from computronium.experiment.kernel.evaluate import EvaluationError, evaluate_cell
    from computronium.lab.instrument import cause_of

    # A pool of workers must not each spawn every core: three cells at N
    # threads spin on the same tiny matmuls and take minutes, not seconds.
    torch.set_num_threads(max(1, int(spec.threads)))
    if spec.gpu_fraction and torch.cuda.is_available():
        torch.cuda.set_per_process_memory_fraction(min(1.0, spec.gpu_fraction))
    ruler, direction, bar = _ruler(spec.task)
    stop = _start_heartbeat(spec.heartbeat_path)
    try:
        evaluation = evaluate_cell(_coordinate(spec), _schedule(spec))
    except EvaluationError as exc:
        return CellResult(
            spec=spec,
            status="error",
            error=str(exc),
            cause=exc.cause,
            ruler=ruler,
            direction=direction,
            bar=bar,
        )
    except Exception as exc:  # ruff: ignore[blind-except] - one cell must not kill the pool
        return CellResult(
            spec=spec,
            status="error",
            error=f"{type(exc).__name__}: {exc}",
            cause=cause_of(exc),
            ruler=ruler,
            direction=direction,
            bar=bar,
        )
    finally:
        _stop_heartbeat(stop, spec.heartbeat_path)
    metrics = {
        str(name): float(value)
        for name, value in evaluation.metrics.items()
        if isinstance(value, int | float) and math.isfinite(float(value))
    }
    return CellResult(
        spec=spec,
        status="ok",
        metrics=metrics,
        param_count=evaluation.param_count,
        walltime_s=evaluation.walltime_s,
        epochs=evaluation.epochs_completed,
        ruler=ruler,
        direction=direction,
        bar=bar,
        nonfinite=evaluation.nonfinite_metrics,
        curve=tuple(evaluation.convergence_curve or ()),
    )
