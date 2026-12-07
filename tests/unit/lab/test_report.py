"""The report answers the raw-data questions before any "cannot"."""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.report import (
    census,
    clusters,
    contrasts,
    findings,
    gap,
    reference_clean,
    render,
)
from computronium.lab.space import Box


def _cell(box: Box, seed: int, value: float, status: str = "ok") -> CellResult:
    spec = CellSpec(box=box, task="xor", seed=seed, epochs=1, threads=1)
    return CellResult(
        spec=spec,
        status=status,  # type: ignore[arg-type]
        metrics={} if status != "ok" else {"val_acc": value},
        epochs=1 if status == "ok" else 0,
        ruler="val_acc",
        direction="maximize",
        bar=0.5,
        error=None if status == "ok" else "one_hot needs a LongTensor",
    )


def test_the_census_keeps_a_failed_cell() -> None:
    rows = [
        _cell(Box(), 1, 0.6),
        _cell(Box(credit="target_inversion"), 1, 0.0, "error"),
    ]
    counts = census(rows)
    assert counts["xor"] == {"ok": 1, "error": 1, "total": 2}


def test_a_finding_counts_a_failure_as_a_defect() -> None:
    rows = [
        _cell(Box(), 1, 0.6),
        _cell(Box(credit="target_inversion"), 1, 0.0, "error"),
    ]
    counts = findings(rows, "xor", Box(), "val_acc")
    assert counts["defect"] >= 1
    assert counts["coordinate"] >= 0


def test_the_failures_cluster_by_axis() -> None:
    rows = [
        _cell(Box(credit="target_inversion"), 1, 0.0, "error"),
        _cell(Box(credit="target_inversion"), 2, 0.0, "error"),
        _cell(Box(), 1, 0.6),
    ]
    credit = next(
        row
        for row in clusters(rows)
        if row[0] == "credit" and row[1] == "target_inversion"
    )
    assert credit[3] == 2


def test_the_gap_names_the_seed_shortfall() -> None:
    rows = [_cell(Box(), seed, 0.6 + seed / 100) for seed in (1, 2)]
    problems = gap(rows, "xor", Box())
    assert any("a claim needs 5" in problem for problem in problems)


def test_the_report_has_every_section() -> None:
    rows = [
        _cell(Box(), 1, 0.6),
        _cell(Box(credit="target_inversion"), 1, 0.7),
        _cell(Box(geometry="attention"), 1, 0.0, "timeout"),
    ]
    text = render(rows, "xor", Box())
    for heading in (
        "## Census",
        "## Did it run",
        "## Findings",
        "## Failures",
        "## Star contrasts",
        "## Where the failures cluster",
        "## Extremes",
        "## Pareto",
        "## The gap",
    ):
        assert heading in text, heading
    assert "val_acc" in text


def test_an_unclean_control_claims_nothing() -> None:
    """A reference at chance downgrades every contrast to a coordinate."""
    rows = []
    for seed in range(1, 6):
        rows.append(_cell(Box(), seed, 0.50))
        rows.append(_cell(Box(credit="target_inversion"), seed, 0.99))
    assert not reference_clean(rows, "xor", Box(), "val_acc")
    verdicts = {
        contrast.verdict for contrast in contrasts(rows, "xor", Box(), "val_acc")
    }
    assert verdicts == {"coordinate"}


def test_a_clean_control_may_claim() -> None:
    rows = []
    for seed in range(1, 6):
        rows.append(_cell(Box(), seed, 0.80))
        rows.append(_cell(Box(credit="target_inversion"), seed, 0.99))
    assert reference_clean(rows, "xor", Box(), "val_acc")
