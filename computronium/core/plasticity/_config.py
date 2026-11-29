"""Typed access to ``PlasticityConfig.consolidation_config``.

The bag is ``dict[str, object]`` because different plasticity families carry
different knobs. Each call site supplies the default whose type is the knob's
contract, so the helper narrows the read without changing runtime behavior.
"""

from __future__ import annotations

from typing import cast


def knob[T](consolidation: dict[str, object], key: str, default: T) -> T:
    """Read a consolidation knob, trusting its declared default's type."""
    return cast("T", consolidation.get(key, default))
