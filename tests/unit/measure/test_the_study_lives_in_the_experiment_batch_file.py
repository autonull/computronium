"""The study lives in the ExperimentBatch file: Optuna's own tables beside the two.

A search ExperimentBatch holds the header/results tables plus the
search library's tables and no others; every result row's trial is a
trial in the study that file carries.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import scan_batches, tables_in
from computronium.measure.search import SearchSpec, run_search

if TYPE_CHECKING:
    from pathlib import Path

#: The search library's own tables in a search ExperimentBatch file.
_OPTUNA_TABLES = frozenset({
    "alembic_version",
    "studies",
    "study_directions",
    "study_system_attributes",
    "study_user_attributes",
    "trial_heartbeats",
    "trial_intermediate_values",
    "trial_params",
    "trial_system_attributes",
    "trial_user_attributes",
    "trial_values",
    "trials",
    "version_info",
})


@pytest.mark.timeout(300)
def test_the_study_lives_in_the_experiment_batch_file(tmp_path: Path) -> None:
    import optuna

    outcome = run_search(
        tmp_path / "exp",
        SearchSpec(task="xor", trials=3, workers=1, device="cpu"),
    )

    tables = tables_in(outcome.path)
    assert {"experiment_batches", "results"} <= tables
    assert tables - {"experiment_batches", "results"} <= _OPTUNA_TABLES
    assert tables - {"experiment_batches", "results"}

    snapshots = scan_batches(outcome.path)
    header = snapshots[0].header
    declared = header["declared"]  # type: ignore[index]
    assert declared["search"]["budget"] == 3  # type: ignore[index]

    study = optuna.load_study(
        study_name="measure-xor", storage=f"sqlite:///{outcome.path.resolve()}"
    )
    study_trials = {trial.number for trial in study.trials}
    row_trials = {row.trial for row in snapshots[0].results if row.trial is not None}
    assert row_trials
    assert row_trials <= study_trials
    assert len(snapshots[0].results) == outcome.spent
