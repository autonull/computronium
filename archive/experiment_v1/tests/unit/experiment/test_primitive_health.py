"""The health artifact survives the done criteria's two runs.

The census and the family cells are two commands. One artifact path let the
family run write six family rows over the 75 census rows the plan cites
(measured 2026-12-04), so the evidence vanished from its own artifact.
"""

from __future__ import annotations

from scripts.probes.primitive_health import _out_path


def test_the_family_cells_do_not_replace_the_census() -> None:
    census = _out_path(())
    families = _out_path(("vision", "graph"))
    assert census.name == "primitive_health.json"
    assert families.name == "family_health.json"
    assert census != families
