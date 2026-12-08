"""Lock R0b (TODO128): the ratio is a query, never a hand count.

Measured 2026-12-08: a 3-task sweep produced 205 rows, 37 of them instrument
failures read as broken primitives, and no command could print the
``instrument : verdict`` ratio the plan exists to move. The store holds the
rows; ``comp status --json`` derives the kinds and the ratio from them
through ``health.matrix``, and a round whose rows hold no verdict cannot
close.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from computronium.experiment.schema.record import FailureCause
from computronium.lab import cli
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.health import Health, instrument_ratio, kind_counts, matrix
from computronium.lab.round import (
    Job,
    RoundPlan,
    RoundRefusalError,
    close_page,
    declare,
)
from computronium.lab.space import AXES, Box
from computronium.lab.store import Store

if TYPE_CHECKING:
    from pathlib import Path


def _instrument(primitive: str) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(dynamics=primitive), task="digits", seed=1),
        status="error",  # type: ignore[arg-type]
        error="CUDA error: CUBLAS_STATUS_ALLOC_FAILED",
        cause=FailureCause.INSTRUMENT.value,
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _verdict(primitive: str) -> CellResult:
    return CellResult(
        spec=CellSpec(box=Box(update=primitive), task="digits", seed=1),
        status="ok",  # type: ignore[arg-type]
        metrics={"val_acc": 0.9},
        ruler="val_acc",
        direction="maximize",
        bar=0.1,
    )


def _plan(store: Path) -> RoundPlan:
    return RoundPlan(
        lane="measure",
        tasks=("digits",),
        axes=AXES,
        seeds=(1,),
        jobs=(Job(kind="measure", task="digits", done_when="digits walked"),),
        store=str(store),
    )


def _status(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> dict[str, object]:
    code = cli.main(["status", "--json", "--store", str(tmp_path / "lab.sqlite3")])
    assert code == 0
    payload: dict[str, object] = json.loads(capsys.readouterr().out)
    return payload


def test_the_store_prints_37_instrument_to_8_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = Store(tmp_path / "lab.sqlite3")
    store.append_many(
        [_instrument(f"inst{i}") for i in range(37)]
        + [_verdict(f"verd{i}") for i in range(8)]
    )

    payload = _status(tmp_path, capsys)

    kinds = payload["kinds"]
    assert isinstance(kinds, dict)
    # The hand count on the planted rows, printed by the query.
    assert payload["ratio"] == "37:8"
    assert payload["instrument"] == 37
    assert payload["verdict"] == 8
    assert kinds["instrument"] == 37
    assert sum(kinds.values()) == 45
    rows = matrix(store.results())
    assert instrument_ratio(rows) == (37, 8)
    assert kind_counts(rows)["instrument"] == 37


def test_a_store_with_no_instrument_prints_0_to_n(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    Store(tmp_path / "lab.sqlite3").append_many([
        _verdict(f"verd{i}") for i in range(3)
    ])

    payload = _status(tmp_path, capsys)

    assert payload["ratio"] == "0:3"
    assert payload["instrument"] == 0
    assert payload["verdict"] == 3


def test_an_empty_store_prints_0_to_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = _status(tmp_path, capsys)

    assert payload["ratio"] == "0:0"
    kinds = payload["kinds"]
    assert isinstance(kinds, dict)
    assert kinds["instrument"] == 0
    assert sum(kinds.values()) == 0


def _instrument_row(primitive: str) -> Health:
    return Health(
        axis="dynamics",
        primitive=primitive,
        task="digits",
        status="error",
        kind="instrument",
        value=None,
        bar=0.1,
        error="CUDA error: CUBLAS_STATUS_ALLOC_FAILED",
    )


def test_a_close_with_only_instrument_rows_is_refused_by_name(
    tmp_path: Path,
) -> None:
    plan = _plan(tmp_path / "lab.sqlite3")

    with pytest.raises(RoundRefusalError, match=r"instrument : verdict = 2:0"):
        close_page(plan, None, [_instrument_row("inst0"), _instrument_row("inst1")], ())


def test_the_command_refuses_an_all_instrument_close_and_writes_no_page(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    Store(store_path).append_many([_instrument("inst0"), _instrument("inst1")])
    declare(_plan(store_path), tmp_path / "round.md")

    code = cli.main(["round", "--close", "--store", str(store_path)])

    assert code == 2
    out = capsys.readouterr().out
    assert "REFUSED" in out
    assert "2:0" in out
    assert "## Page" not in (tmp_path / "round.md").read_text(encoding="utf-8")


def test_a_close_with_verdicts_cites_the_ratio(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store_path = tmp_path / "lab.sqlite3"
    Store(store_path).append_many([_instrument("inst0"), _verdict("verd0")])
    declare(_plan(store_path), tmp_path / "round.md")

    code = cli.main(["round", "--close", "--store", str(store_path)])

    assert code == 0
    out = capsys.readouterr().out
    assert "instrument : verdict: 1:1" in out
    assert "instrument : verdict: 1:1" in (tmp_path / "round.md").read_text(
        encoding="utf-8"
    )
