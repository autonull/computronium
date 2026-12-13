"""TODO137 Phase 31 diag: protocol ``update_weights`` coverage audit.

Same coverage audit as Phase 30, one method down the protocol:
``update_weights`` is implemented by 9 of 12 backend classes (TP
declares at ``_apply_updates`` instead; the bound trio trains
through the pipeline), and polymorphic production calls are zero —
FA and Backprop call it via ``self`` in their own ``train_step``,
and the momentum lock drives the concrete seams of seven families
directly. The declaration overclaims a required surface.
After: ``update_weights`` deleted from the ``KernelBackend``
protocol; all concrete implementations stay (two production
self-calls + the momentum-lock seam). The seven seam-only impls
are retained deliberately: they are the lock's tested surface.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = (
    r"backend\.update_weights\(",
    r"kernel\.update_weights\(",
    r"self\.update_weights\(",
)


def main() -> None:
    for pat in PATTERNS:
        r = subprocess.run(
            [
                "grep",
                "-rnE",
                pat,
                "--include=*.py",
                str(ROOT / "computronium"),
                str(ROOT / "tests"),
            ],
            capture_output=True,
            text=True,
        )
        hits = [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]
        print(f"{pat}: {len(hits)} refs")
        for hit in hits:
            print(f"  {hit}")


if __name__ == "__main__":
    main()
