"""Backfill a store with the identity a re-run needs (TODO119 T2).

A log carries screens and records; a store carries records and the ``RunSpec``
a re-run needs. ``comp repro`` is store-scoped by construction, so a measured
cell only a log holds cannot be replayed until its declaration is in the store.
The declaration is rebuilt from the record's own identity — its schedule and
its six values — and the record is the one source: no field is invented.

A store run written before the spec was persisted carries records and no
declaration. Its records are the same identity, so the backfill sets the
declaration from them; a run with neither is refused by name.

A screen written before records were logged carries its identity in its box
(track, credit, seed, fidelity, task, budget) and no record. Its record is
rebuilt through the screen's own path: the box names the coordinate, the
schedule and the provenance.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from computronium.experiment.sec_status import RowStatus

if TYPE_CHECKING:
    from collections.abc import Mapping

    from computronium.experiment.schema.record import Record

__all__ = ["BackfillReport", "StatusBackfill", "backfill_status", "backfill_store"]


@dataclass(frozen=True, slots=True)
class BackfillReport:
    """What a backfill wrote, and what it refused by name."""

    runs: int = 0
    records: int = 0
    specs: int = 0
    skipped: int = 0
    refused: tuple[tuple[str, str], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "runs": self.runs,
            "records": self.records,
            "specs": self.specs,
            "skipped": self.skipped,
            "refused": [
                {"run_id": run_id, "reason": reason} for run_id, reason in self.refused
            ],
        }


def _log_records(
    corpus: Any,
) -> dict[str, list[Record]]:
    """Every measured record a log carries, grouped by run."""
    grouped: dict[str, list[Record]] = {}
    for log in corpus.logs:
        for row in log.rows:
            if row.record is None or row.status is not RowStatus.MEASURED:
                continue
            grouped.setdefault(row.record.run_id, []).append(row.record)
    return grouped


def _legacy_record(screen: Mapping[str, Any]) -> Record | None:
    """The record a screen written before records can rebuild, else ``None``.

    The screen's box names its schedule and its varied axis; the six values it
    did not record are the base box's defaults, which is the identity the
    screen read. A screen with no credit or no box names no identity.
    """
    credit = screen.get("credit")
    box = screen.get("box")
    if not isinstance(credit, str) or not isinstance(box, dict) or not box:
        return None
    from computronium.experiment.kernel.evaluate import (
        CellEvaluation,
        record_from_evaluation,
    )
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
    from computronium.experiment.schema.coordinate import Schedule
    from computronium.experiment.sec_loop import (
        _provenance,
        _screen_status,
        screen_coordinate,
    )

    axes = [axis for axis in StructuralAxis if credit in AXES_REGISTRIES[axis]]
    if len(axes) != 1:
        return None
    axis = axes[0].value
    schedule = Schedule.from_dict(box)
    coordinate = screen_coordinate(box, axis, credit)
    metrics = {
        key: float(value)
        for key, value in screen.items()
        if key in {"val_acc", "loss", "avg_forgetting", "backward_transfer"}
        and isinstance(value, int | float)
    }
    evaluation = CellEvaluation(
        metrics=metrics,
        params=coordinate.params,
        param_count=int(screen.get("param_count") or 0),
        walltime_s=float(screen.get("total_time_s") or 0.0),
        epochs_completed=schedule.epochs,
        task_id=schedule.task_id,
    )
    return record_from_evaluation(
        coordinate=coordinate,
        schedule=schedule,
        provenance=_provenance(
            schedule.task_id, box, coordinate.measurement_key(schedule)
        ),
        evaluation=evaluation,
        status=_screen_status(),
        extra_payload={"track": screen.get("track")},
    )


def _declaration(run_records: list[Record]) -> tuple[Any, str | None]:
    """The declaration a run's records rebuild, or the reason they cannot."""
    from computronium.experiment.schema.run_spec import RunSpec

    try:
        return RunSpec.from_record(run_records[0]), None
    except ValueError as exc:
        return None, str(exc)


@dataclass(frozen=True, slots=True)
class _Outcome:
    """What writing one run's group did, or why it refused."""

    runs: int = 0
    records: int = 0
    specs: int = 0
    skipped: int = 0
    refused: str | None = None


def _write_run(
    store: Any,
    run_id: str,
    run_records: list[Record],
    info: Any,
    known: set[str],
    *,
    dry_run: bool,
) -> _Outcome:
    """Create or describe one run, and write the records it does not hold."""
    spec = None if info is None else info.spec
    if spec is None:
        spec, reason = _declaration(run_records)
        if spec is None:
            return _Outcome(refused=reason or "")
    runs = specs = 0
    if info is None:
        runs = 1
        if not dry_run:
            store.create_run(run_id=run_id, spec=spec)
    elif info.spec is None:
        specs = 1
        if not dry_run:
            store.update_run_spec(run_id, spec)
    fresh = [record for record in run_records if record.record_id not in known]
    if fresh and not dry_run:
        store.append_batch(fresh)
    return _Outcome(
        runs=runs,
        records=len(fresh),
        specs=specs,
        skipped=len(run_records) - len(fresh),
    )


def _backfill_store(
    store: Any,
    records: Mapping[str, list[Record]],
    *,
    dry_run: bool,
) -> BackfillReport:
    """Write the records' runs and specs into one store."""
    existing = {info.run_id: info for info in store.query_runs()}
    stored = store.query_records()
    known = {record.record_id for record in stored}
    grouped = {run_id: list(run_records) for run_id, run_records in records.items()}
    for record in stored:
        grouped.setdefault(record.run_id, []).append(record)
    report = BackfillReport()
    refused: list[tuple[str, str]] = []
    for run_id, run_records in sorted(grouped.items()):
        outcome = _write_run(
            store,
            run_id,
            run_records,
            existing.get(run_id),
            known,
            dry_run=dry_run,
        )
        if outcome.refused is not None:
            refused.append((run_id, outcome.refused))
            continue
        report = _merge(
            report,
            BackfillReport(
                runs=outcome.runs,
                records=outcome.records,
                specs=outcome.specs,
                skipped=outcome.skipped,
            ),
        )
    return BackfillReport(
        runs=report.runs,
        records=report.records,
        specs=report.specs,
        skipped=report.skipped,
        refused=tuple(refused),
    )


def backfill_store(
    root: Path,
    store_path: Path,
    *,
    dry_run: bool = False,
    all_stores: bool = False,
) -> BackfillReport:
    """Backfill the logs' measured records and the stores' missing specs.

    ``store_path`` is the store the logs' records are written to. With
    ``all_stores`` the corpus's own stores are the target: each store's runs
    with no declaration are set from their records, and no record is copied.
    """
    from computronium.experiment.evidence.reader import read_corpus
    from computronium.experiment.evidence.store import RecordStore, StoreConfig

    corpus = read_corpus(root)
    logged = _log_records(corpus)
    if all_stores:
        corpus_records: dict[str, list[Record]] = {}
        for record in corpus.records:
            corpus_records.setdefault(record.run_id, []).append(record)
        report = BackfillReport()
        for path in corpus.stores:
            with RecordStore(StoreConfig(path=Path(path))) as store:
                part = _backfill_store(store, corpus_records, dry_run=dry_run)
            report = _merge(report, part)
        return report

    legacy: dict[str, list[Record]] = {}
    legacy_refused: list[tuple[str, str]] = []
    for log in corpus.logs:
        for row in log.rows:
            if row.record is not None or row.status is not RowStatus.MEASURED:
                continue
            record = _legacy_record(row.screen)
            if record is None:
                legacy_refused.append((f"{log.path}:{row.line}", "no identity"))
                continue
            legacy.setdefault(record.run_id, []).append(record)
    with RecordStore(StoreConfig(path=store_path)) as store:
        report = _backfill_store(store, {**logged, **legacy}, dry_run=dry_run)
    return BackfillReport(
        runs=report.runs,
        records=report.records,
        specs=report.specs,
        skipped=report.skipped,
        refused=report.refused + tuple(legacy_refused),
    )


def _merge(left: BackfillReport, right: BackfillReport) -> BackfillReport:
    return BackfillReport(
        runs=left.runs + right.runs,
        records=left.records + right.records,
        specs=left.specs + right.specs,
        skipped=left.skipped + right.skipped,
        refused=left.refused + right.refused,
    )


@dataclass(frozen=True, slots=True)
class StatusBackfill:
    """What a status backfill rewrote, and the logs it could not read."""

    logs: int = 0
    written: int = 0
    already: int = 0
    unreadable: tuple[tuple[str, str], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "logs": self.logs,
            "written": self.written,
            "already": self.already,
            "unreadable": [
                {"log": log, "reason": reason} for log, reason in self.unreadable
            ],
        }


def backfill_status(root: Path) -> StatusBackfill:
    """Write the state a status-less screen's reading implies (TODO121 R3).

    The reader infers a legacy line's state from its ``val_acc``; a line that
    names none is the same row with the inference left implicit. This writes
    the inferred word once, in the screen's own vocabulary, so every line
    says the state its reader reads. A line that already names one is kept
    byte for byte; a log with a cut line is left untouched.
    """
    from computronium.experiment.evidence.reader import default_cell_logs
    from computronium.experiment.sec_status import SCREEN_WORDS, screen_state

    logs = written = already = 0
    unreadable: list[tuple[str, str]] = []
    for path in default_cell_logs(root):
        logs += 1
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError as error:
            unreadable.append((str(path), f"{type(error).__name__}: {error}"))
            continue
        cells: list[dict[str, Any]] = []
        failed: str | None = None
        for number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            try:
                cells.append(json.loads(line))
            except (json.JSONDecodeError, TypeError) as error:
                failed = f"line {number}: {error}"
                break
        if failed is not None:
            unreadable.append((str(path), failed))
            continue
        changed = False
        rewritten: list[str] = []
        for cell in cells:
            declared = cell.get("screen")
            screen = declared if isinstance(declared, dict) else cell
            if "status" in screen:
                already += 1
            else:
                screen["status"] = SCREEN_WORDS[screen_state(screen)]
                written += 1
                changed = True
            rewritten.append(json.dumps(cell, default=str))
        if changed:
            path.write_text("\n".join(rewritten) + "\n", encoding="utf-8")
    return StatusBackfill(
        logs=logs,
        written=written,
        already=already,
        unreadable=tuple(unreadable),
    )
