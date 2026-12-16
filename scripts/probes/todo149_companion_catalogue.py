"""The companion-repaired catalogue covers the active digital primitives (TODO149).

The one-axis star leaves 8 active digital primitives without a legal cell:
diffusion, error_predictive_coding, pc_alm, predictive_settling and
spike_integration dynamics; pc_alm, surrogate and thermodynamic_contrast
credit. Their declared void rules need a companion axis. The companion repair
moves the fewest companion axes, non-substrate axes first in registry order,
and keeps the digital substrate. On digits, 7 unique companion cells cover all
8 primitives.

Measured 2026-12-16: batch ``todo149-companion-digits-explore`` measured the
reference and 7 companion cells at L0, 1 epoch, seed 0, CPU, reference
backend. All 8 rows are ok. The 8 rows are the reference (0.2 s, val_acc
0.375), pc_alm (106.1 s, 0.150), surrogate (1.0 s, 0.331),
thermodynamic_contrast (3.4 s, 0.183), diffusion (3.5 s, 0.086),
error_predictive_coding (0.3 s, 0.128), predictive_settling (23.6 s, 0.175)
and spike_integration (0.8 s, 0.078). The exercise gate reads 318 unique ok
legal cells, covers all 71 axis values and misses 0 of the 64 active digital
primitives. Diffusion and spike_integration sit at chance after one epoch:
that is a rung-1 coordinate row, not a viability claim.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from computronium.experiment.schema.coordinate import (  # ruff: ignore[module-import-not-at-top-of-file]
    DEFAULT_AXES,
    Coordinate,
)
from computronium.measure.batch import scan_batches  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.measure.report import (  # ruff: ignore[module-import-not-at-top-of-file]
    coverage_entries,
    coverage_gate,
)
from computronium.measure.systems import (  # ruff: ignore[module-import-not-at-top-of-file]
    companion_systems,
    refusal_for,
)
from scripts.probes.todo148_digital_exercise import _digital_specs  # ruff: ignore[module-import-not-at-top-of-file]

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.measure.batch import BatchSnapshot


def _active_digital() -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for spec, status in _digital_specs():
        if status != "active":
            continue
        axis = spec.axis.rsplit(".", 1)[-1]
        name = spec.id.rsplit(".", 1)[-1]
        rows.append((spec.id, axis, name))
    return sorted(rows)


def _measured_present(snapshots: Sequence[BatchSnapshot]) -> set[tuple[str, str]]:
    unique: dict[str, tuple[str, dict[str, object]]] = {}
    for snap in snapshots:
        for row in snap.results:
            if row.status != "ok":
                continue
            unique.setdefault(row.system_hash, (row.task, dict(row.system)))
    present: set[tuple[str, str]] = set()
    for task, system in unique.values():
        coordinate = Coordinate.from_dict(system)
        if refusal_for(coordinate, task, device="cpu") is not None:
            continue
        for axis in DEFAULT_AXES:
            present.add((axis, str(getattr(coordinate, axis))))
    return present


def _star_present(entries: Sequence[dict[str, object]]) -> set[tuple[str, str]]:
    present: set[tuple[str, str]] = set()
    for entry in entries:
        system = entry.get("system")
        if not entry.get("legal") or not isinstance(system, dict):
            continue
        for axis in DEFAULT_AXES:
            present.add((axis, str(system.get(axis))))
    return present


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    args = parser.parse_args()
    snapshots = scan_batches(args.results_dir)
    entries = coverage_entries(snapshots)
    gate = coverage_gate(entries)
    star_present = _star_present(entries)
    active = _active_digital()
    missing_star = [
        (axis, name) for _, axis, name in active if (axis, name) not in star_present
    ]
    repairs = (
        companion_systems("digits", targets=missing_star, device="cpu")
        if missing_star
        else []
    )
    present = _measured_present(snapshots)
    missing_measured = [
        primitive for primitive, axis, name in active if (axis, name) not in present
    ]
    print(f"star catalogue: legal {gate['legal_pairs']}, missing {len(missing_star)}")
    print(
        "companion repairs on digits: "
        f"{len(repairs)} unique cells for {len(missing_star)} primitives"
    )
    print(
        "measured legal coverage: "
        f"axis values {len(present)}, missing digital primitives "
        f"{len(missing_measured)}"
    )
    print(
        "exercise gate: "
        f"{gate['passed'] and not missing_measured} (coverage gate {gate['passed']})"
    )
    for primitive in missing_measured:
        print(f"missing: {primitive}")
    if not gate["passed"] or missing_measured:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
