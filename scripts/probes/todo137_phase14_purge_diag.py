"""TODO137 Phase 14 diag: uncalled contrastive-primitives twins disposition.

Before: seven torch twins in ``acceleration/contrastive_primitives.py``
(lif_step, phase_encode, conductance_matmul, forward_forward_goodness,
pepita_error_modulation, target_propagation_target,
predictive_coding_inference_step) with no caller — the defect-audit
census rows Phase 13 left at 7. Their maths lives in the bound steps
(Phase 12 counting locks). After: twins deleted, census empty, module
keeps the five called primitives.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAMES = (
    "lif_step",
    "phase_encode",
    "conductance_matmul",
    "forward_forward_goodness",
    "pepita_error_modulation",
    "target_propagation_target",
    "predictive_coding_inference_step",
)


def main() -> None:
    for name in NAMES:
        r = subprocess.run(
            [
                "grep",
                "-rn",
                rf"\b{name}\b",
                "--include=*.py",
                str(ROOT / "computronium"),
                str(ROOT / "tests"),
            ],
            capture_output=True,
            text=True,
        )
        hits = [
            ln
            for ln in r.stdout.splitlines()
            if "test_defect_class_audit" not in ln
            and not ln.startswith(
                str(ROOT / "computronium/acceleration/contrastive_primitives.py")
            )
        ]
        print(f"{name}: {len(hits)} refs outside definition/audit")
        for h in hits[:4]:
            print(f"  {h[len(str(ROOT)) + 1 :]}")
    import computronium.acceleration.contrastive_primitives as cp

    print(f"module exports: {sorted(cp.__all__)}")
    import computronium.acceleration as acc

    print(
        f"acceleration import ok; registry families: {len(acc.KernelRegistry._backends)}"
    )


if __name__ == "__main__":
    main()
