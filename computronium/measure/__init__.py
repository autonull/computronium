"""Measure: ExperimentBatches of experiments, measured briefly and reported.

One file per ExperimentBatch (header + result rows, one code version),
one training path (``evaluate_cell``), and counts read by scanning the
files. ``Coordinate`` and ``Schedule`` come from ``experiment.schema``.
"""

from __future__ import annotations

from computronium.measure.batch import (
    BatchSnapshot,
    CodeVersionError,
    ExperimentBatch,
    Result,
    current_code_version,
    scan_batches,
)
from computronium.measure.report import counts, render_counts
from computronium.measure.runner import (
    Job,
    Pool,
    execute_jobs,
    run_experiment,
    starts_up,
)
from computronium.measure.systems import reference_system, ruler_for

__all__ = [
    "BatchSnapshot",
    "CodeVersionError",
    "ExperimentBatch",
    "Job",
    "Pool",
    "Result",
    "counts",
    "current_code_version",
    "execute_jobs",
    "reference_system",
    "render_counts",
    "ruler_for",
    "run_experiment",
    "scan_batches",
    "starts_up",
]
