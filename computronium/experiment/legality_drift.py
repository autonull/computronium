"""The two legality homes, measured against each other (TODO128 R3).

``SystemConfig.validate`` is the cell path's evaluator; the constraint
registry's structural void rules are the search space's. R3 collapses them
onto one evaluator, but the collapse is a design decision and not a
mechanical edit: measured 2026-12-09 on the capability freeze's 2,284
pairings, the two homes disagree on **153** (7%) — 4 ``validate``-only
(the raw ``geometry.sequence`` flag the registry cannot read) and 149
registry-only, of which **30 pairings (6 boxes) were actually run** in the
repeat sweep — so changing a verdict there re-classifies measured cells.

The corroborated rules leave this census when ``validate`` adopts them:
the structural half of the temporal-credit contract moved on 2026-12-09
(``sequence_credit_requires_recurrent_geometry``), and the three
measured inert-axis rules moved the census 165 → 153 (goodness × settle,
random projections × layered geometry, NTM × non-digital substrate).

Until that decision lands, this module is the census the round's ratchet
reads: the disagreement may not grow, and a shrink is re-baselined in the
commit that caused it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

__all__ = ["CENSUS_PATH", "Drift", "census", "drift", "probed"]

#: The committed census. ``experiment`` sits two levels below the repo root.
CENSUS_PATH = Path(__file__).resolve().parents[2] / "configs/lab/legality_drift.json"


@dataclass(frozen=True, slots=True)
class Drift:
    """One pairing the two homes answer differently."""

    section: str
    name_a: str
    name_b: str
    validate: str
    registry: str
    rules: tuple[str, ...]

    def row(self) -> str:
        """The canonical line the census hashes."""
        return "|".join((
            self.section,
            self.name_a,
            self.name_b,
            self.validate,
            self.registry,
            ",".join(self.rules),
        ))


def _coordinate(names: Mapping[str, str]):
    from computronium.experiment.schema.coordinate import Coordinate

    return Coordinate(
        substrate=names["substrate"],
        geometry=names["geometry"],
        dynamics=names["dynamics"],
        plasticity=names["plasticity"],
        credit=names["credit"],
        update=names["update"],
        params={},
    )


def drift(payload: Mapping[str, Any] | None = None) -> tuple[Drift, ...]:
    """Every freeze pairing whose ``validate`` and registry verdicts differ.

    The registry side is asked the question the search space asks: the
    structural void rules that read no hyperparameter, evaluated over the
    pairing's own six names with ``DEFAULT_AXES`` elsewhere.
    """
    from computronium.experiment.capability import build, canonical
    from computronium.experiment.legality.dsl import (
        CoordinateContext,
        evaluate,
    )
    from computronium.experiment.legality.engine import void_rules
    from computronium.experiment.schema.coordinate import DEFAULT_AXES
    from computronium.experiment.schema.seed_registries import seed_all_registries

    page: Mapping[str, Any] = (
        json.loads(canonical(build())) if payload is None else payload
    )
    seed_all_registries()
    rules = void_rules()
    defaults = dict(DEFAULT_AXES)
    found: list[Drift] = []
    for section, pair in page["pairings"].items():
        axis_a, axis_b = section.split("|")
        for name_a, row in pair.items():
            for name_b, verdict in row.items():
                if verdict not in {"ok", "illegal"}:
                    continue
                names = dict(defaults)
                names[axis_a] = name_a
                names[axis_b] = name_b
                context = CoordinateContext(_coordinate(names))
                fired = tuple(
                    rule.name for rule in rules if not evaluate(rule.predicate, context)
                )
                registry = "illegal" if fired else "ok"
                if registry != verdict:
                    found.append(
                        Drift(
                            section=section,
                            name_a=name_a,
                            name_b=name_b,
                            validate=verdict,
                            registry=registry,
                            rules=fired,
                        )
                    )
    return tuple(found)


def census(found: Sequence[Drift], pairings: int) -> dict[str, Any]:
    """The census form a round commits: counts, directions, and a hash."""
    direction: dict[str, int] = {}
    by_section: dict[str, int] = {}
    for item in found:
        key = f"validate_{item.validate}"
        direction[key] = direction.get(key, 0) + 1
        by_section[item.section] = by_section.get(item.section, 0) + 1
    lines = sorted(item.row() for item in found)
    return {
        "drift": len(found),
        "pairings": pairings,
        "by_direction": dict(sorted(direction.items())),
        "by_section": dict(sorted(by_section.items())),
        "sha256": hashlib.sha256("\n".join(lines).encode()).hexdigest(),
        "measured": "2026-12-11",
    }


def probed(payload: Mapping[str, Any]) -> int:
    """The number of pairings a census reads: the freeze's verdict rows."""
    return sum(
        1
        for pair in payload["pairings"].values()
        for row in pair.values()
        for verdict in row.values()
        if verdict in {"ok", "illegal"}
    )
