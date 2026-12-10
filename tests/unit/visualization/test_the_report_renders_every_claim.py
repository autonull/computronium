"""Lock W0: the report renders every claim the page names.

A report is a query, not a fixed table: each of the six remarkable results
has a section, and each of the six figures has its PNG on disk.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable

    from computronium.visualization.lab_report import LabReport


pytestmark = pytest.mark.timeout(300)

CLAIMS = (
    "The first claim",
    "The screen is a valid dev unit",
    "A chance-level ladder point learns under a moved law",
    "The campaign",
    "The library is closed under its index",
    "What is not a result",
)


def test_the_report_renders_every_claim(
    render_report: Callable[[str], LabReport],
) -> None:
    report = render_report()
    assert report.figures
    for claim in CLAIMS:
        assert claim in report.markdown
    for figure in report.figures:
        assert (report.path.parent / figure.filename).is_file()


def test_every_figure_has_a_section(
    render_report: Callable[[str], LabReport],
) -> None:
    report = render_report()
    for index, figure in enumerate(report.figures, 1):
        assert f"### Figure {index} — {figure.title}" in report.markdown
