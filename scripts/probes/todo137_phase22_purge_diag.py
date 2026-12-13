"""TODO137 Phase 22 diag: KernelRegistry reader surface.

Method-level audit over the acceleration package found every public
method live except three ``KernelRegistry`` readers kept by Phase 18:
``has`` and ``list_all`` have zero callers anywhere, and ``list_for``
has exactly one (a test). The registry's actual consumers read
``_backends`` directly (truth lock, defect audit, conftest) and
``register`` is the only production call.
After: ``KernelRegistry`` is ``register`` over ``_backends``; the one
test caller enumerates ``_backends`` like the other three sites.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = (
    r"KernelRegistry\.has\b",
    r"KernelRegistry\.list_for\b",
    r"KernelRegistry\.list_all\b",
    r"KernelRegistry\._backends\b",
    r"KernelRegistry\.register\b",
)


def main() -> None:
    for pat in PATTERNS:
        r = subprocess.run(
            [
                "grep",
                "-rn",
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
