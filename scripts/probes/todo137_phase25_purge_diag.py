"""TODO137 Phase 25 diag: zero-reader KernelBackend protocol fields.

Attribute audit over the ``KernelBackend`` protocol: eight declared
fields have no production reader (qualified ``.field`` reads and
string/getattr references tree-wide, probes excluded) —
``supported_dtypes``, ``supports_autograd``, ``requires_settle``,
``memory_complexity``, ``complexity_verified``, ``available``,
``unavailable_reason``, ``locality_level``. Backend-level
``available``/``unavailable_reason`` are read only by the truth lock
(spec-level ``available`` on ``ImplementationSpec`` is a different
class and stays). ``supports_momentum`` is live via
``getattr(backend, "supports_momentum", False)`` in the attach gate
and stays. ``LocalityLevel`` is referenced only as the values of
the deleted ``locality_level`` field, so the enum goes with it.
After: protocol declares ``name`` + ``supports_momentum`` only.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIELDS = (
    "supported_dtypes",
    "supports_autograd",
    "requires_settle",
    "memory_complexity",
    "complexity_verified",
    "locality_level",
)


def main() -> None:
    for field in FIELDS:
        r = subprocess.run(
            [
                "grep",
                "-rn",
                rf"\.{field}\b",
                "--include=*.py",
                str(ROOT / "computronium"),
                str(ROOT / "tests"),
            ],
            capture_output=True,
            text=True,
        )
        hits = [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]
        print(f".{field}: {len(hits)} refs")
    for pat in (r"LocalityLevel", r"supports_momentum"):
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


if __name__ == "__main__":
    main()
