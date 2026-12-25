"""SEC-06: unavailable plasticity capabilities are declared, not silent."""

from __future__ import annotations

from computronium.measure.capabilities import _unavailable


def test_plasticity_capability_gap_is_declared() -> None:
    unavailable = _unavailable()
    assert "plasticity.rule_state" in unavailable
    assert "plasticity.substrate_coupled" in unavailable
