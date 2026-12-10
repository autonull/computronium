"""TODO123 P3: export the belief-grade claim to the CEEC ledger.

The loop's own export runs inside the loop; this probe is the claim path's
export, and it reads the achieved seeds (X12): the L2 claim's five paired
cells are five seeds at ``n_seeds=1``. The repo ledger is ``ceec/``; the
standalone package's ledger is a different file and is not the target.

Run::

    uv run python scripts/probes/todo123_ceec.py
    uv run ceec audit
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from computronium.experiment.evidence.ceec_export import export_claims_to_ceec

from computronium.experiment.evidence.store import RecordStore, StoreConfig

__all__ = ["main"]

ROOT: Final = Path(__file__).resolve().parents[2]
STORE: Final = ROOT / "experiments" / "sec_claims.duckdb"
LEDGER: Final = ROOT / "ceec" / "ceec.sqlite3"
ARTIFACTS: Final = ROOT / "ceec" / "artifacts"


def main() -> int:
    with RecordStore(StoreConfig(path=STORE)) as store:
        run_id = store.latest_run_id()
        if run_id is None:
            print("no run in the claim store")
            return 1
        link = export_claims_to_ceec(
            store,
            run_id,
            ceec_ledger_path=LEDGER,
            ceec_artifacts_dir=ARTIFACTS,
        )
        print(f"run {run_id}")
        print(f"ceec link: {link or 'refused (no claim-eligible record)'}")
    return 0 if link else 1


if __name__ == "__main__":
    raise SystemExit(main())
