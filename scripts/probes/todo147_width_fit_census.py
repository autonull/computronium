"""The explicit-width fit and the live legal clusters (TODO147).

Before TODO147, six live legal parameter-variant digits clusters failed
``instrument`` at 0.0 s with ``geometry.hidden_dim`` 1955-3948 and 4-6
layers. ``_fit_geometry`` built the raw width through its budget binary
search, so one attention candidate at hidden_dim 2088 x 6 layers was
~1.25 GB and the host OOM killer took the worker.

After the fix, the same widths fit to hidden_dim 20 (30,310 parameters
for 6 attention layers) in ~0.04 s. Retries under code ``9a64e51a6bd3``
measured ``1f1dbae7f5`` and ``79e86ac57c`` ok; the other four exposed
shape errors (``fb46186dc7``, ``b58d13c6c1``), numerical failures
(``9d0b193a98``; ``23facc1770`` also fails) and a 600 s timeout
(``d54bbfff3e``).

Final failure map: 1,041 clusters = 720 expected, 300 resolved, 21 live
(instrument 11, illegal 3, timeout 3, numerical 2, error 2).
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from computronium.experiment.kernel.compose import compose_configs, geometry_param_count
from computronium.experiment.kernel.evaluate import task_shape
from computronium.experiment.schema.coordinate import Coordinate
from computronium.measure.batch import scan_batches
from computronium.measure.report import _failure_map, coverage_entries

_WIDTH_HASHES = (
    "1f1dbae7f5",
    "fb46186dc7",
    "79e86ac57c",
    "b58d13c6c1",
    "9d0b193a98",
    "d54bbfff3e",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    args = parser.parse_args()
    snapshots = scan_batches(args.results_dir)
    rows = [row for snap in snapshots for row in snap.results]
    entries = coverage_entries(snapshots)
    failures = _failure_map(snapshots, entries)
    states = Counter(str(cluster["state"]) for cluster in failures)
    print(f"failure clusters: {len(failures)}")
    print("states: " + ", ".join(f"{name} {states[name]}" for name in sorted(states)))
    live = [cluster for cluster in failures if cluster["state"] == "live"]
    causes = Counter(str(cluster["cause"]) for cluster in live)
    print(
        "live causes: " + ", ".join(f"{name} {causes[name]}" for name in sorted(causes))
    )
    shape = task_shape("digits", "cpu")
    seen: set[str] = set()
    for row in rows:
        prefix = row.system_hash[:10]
        if prefix not in _WIDTH_HASHES or prefix in seen:
            continue
        seen.add(prefix)
        coordinate = Coordinate.from_dict(dict(row.system))
        requested = coordinate.params.get("geometry.hidden_dim")
        try:
            config = compose_configs(
                coordinate=coordinate,
                geometry={},
                input_shape=shape.input_shape,
                output_dim=shape.output_dim,
                param_budget=50_000,
                task=None,
            )
            fitted = config.geometry.hidden_dims[0]
            count = geometry_param_count(config.geometry)
            print(f"width {prefix}: {requested} -> {fitted} ({count} params)")
        except (ValueError, RuntimeError) as exc:
            print(f"width {prefix}: {requested} refused: {str(exc)[:60]}")


if __name__ == "__main__":
    main()
