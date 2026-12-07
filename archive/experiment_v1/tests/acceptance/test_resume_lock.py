"""W89: a partially written run resumes to exactly its declared cells once.

``comp run --run-id`` is the resume path; the store upserts on
``(cell_key, seed, fidelity, task)``. The gate is deterministic: a four-cell
run is measured once, a second store holds half of its records, and the CLI
relaunches into that store. The assertion is the cell set and the run status,
never a walltime.

A SIGINT probe is faithful but racy, so it lives in ``scripts/probes/`` and
not in this tier.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from computronium.experiment.evidence import RecordStore, StoreConfig
from computronium.experiment.schema import AxisSelection, RunSpec
from computronium.experiment.surface import cli

REPO_ROOT = Path(__file__).resolve().parents[2]
CELL_SPEC = REPO_ROOT / "configs" / "readiness_cell.yaml"

pytestmark = pytest.mark.timeout(120)


def _four_cell_spec() -> RunSpec:
    """The one-cell declaration widened to two credits and two sweep points."""
    base = RunSpec.load(CELL_SPEC)
    axes = tuple(
        AxisSelection(
            axis=selection.axis,
            primitives=("gradient", "random_projections")
            if selection.axis == "credit"
            else selection.primitives,
        )
        for selection in base.axes
    )
    return base.model_copy(
        update={"axes": axes, "sweep_steps": 2, "param_budget": 10_000}
    )


def _run(spec: Path, store: Path, *, run_id: str | None = None) -> int:
    argv = [
        "run",
        "--spec",
        str(spec),
        "--store",
        str(store),
        "--device",
        "cpu",
        "--max-workers",
        "1",
    ]
    if run_id is not None:
        argv.extend(["--run-id", run_id])
    return cli.main(argv)


def test_a_partial_run_resumes_without_a_duplicate_or_gap(tmp_path: Path) -> None:
    spec = _four_cell_spec()
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(spec.model_dump_json(), encoding="utf-8")

    measured = tmp_path / "measured.duckdb"
    assert _run(spec_path, measured) == 0
    with RecordStore(StoreConfig(path=measured, read_only=True)) as reader:
        source_run = reader.latest_run_id()
        assert source_run is not None
        source_records = reader.query_records(run_id=source_run)
    declared = {record.measurement_key for record in source_records}
    assert len(source_records) == len(declared) == 4

    partial = tmp_path / "partial.duckdb"
    with RecordStore(StoreConfig(path=partial)) as writer:
        run_id = writer.create_run(spec=spec)
        for record in source_records[:2]:
            writer.append(replace(record, run_id=run_id, seq=0))

    assert _run(spec_path, partial, run_id=run_id) == 0

    with RecordStore(StoreConfig(path=partial, read_only=True)) as reader:
        resumed = reader.query_records(run_id=run_id)
        status = reader.query_runs(run_id=run_id)[0].status

    keys = [record.measurement_key for record in resumed]
    assert len(keys) == len(set(keys))
    assert set(keys) == declared
    assert status == "completed"
