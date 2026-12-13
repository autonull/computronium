"""TODO137 Phase 28 diag: dead dual-threaded config/rung fields.

Two fields are written but never read by production:
- ``KernelConfig.beta``: ``kernel_config_of`` sets both the field
  and ``extra["beta"]``; backends read beta from ``extra`` (TP's
  ``_cfg_float(config, "beta", ...)``) or from the bound system's
  dynamics/credit configs at bind — never ``config.beta``. The
  only reader is the MEP parity lock's threading assert.
- ``SelectedRung.entrypoint``: a pure mirror of
  ``spec.reference_entrypoint`` / ``spec.kernel_entrypoint`` set by
  the two builders; production reads ``rung``/``technology``/
  ``promoted``, never ``entrypoint`` (one ladder-status assert).
After: both fields deleted; beta threads via ``extra`` only, and
the ladder test asserts resolution without the mirror.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = (
    r"config\.beta\b",
    r"\.entrypoint\b",
)


def main() -> None:
    for pat in PATTERNS:
        r = subprocess.run(
            [
                "grep",
                "-rn",
                pat,
                "--include=*.py",
                str(ROOT / "computronium/acceleration"),
                str(ROOT / "computronium/experiment"),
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
