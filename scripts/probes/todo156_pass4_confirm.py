"""Probe: the TODO156 pass 4 direction pairs and confirms.

The initial confirm pass left four search candidates unconfirmed because
their earlier paired common seed pointed against the treatment: diabetes,
dvs_gestures, kmnist and wine. Pass 4 measures one fresh paired seed
(seed 2, L1, 1 epoch) for each, then confirms the three whose direction
check turns positive and the missed digital candidate delayed_cue.

Measured 2026-12-18 (56 rows, 4 left under the 500-row cap):

* delayed_cue ``f555acbe8312`` (update=mean_norm) clears the 2 pp margin:
  effect +0.0612 val_acc, CI [0.0350, 0.0874], p=0.03125, n=6.
* wine ``783d35a30f41`` reads descriptive: effect +0.1065, p=0.0625.
* kmnist ``783d35a30f41`` reads negative at margin: effect +0.0095.
* dvs_gestures ``3fb93c64f5de`` reads descriptive at chance: effect
  +0.0067, reference mean 0.0733 is below the 0.106 pass mark.
* diabetes ``3c0ee708384e`` keeps a negative direction check (paired
  diffs -0.0657 at seed 0 and -0.0854 at seed 2) and is not confirmed.

The probe reads the stored batches and prints the direction checks and
the pass 4 claim rows. No results are written.
"""

from __future__ import annotations

import statistics
import sys
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from computronium.measure import claims  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.measure.batch import scan_batches  # ruff: ignore[module-import-not-at-top-of-file]
from computronium.measure.systems import reference_system  # ruff: ignore[module-import-not-at-top-of-file]

_CANDIDATES = {
    "delayed_cue": "f555acbe8312",
    "diabetes": "3c0ee708384e",
    "dvs_gestures": "3fb93c64f5de",
    "kmnist": "783d35a30f41",
    "wine": "783d35a30f41",
}
_PASS4_CONFIRMS = {
    "todo156-confirm2-dvs_gestures",
    "todo156-confirm2-kmnist",
    "todo156-confirm2-wine",
    "todo156-confirm2-delayed_cue",
}


def _direction_line(first_ok, task: str, prefix: str) -> str:
    reference = reference_system(task, device="cpu")
    ref_hash = reference.cell_key()
    treatment_hash = next(
        key[1] for key in first_ok if key[0] == task and key[1].startswith(prefix)
    )
    common = sorted(
        set(claims._seeds_for(first_ok, task, treatment_hash))  # pyright: ignore[reportPrivateUsage]  # ruff: ignore[private-member-access]
        & set(claims._seeds_for(first_ok, task, ref_hash))  # pyright: ignore[reportPrivateUsage]  # ruff: ignore[private-member-access]
    )
    diffs = claims._diffs_for(  # pyright: ignore[reportPrivateUsage]  # ruff: ignore[private-member-access]
        first_ok, task, treatment_hash, ref_hash, common, metric=None
    )
    mean = statistics.fmean(diffs) if diffs else float("nan")
    verdict = "pass" if diffs and mean > 0 else "fail"
    return (
        f"direction {task:16} {treatment_hash[:12]} "
        f"common={common} diffs={[round(d, 4) for d in diffs]} "
        f"mean={mean:.4f} {verdict}"
    )


def main() -> int:
    ordered = sorted(
        scan_batches(ROOT / "results" / "exp"),
        key=lambda snap: (snap.created, snap.id),
    )
    earlier = [snap for snap in ordered if snap.id not in _PASS4_CONFIRMS]
    first_ok = claims._first_ok(earlier)  # pyright: ignore[reportPrivateUsage]  # ruff: ignore[private-member-access]
    for task, prefix in _CANDIDATES.items():
        print(_direction_line(first_ok, task, prefix))
    for claim in claims.evaluate_claims(ordered):
        batch = str(claim.get("batch"))
        if batch in _PASS4_CONFIRMS:
            print(
                f"confirm {batch} {claim['verdict']} "
                f"effect={float(cast('float', claim['effect'])):.4f} "
                f"ci=[{float(cast('float', claim['lo'])):.4f}, "
                f"{float(cast('float', claim['hi'])):.4f}] "
                f"p={claim['p_value']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
