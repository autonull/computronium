"""Five cells through the optimizer's candidate, backend, store and progress path.

TODO118 P4: the optimizer's defect surface is the candidate walk, the store
write and the progress/heartbeat line. This probe proposes one cell for each
of five families from ``iter_candidates`` (one varied axis, two primitives),
composes and trains it once at L0 (1 epoch, 1 seed, batch limit 1), appends
its record to a store, and writes one progress line per finished cell.

It states no claim: the gate is ``5 proposed = 5 composed = 5 stored`` and one
progress line per stored record. A failure names its layer (candidate, compose,
store or progress).

    uv run python scripts/probes/optimizer_health.py --device cuda
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from computronium.experiment.execution.backends import LocalBackend
from computronium.experiment.execution.streams import progress_writer, record_sink
from computronium.experiment.sec_loop import _base_axes
from computronium.experiment.sec_pilot import BASE_BOXES
from computronium.experiment.wave import _build_provenance

from computronium.experiment.evidence import RecordStore, StoreConfig
from computronium.experiment.kernel.evaluate import task_shape
from computronium.experiment.kernel.search_space import (
    iter_candidates,
    search_space_from_spec,
)
from computronium.experiment.schema import (
    AxisSelection,
    RunSpec,
    StructuralAxis,
    seed_all_registries,
)

if TYPE_CHECKING:
    from computronium.experiment.schema.coordinate import Coordinate, Schedule

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
OUT_DIR: Final = ROOT / "results" / "todo118"
PROGRESS_PATH: Final = OUT_DIR / "optimizer_progress.jsonl"
STORE_PATH: Final = OUT_DIR / "optimizer.duckdb"

#: Five families, each with one varied axis and the two primitives to walk.
FAMILIES: Final[dict[str, str]] = {
    "vision": "credit",
    "sequence": "credit",
    "graph": "update",
    "continual": "plasticity",
    "lm": "update",
}
KNOBS: Final[dict[str, tuple[str, ...]]] = {
    "vision": ("gradient", "random_projections"),
    "sequence": ("eligibility_prop", "rtrl_reference"),
    "graph": ("euclidean", "adam"),
    "continual": ("null", "fast_weights"),
    "lm": ("euclidean", "adam"),
}


def _spec(family: str) -> RunSpec:
    """One family's base box with one varied axis and two primitives."""
    base = BASE_BOXES[family]
    axes = _base_axes(base.task_id)
    varied = FAMILIES[family]
    selections = (
        *(
            AxisSelection(axis=StructuralAxis(name), primitives=(value,))
            for name, value in axes.items()
            if name != varied
        ),
        AxisSelection(axis=StructuralAxis(varied), primitives=KNOBS[family]),
    )
    return RunSpec(
        profile="optimizer-health",
        task=base.task_id,
        objectives=("validation_accuracy",),
        fidelity="L0",
        n_seeds=1,
        epochs=1,
        batch_limit=1,
        param_budget=base.param_budget,
        axes=selections,
        device="auto",
    )


def _first_candidate(spec: RunSpec) -> tuple[Coordinate, Schedule] | None:
    space = search_space_from_spec(spec, tasks=(spec.task_names[0],))
    cells = iter_candidates(
        spec,
        space,
        shape=task_shape,
        max_scan=200,
        check_composable=True,
    )
    return next(iter(cells), None)


def _run_family(
    family: str,
    device: str,
    store: RecordStore,
    write_progress: Any,
) -> dict[str, Any]:
    """Propose, compose, train, store and heartbeat one family's cell."""
    spec = _spec(family)
    if device != "auto":
        spec = spec.model_copy(update={"device": device})
    candidate = _first_candidate(spec)
    if candidate is None:
        return {
            "family": family,
            "status": "candidate-missing",
            "reason": "iter_candidates yielded no cell",
        }
    coordinate, schedule = candidate
    record = None
    try:
        backend = LocalBackend(max_workers=1)
        records = asyncio.run(
            backend.submit(
                coordinate,
                schedule,
                _build_provenance(spec, run_id=f"todo118-p4-{family}"),
                {},
                store,
            )
        )
        backend.shutdown()
        record = records[0] if records else None
    except Exception as exc:
        return {
            "family": family,
            "status": "cell-failed",
            "reason": f"{type(exc).__name__}: {exc}",
            "axis": coordinate.geometry,
        }
    if record is None:
        return {
            "family": family,
            "status": "store-failed",
            "reason": "backend returned no record",
        }
    record_sink(store)(record)
    write_progress({
        "family": family,
        "record": record.measurement_key,
        "val_acc": record.payload.get("val_acc"),
        "walltime_s": record.payload.get("walltime_s"),
    })
    return {
        "family": family,
        "status": "stored",
        "record": record.measurement_key,
        "val_acc": record.payload.get("val_acc"),
        "walltime_s": record.payload.get("walltime_s"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="auto", help="Cell device")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    seed_all_registries()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if PROGRESS_PATH.exists():
        PROGRESS_PATH.unlink()
    if STORE_PATH.exists():
        STORE_PATH.unlink()
    rows: list[dict[str, Any]] = []
    started = time.monotonic()
    with RecordStore(StoreConfig(path=STORE_PATH)) as store:
        write_progress = progress_writer(PROGRESS_PATH)
        for family in FAMILIES:
            print(f"family {family}", flush=True)
            if args.dry_run:
                spec = _spec(family)
                cell = _first_candidate(spec)
                rows.append({
                    "family": family,
                    "status": "dry-run" if cell else "candidate-missing",
                })
                print(f"  {rows[-1]['status']}", flush=True)
                continue
            row = _run_family(family, args.device, store, write_progress)
            rows.append(row)
            print(f"  {row['status']} {row.get('reason') or ''}", flush=True)
    stored = sum(row["status"] == "stored" for row in rows)
    progress_lines = (
        len(PROGRESS_PATH.read_text(encoding="utf-8").splitlines())
        if PROGRESS_PATH.exists()
        else 0
    )
    payload = {
        "rows": rows,
        "proposed": len(rows),
        "stored": stored,
        "progress_lines": progress_lines,
        "device": args.device,
        "walltime_s": time.monotonic() - started,
    }
    (OUT_DIR / "optimizer_health.json").write_text(
        json.dumps(payload, indent=1), encoding="utf-8"
    )
    print(
        f"{payload['proposed']} proposed, {stored} stored, "
        f"{progress_lines} progress lines; "
        f"wrote {OUT_DIR / 'optimizer_health.json'}",
        flush=True,
    )
    return 0 if stored == len(rows) == progress_lines else 1


if __name__ == "__main__":
    sys.exit(main())
