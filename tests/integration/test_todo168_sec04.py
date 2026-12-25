"""SEC-04: low primitives pass the rung-0 wired check."""

from __future__ import annotations

from computronium.experiment.schema.coordinate import Coordinate
from computronium.measure.batch import scan_batches
from computronium.measure.runner import starts_up

SUSPECTS = (
    "tile",
    "energy_minimization",
    "ntm",
    "forward_tangent",
    "local_goodness",
    "random_projections",
)


def test_low_primitives_wired_check() -> None:
    seen = dict.fromkeys(SUSPECTS, 0)
    for snap in scan_batches("results/exp"):
        for row in snap.results:
            if row.status != "ok":
                continue
            for axis in (
                "geometry",
                "dynamics",
                "credit",
                "update",
                "substrate",
                "plasticity",
            ):
                value = row.system.get(axis)
                if (
                    value in seen
                    and starts_up(row, Coordinate.from_dict(dict(row.system)))[0]
                ):
                    seen[value] += 1
    assert all(count > 0 for count in seen.values()), seen
