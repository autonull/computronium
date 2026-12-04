"""The repo's screens and records, read once (TODO119 T0).

Two formats hold the same evidence: the DuckDB stores (``experiments/*.duckdb``)
and the cell logs (``results/*/cells.jsonl``, one ``{"screen", "record"}`` line
per screened cell). ``comp coverage report``, ``comp gate breadth``, and
``comp defect list`` each used to open one of them of their own; this module is
the only place that reads either. A screen counted here is the screen a surface
names, and a record counted here is the record the breadth gate assesses.

A screen without a record is a refusal, a defect, or a row an older run wrote
before records were logged: it was screened and carries no evidence. A record
without a screen is a store row: the store writes records and never screens.
``CellCorpus.records`` is one stream — the logs' records and the stores',
deduplicated by ``record_id`` — so a cell logged both ways counts once.

A row the log wrote before the status taxonomy (the continual track's first log)
is ``MEASURED`` when it carries its metric and ``UNMEASURED`` when it does not:
the log never held a status for that row, and a missing status is not a
measurement.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from computronium.experiment.evidence.corpus import default_store_paths, read_stores
from computronium.experiment.schema.record import Record
from computronium.experiment.sec_status import RowStatus

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

__all__ = [
    "CellCorpus",
    "CellLog",
    "ScreenRow",
    "default_cell_logs",
    "read_cell_logs",
    "read_corpus",
]

#: The screen vocabulary, spelled once. ``UNAVAILABLE`` is the screen's word
#: for a cell the slice refused before it was priced; the map's word is
#: ``refused`` (``sec_status.RowStatus``).
_SCREEN_STATUS: Final[Mapping[str, RowStatus]] = {
    "MEASURED": RowStatus.MEASURED,
    "DEFECT": RowStatus.DEFECTIVE,
    "UNIMPLEMENTED": RowStatus.UNIMPLEMENTED,
    "UNAVAILABLE": RowStatus.REFUSED,
}


@dataclass(frozen=True, slots=True)
class ScreenRow:
    """One ``cells.jsonl`` line: the screen it recorded, and its record."""

    log: Path
    line: int
    screen: Mapping[str, Any]
    record: Record | None

    @property
    def primitive(self) -> str:
        return str(self.screen.get("primitive") or "")

    @property
    def status(self) -> RowStatus:
        """The row's status, in the map's vocabulary (``RowStatus``)."""
        declared = self.screen.get("status")
        if declared is None:
            measured = self.screen.get("val_acc") is not None
            return RowStatus.MEASURED if measured else RowStatus.UNMEASURED
        return _SCREEN_STATUS.get(str(declared)) or RowStatus(str(declared).lower())

    @property
    def box(self) -> Mapping[str, Any]:
        return self.screen.get("box") or {}

    @property
    def task(self) -> str | None:
        box = self.box
        return box.get("task") or box.get("task_id")

    @property
    def reason(self) -> str | None:
        """Why the row is what it is: its defect, its error, or the refusal.

        A screen that raised carries the traceback's first line in ``error``
        and its class in ``cause``; the writer's ``defect`` is the same
        symptom, tidied. A row is unfiled only when neither names one.
        """
        return (
            self.screen.get("defect")
            or self.screen.get("error")
            or self.screen.get("reason")
        )

    @property
    def cell(self) -> Mapping[str, Any]:
        """The row as the run held it: the screen, with its record beside it.

        The log splits the two keys; the run's cell dict carried both, and the
        map projection reads that dict (``sec_rows.map_row``).
        """
        if self.record is None:
            return self.screen
        return {**self.screen, "record": self.record.to_dict()}

    @property
    def unfiled(self) -> bool:
        """A defect row with no reason: the queue names it, no test does."""
        return self.status is RowStatus.DEFECTIVE and self.reason is None


@dataclass(frozen=True, slots=True)
class CellLog:
    """One ``cells.jsonl``, and why it could not be read past some line.

    A log cut mid-line is a killed writer: its complete lines are screens, and
    the line that failed names the cut.
    """

    path: Path
    rows: tuple[ScreenRow, ...] = ()
    unreadable: str | None = None


@dataclass(frozen=True, slots=True)
class CellCorpus:
    """Every screen and every record the repo holds, in one place."""

    logs: tuple[CellLog, ...] = ()
    stores: tuple[str, ...] = ()
    records: tuple[Record, ...] = ()
    #: Stores a writer holds right now: not assessed, and not unreadable.
    busy: Mapping[str, str] = field(default_factory=dict)
    unreadable: Mapping[str, str] = field(default_factory=dict)

    @property
    def screens(self) -> tuple[ScreenRow, ...]:
        """Every screen, in log order."""
        return tuple(row for log in self.logs for row in log.rows)

    def counts(self) -> dict[RowStatus, int]:
        """Screens per status, every status present so a count reads as zero."""
        counts = dict.fromkeys(RowStatus, 0)
        for row in self.screens:
            counts[row.status] += 1
        return counts

    def by_log(self) -> dict[str, int]:
        """Screens per log, by the log's path as the reader opened it."""
        return {str(log.path): len(log.rows) for log in self.logs if log.rows}

    def by_task(self) -> dict[str, int]:
        """Screens per task the screen names."""
        counts: dict[str, int] = {}
        for row in self.screens:
            task = row.task
            if task is not None:
                counts[str(task)] = counts.get(str(task), 0) + 1
        return dict(sorted(counts.items()))

    def by_primitive(self) -> dict[str, int]:
        """Screens per primitive the screen names."""
        counts: dict[str, int] = {}
        for row in self.screens:
            if row.primitive:
                counts[row.primitive] = counts.get(row.primitive, 0) + 1
        return dict(sorted(counts.items()))

    def defective(self) -> tuple[ScreenRow, ...]:
        """Every defect row, unfiled or not."""
        return tuple(row for row in self.screens if row.status is RowStatus.DEFECTIVE)

    def unfiled(self) -> tuple[ScreenRow, ...]:
        """The defect rows no test and no rule names: the queue's head."""
        return tuple(row for row in self.screens if row.unfiled)


def default_cell_logs(root: Path) -> tuple[Path, ...]:
    """The cell logs the reader opens: every ``results/*/cells.jsonl``."""
    return tuple(sorted((root / "results").glob("*/cells.jsonl")))


def read_cell_logs(
    root: Path, *, logs: Iterable[Path] | None = None
) -> tuple[CellLog, ...]:
    """Read every cell log once, in path order."""
    paths = default_cell_logs(root) if logs is None else logs
    return tuple(_read_log(Path(path)) for path in paths)


def _screen_row(path: Path, number: int, cell: Mapping[str, Any]) -> ScreenRow:
    record = cell.get("record")
    return ScreenRow(
        log=path,
        line=number,
        screen=cell.get("screen") or {},
        record=None if record is None else Record.from_dict(record),
    )


def _read_log(path: Path) -> CellLog:
    """Parse one log: its screens, and the line that stopped the read."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        return CellLog(path=path, unreadable=f"{type(error).__name__}: {error}")
    rows: list[ScreenRow] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            cell = json.loads(line)
            rows.append(_screen_row(path, number, cell))
        except (
            AttributeError,
            json.JSONDecodeError,
            KeyError,
            TypeError,
            ValueError,
        ) as error:
            return CellLog(
                path=path, rows=tuple(rows), unreadable=f"line {number}: {error}"
            )
    return CellLog(path=path, rows=tuple(rows))


def read_corpus(root: Path, *, stores: bool = True) -> CellCorpus:
    """Read the logs and the stores once: every screen and every record.

    Args:
        root: Repository root: logs are ``root/results/*/cells.jsonl`` and
            stores are ``corpus.default_store_paths(root)``.
        stores: Whether to read the DuckDB stores. The logs alone are the
            screens, so a caller that counts screens only pays for the logs.

    Returns:
        The corpus. ``records`` dedupes the logs' records and the stores' by
        ``record_id``, the stores first: a store record is the same record a
        log line carried, and a cell logged twice is one record.
    """
    logs = read_cell_logs(root)
    opened = (
        read_stores(default_store_paths(root), root=root) if stores else read_stores(())
    )
    seen: dict[str, Record] = {}
    for record in opened.records:
        seen.setdefault(record.record_id, record)
    for log in logs:
        for row in log.rows:
            if row.record is not None:
                seen.setdefault(row.record.record_id, row.record)
    return CellCorpus(
        logs=logs,
        stores=opened.stores,
        records=tuple(seen.values()),
        busy=dict(opened.busy),
        unreadable={
            **opened.unreadable,
            **{
                str(log.path.relative_to(root)): str(log.unreadable)
                for log in logs
                if log.unreadable is not None
            },
        },
    )
