"""Every line of ``cells.jsonl`` carries the status its reader reads (TODO121 R3).

The writer appended a cell's screen as the result held it; a legacy row wrote
no status, so the reader inferred one from ``val_acc``. The writer now writes
that inference, and the backfill rewrites the lines it wrote before the rule.
This lock fails if the writer drops the status, if the writer's word and the
reader's state disagree, or if the backfill rewrites a line twice.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from computronium.experiment.evidence.backfill import backfill_status
from computronium.experiment.evidence.reader import default_cell_logs, read_cell_logs
from computronium.experiment.sec_loop import update_cell_log

if TYPE_CHECKING:
    from pathlib import Path


def _cell(primitive: str, *, measured: bool) -> dict[str, object]:
    cell: dict[str, object] = {
        "track": "R1",
        "primitive": primitive,
        "box": {"task_id": "split_mnist", "fidelity": "L0"},
    }
    if measured:
        cell["val_acc"] = 0.5
    return cell


def test_the_writer_declares_the_state_its_reader_infers(tmp_path: Path) -> None:
    update_cell_log(tmp_path, [_cell("a", measured=True), _cell("b", measured=False)])

    log = tmp_path / "cells.jsonl"
    rows = read_cell_logs(tmp_path, logs=(log,))[0].rows

    assert [row.screen["status"] for row in rows] == ["MEASURED", "UNMEASURED"]
    assert [row.status.name for row in rows] == ["MEASURED", "UNMEASURED"]


def test_the_writer_keeps_a_declared_state(tmp_path: Path) -> None:
    cell = {**_cell("a", measured=True), "status": "DEFECT", "defect": "x"}
    update_cell_log(tmp_path, [cell])

    log = tmp_path / "cells.jsonl"
    row = read_cell_logs(tmp_path, logs=(log,))[0].rows[0]

    assert row.screen["status"] == "DEFECT"
    assert row.status.name == "DEFECTIVE"


def test_the_backfill_rewrites_only_the_lines_that_name_no_state(
    tmp_path: Path,
) -> None:
    log = tmp_path / "results" / "legacy" / "cells.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(
        "".join(
            f"{json.dumps({'screen': screen})}\n"
            for screen in (
                _cell("a", measured=True),
                {**_cell("b", measured=False), "status": "DEFECT", "defect": "x"},
            )
        ),
        encoding="utf-8",
    )

    report = backfill_status(tmp_path)

    assert (report.written, report.already) == (1, 1)
    assert backfill_status(tmp_path).written == 0
    assert log in default_cell_logs(tmp_path)
    rows = read_cell_logs(tmp_path)[0].rows
    assert [row.screen["status"] for row in rows] == ["MEASURED", "DEFECT"]
