"""Probe: what each credit mechanism has measured, by fidelity (read-only).

Decides which mechanism needs a cell and which is already priced. Reads every
corpus store read-only and prints one row per (credit, fidelity): cells, the
best val_acc, and the varied knobs the corpus holds.
"""

import collections
import sys
from pathlib import Path

sys.path.insert(0, "/home/me/computronium")

from computronium.experiment.evidence.store import RecordStore, StoreConfig

ROOT = Path("/home/me/computronium")
paths = sorted((ROOT / "experiments").glob("*.duckdb"))

rows: dict[tuple[str, str], list] = collections.defaultdict(list)
knobs: dict[str, set[str]] = collections.defaultdict(set)

for path in paths:
    try:
        with RecordStore(StoreConfig(path=path, read_only=True)) as store:
            records = list(store.query_records())
    except Exception as exc:
        print(f"unreadable {path.name}: {exc}")
        continue
    for record in records:
        credit = str(record.credit)
        value = record.payload.get("val_acc")
        rows[credit, str(record.schedule.fidelity)].append(float(value or 0.0))
        knobs[credit].update(record.params)

for (credit, fidelity), accs in sorted(rows.items()):
    print(
        f"{credit:22s} {fidelity:3s} cells={len(accs):4d} "
        f"best={max(accs):.4f} mean={sum(accs) / len(accs):.4f}"
    )
print()
for credit, keys in sorted(knobs.items()):
    if credit in {"gradient", "pepita", "target_inversion"}:
        continue
    print(credit, sorted(keys))
