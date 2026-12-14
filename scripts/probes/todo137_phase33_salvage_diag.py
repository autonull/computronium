"""TODO137 Phase 33 diag: salvage audit over Phases 21-32 deletions.

Verifies the register in ``docs/archive/todo137_phases21_32_deleted/``:
every deleted symbol is absent from the live acceleration tree, the
archive snapshots exist for every file touched in Phases 21-32, and
the named live twins still exist (heavy_ball inline use,
SettleTelemetry, tl.load inline, substrate crossbar).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "96d69d6f"
DELETED_DEFS = (
    "contrastive_delta",
    "contrastive_hebbian_update",
    "stdp_update",
    "load_2d",
    "infer_algorithm_family",
    "list_by_axis",
    "triton_kernel_regime",
    "get_memory_stats",
)


def main() -> None:
    acc = ROOT / "computronium/acceleration"
    live = "\n".join(f.read_text() for f in sorted(acc.glob("*.py")))
    for name in DELETED_DEFS:
        print(f"def {name} in live accel tree: {f'def {name}' in live}")
    snaps = sorted(
        (ROOT / "docs/archive/todo137_phases21_32_deleted/snapshots").glob("*.txt")
    )
    print(f"snapshots: {len(snaps)}")
    r = subprocess.run(
        ["git", "diff", "--name-only", f"{BASE}..HEAD", "--", "computronium", "tests"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    touched = [ln for ln in r.stdout.splitlines() if ln]
    missing = [
        p
        for p in touched
        if not (
            ROOT
            / "docs/archive/todo137_phases21_32_deleted/snapshots"
            / f"{p.replace('/', '_')}.txt"
        ).exists()
    ]
    print(f"touched files: {len(touched)}; missing snapshots: {missing}")
    twins = {
        "heavy_ball inline (eqprop)": "heavy_ball("
        in (acc / "eqprop_kernel_backend.py").read_text(),
        "SettleTelemetry ontology": "class SettleTelemetry"
        in (ROOT / "computronium/core/local_learning/settling.py").read_text(),
        "tl.load inline (fa)": "tl.load(" in (acc / "fa_kernels.py").read_text(),
        "crossbar substrate": "Memristive crossbar emulation"
        in (ROOT / "computronium/core/substrates/adapters.py").read_text(),
    }
    for name, ok in twins.items():
        print(f"twin {name}: {ok}")


if __name__ == "__main__":
    main()
