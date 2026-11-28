"""W94: one SEC rung on the layered tile's input compression.

The layered tile at the L0 vision box built a square 784 -> 784 input
projection, so its floor was 628,280 parameters at every ceiling. The
compression derives a narrower projection from the ceiling: the 150,000 box
builds 784 -> 184 and 148,496 parameters.

Measured 2026-11-28 on this host, with ``deterministic: true`` and the
committed ``configs/tile_cell.yaml``:

| Rung | Batches | Params | val_acc | Loss | Cell |
|---|---:|---:|---:|---:|---:|
| 0 | 1 | 149,297 | 0.1250 | 2.3533 | 0.04 s |
| 1 | 5 | 149,297 | 0.1187 | 2.3161 | 0.18 s |

The rung-1 cell passed its bar (0.1060), so rung 2 was not run: the decision
was not ambiguous. The one-epoch cell is recorded here, not in the fast tier;
``tests/acceptance/test_tile_compression_lock.py`` holds the rung-0 contract.

Run::

    uv run python scripts/probes/todo109_w94_tile_compression.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import yaml

from computronium.experiment.evidence import RecordStore, StoreConfig
from computronium.experiment.surface import cli

REPO_ROOT = Path(__file__).resolve().parents[2]
CELL_SPEC = REPO_ROOT / "configs" / "tile_cell.yaml"


def _run(batch_limit: int, directory: Path) -> dict[str, object]:
    spec = yaml.safe_load(CELL_SPEC.read_text(encoding="utf-8"))
    spec["batch_limit"] = batch_limit
    path = directory / f"tile_batch_{batch_limit}.yaml"
    path.write_text(yaml.safe_dump(spec), encoding="utf-8")
    store = directory / f"tile_batch_{batch_limit}.duckdb"
    code = cli.main([
        "run",
        "--spec",
        str(path),
        "--store",
        str(store),
        "--device",
        "cpu",
        "--max-workers",
        "1",
    ])
    if code != 0:
        msg = f"tile run with batch_limit={batch_limit} exited {code}"
        raise SystemExit(msg)
    with RecordStore(StoreConfig(path=store, read_only=True)) as reader:
        record = reader.query_records(run_id=reader.latest_run_id())[0]
    payload = record.payload
    return {
        "params": payload["param_count"],
        "val_acc": payload["accuracy"],
        "loss": payload["loss"],
        "walltime": payload["walltime_s"],
    }


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        for rung, batches in ((0, 1), (1, 5)):
            result = _run(batches, directory)
            print(
                f"rung {rung}: batches={batches} params={result['params']} "
                f"val_acc={result['val_acc']:.4f} loss={result['loss']:.4f} "
                f"pipeline={result['walltime']:.2f}s"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
