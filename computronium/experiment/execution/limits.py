"""Unified concurrency and resource limits derived from hardware."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

try:
    import psutil
except ImportError:
    psutil = None

try:
    import torch
except ImportError:
    torch = None

if TYPE_CHECKING:
    from computronium.experiment.schema.run_spec import RunSpec


@dataclass(frozen=True, slots=True)
class ExecutionLimits:
    """Unified execution limits for a run, campaign, or loop.

    All defaults are hardware-derived: no hardcoded literals in execution paths.

    Attributes:
        cell_workers: Max concurrent cells training (concurrency ceiling).
        cpu_threads_per_cell: Torch CPU threads per cell worker, or None for default.
        gpu_memory_fraction: Fraction of GPU memory per process, or None for default.
        queue_max_concurrent: Max concurrent runs in the queue.
        queue_max_gpus: Max GPUs the queue may allocate.
        queue_max_cpus: Max CPUs the queue may allocate.
        queue_max_memory_gb: Max memory (GB) the queue may allocate.
    """

    cell_workers: int
    cpu_threads_per_cell: int | None
    gpu_memory_fraction: float | None
    queue_max_concurrent: int
    queue_max_gpus: int
    queue_max_cpus: int
    queue_max_memory_gb: float

    @classmethod
    def from_cli(cls, **kwargs) -> ExecutionLimits:
        """Create limits from CLI overrides with hardware-derived defaults.

        Args:
            **kwargs: CLI overrides (cell_workers, cpu_threads, gpu_memory_fraction,
                     queue_max_concurrent, queue_max_gpus, queue_max_cpus, queue_max_memory_gb)

        Returns:
            ExecutionLimits with hardware-derived defaults and CLI overrides applied.
        """
        cpu_count = os.cpu_count() or 1
        gpu_count = torch.cuda.device_count() if torch else 0
        mem_gb = psutil.virtual_memory().total / (1024**3) if psutil else 1.0

        cell_workers = kwargs.get("cell_workers")
        queue_max_concurrent = kwargs.get("queue_max_concurrent")
        queue_max_gpus = kwargs.get("queue_max_gpus")
        queue_max_cpus = kwargs.get("queue_max_cpus")
        queue_max_memory_gb = kwargs.get("queue_max_memory_gb")

        workers = cell_workers if cell_workers is not None else min(4, cpu_count)
        fraction = kwargs.get("gpu_memory_fraction")
        if fraction is not None and workers > 0:
            # Every worker holds its fraction at once, so a sum above the
            # device is an out-of-memory cell the run pays a cycle for: the
            # ceiling is one worker's share.
            fraction = min(float(fraction), 1.0 / workers)
        return cls(
            cell_workers=workers,
            cpu_threads_per_cell=kwargs.get("cpu_threads_per_cell"),
            gpu_memory_fraction=fraction,
            queue_max_concurrent=queue_max_concurrent
            if queue_max_concurrent is not None
            else min(4, cpu_count),
            queue_max_gpus=queue_max_gpus
            if queue_max_gpus is not None
            else max(1, gpu_count),
            queue_max_cpus=queue_max_cpus if queue_max_cpus is not None else cpu_count,
            queue_max_memory_gb=queue_max_memory_gb
            if queue_max_memory_gb is not None
            else mem_gb * 0.8,
        )

    def declare(self, spec: RunSpec) -> RunSpec:
        """The spec with this process's cell ceiling recorded on it.

        A run's records are only reproducible if the declaration says the
        environment they were measured in, and the ceiling is part of it: the
        same cells at another ceiling read differently through shared process
        state (TODO107 W33).

        Args:
            spec: The run declaration, whose ceiling may still be undeclared.

        Returns:
            The declaration, carrying this process's cell ceiling.
        """
        return spec.model_copy(update={"cell_workers": self.cell_workers})

    def apply_torch_settings(self) -> None:
        """Apply CPU/GPU thread settings to the current process."""
        if self.cpu_threads_per_cell is not None and torch:
            torch.set_num_threads(self.cpu_threads_per_cell)
        if self.gpu_memory_fraction is not None and torch and torch.cuda.is_available():
            torch.cuda.set_per_process_memory_fraction(self.gpu_memory_fraction)

    def to_queue_config(self) -> dict[str, int | float]:
        """Convert to CampaignQueue resource limits."""
        return {
            "max_concurrent": self.queue_max_concurrent,
            "max_gpus": self.queue_max_gpus,
            "max_cpus": self.queue_max_cpus,
            "max_memory_gb": self.queue_max_memory_gb,
        }


__all__ = ["ExecutionLimits"]
