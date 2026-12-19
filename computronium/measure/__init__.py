"""Measure: ExperimentBatches of experiments, measured briefly and reported.

One file per ExperimentBatch (header + result rows, one code version),
one training path (``evaluate_cell``), coverage computed by scanning
the files, and one report rendered live. ``Coordinate`` and
``Schedule`` come from ``experiment.schema``.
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
from computronium.measure.claims import (
    compare_pair,
    evaluate_claims,
    exploratory_comparisons,
    freeze_confirm,
    fresh_seed_lists,
    margin_for,
    tuning_within_factor,
)
from computronium.measure.loop import (
    LoopOutcome,
    PassOutcome,
    SecondSupervisorError,
    Supervisor,
    run_loop,
)
from computronium.measure.report import (
    build_report,
    counts,
    coverage_entries,
    coverage_gate,
    dashboard_page,
    render_counts,
    render_report_html,
    render_report_md,
)
from computronium.measure.runner import (
    Job,
    Pool,
    execute_jobs,
    run_experiment,
    starts_up,
)
from computronium.measure.search import SearchOutcome, run_search
from computronium.measure.systems import reference_system, ruler_for

__all__ = [
    "BatchSnapshot",
    "CodeVersionError",
    "ExperimentBatch",
    "Job",
    "LoopOutcome",
    "PassOutcome",
    "Pool",
    "Result",
    "SearchOutcome",
    "SecondSupervisorError",
    "Supervisor",
    "build_report",
    "compare_pair",
    "counts",
    "coverage_entries",
    "coverage_gate",
    "current_code_version",
    "dashboard_page",
    "evaluate_claims",
    "execute_jobs",
    "exploratory_comparisons",
    "freeze_confirm",
    "fresh_seed_lists",
    "margin_for",
    "reference_system",
    "render_counts",
    "render_report_html",
    "render_report_md",
    "ruler_for",
    "run_experiment",
    "run_loop",
    "run_search",
    "scan_batches",
    "starts_up",
    "tuning_within_factor",
]
