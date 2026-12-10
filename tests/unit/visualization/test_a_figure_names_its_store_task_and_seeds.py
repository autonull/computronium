"""Lock W0: every figure names its store, task, seeds and n.

A figure without its provenance is a claim without a ruler: the page says
which store it read, which tasks, which seeds and how many cells/arms.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable

    from computronium.visualization.lab_report import LabReport


pytestmark = pytest.mark.timeout(300)


def test_a_figure_names_its_store_task_and_seeds(
    render_report: Callable[[str], LabReport],
) -> None:
    report = render_report()
    for index, figure in enumerate(report.figures, 1):
        block = report.markdown.split(f"### Figure {index} — ", 1)[1]
        block = block.split("\n### ", 1)[0]
        assert figure.stores, figure.key
        assert figure.tasks, figure.key
        assert "- store(s): " in block
        assert "- task(s): " in block
        assert "- seeds: " in block
        assert f"- n: {figure.n}" in block
        assert figure.filename in block


def test_a_figure_that_reads_a_screen_says_screen_n_2(
    render_report: Callable[[str], LabReport],
) -> None:
    report = render_report()
    screen = next(figure for figure in report.figures if figure.key == "screen")
    assert "screen, n=2" in screen.shows
    assert screen.seeds == (0, 1, 2, 3, 4)
    assert screen.n == 1
