"""The one writer per record stream and progress stream (TODO116).

A long cell writes its corpus record and one progress line immediately, so a
runner that is killed still leaves the evidence of the cells it finished.
The claim runner and the Hyperband bracket share these writers: a second
sink would be a second shape for the same record.
"""

from __future__ import annotations

import json
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from typing import Any

    from computronium.experiment.evidence.store import RecordStore
    from computronium.experiment.schema.record import Record

__all__ = ["progress_writer", "record_sink"]


def progress_writer(path: Path) -> Callable[[dict[str, Any]], None]:
    """Append one line per finished cell, flushed before the next cell starts."""
    lock = threading.Lock()

    def write(line: dict[str, Any]) -> None:
        with lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(line, default=str) + "\n")
                handle.flush()

    return write


def record_sink(store: RecordStore) -> Callable[[Record], None]:
    """Write the record a cell produced, creating its run once."""
    created: set[str] = set()
    lock = threading.Lock()

    def sink(record: Record) -> None:
        with lock:
            if record.run_id not in created:
                if store.query_run(record.run_id) is None:
                    store.create_run(run_id=record.run_id)
                created.add(record.run_id)
            store.append(record)

    return sink
