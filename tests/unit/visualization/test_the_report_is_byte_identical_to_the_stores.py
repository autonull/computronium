"""Lock W0: the report is byte-identical when rendered from the same stores.

The page is a deterministic query: two renders from one unchanged store
produce the same report and the same figure bytes. A timestamp in the page
is the defect this lock names.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from computronium.visualization.lab_report import LabReport

    Render = Callable[[str], LabReport]


pytestmark = pytest.mark.timeout(300)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_report_is_byte_identical_to_the_stores(render_report: Render) -> None:
    first = render_report("first")
    second = render_report("second")
    assert first.markdown.encode() == second.markdown.encode()
    assert [figure.filename for figure in first.figures] == [
        figure.filename for figure in second.figures
    ]
    for first_figure, second_figure in zip(first.figures, second.figures, strict=True):
        first_png = first.path.parent / first_figure.filename
        second_png = second.path.parent / second_figure.filename
        assert _sha(first_png) == _sha(second_png)
