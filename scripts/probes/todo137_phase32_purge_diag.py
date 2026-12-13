"""TODO137 Phase 32 diag: seam-only update_weights implementations.

Phase 31 deleted the protocol declaration and retained seven
concrete ``update_weights`` implementations (PC/SNN/Hebbian/FF/
PEPITA/MEP/EqProp) as the momentum lock's tested seam. Caller
audit: production calls into those seven are zero (their
``train_step``s apply updates inline via ``heavy_ball``); the only
caller anywhere is the seam test itself. Coverage: every one of
the seven families' reference-parity locks pins momentum=0.9
multi-step trajectories against the composed reference step — the
same buffer arithmetic, end to end.
After: the seven implementations and the seam test deleted; the
momentum lock keeps the TP ``_apply_updates`` case, the bound and
remaining declaration asserts, and the armed-coordinate census.
FA/Backprop ``update_weights`` stay (production self-calls).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARITY_LOCKS = (
    "test_pc_reference_parity_lock.py",
    "test_snn_reference_parity_lock.py",
    "test_hebbian_reference_parity_lock.py",
    "test_ff_reference_parity_lock.py",
    "test_mep_reference_parity_lock.py",
    "test_eqprop_reference_parity_lock.py",
    "test_pepita_reference_parity_lock.py",
)


def main() -> None:
    r = subprocess.run(
        [
            "grep",
            "-rnE",
            r"\.update_weights\(",
            "--include=*.py",
            str(ROOT / "computronium"),
            str(ROOT / "tests"),
        ],
        capture_output=True,
        text=True,
    )
    hits = [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]
    print(f".update_weights( call sites: {len(hits)}")
    for hit in hits:
        print(f"  {hit}")
    for name in PARITY_LOCKS:
        text = (ROOT / "tests/property" / name).read_text()
        print(f"{name}: MOMENTUM=0.9 pinned: {'MOMENTUM = 0.9' in text}")


if __name__ == "__main__":
    main()
