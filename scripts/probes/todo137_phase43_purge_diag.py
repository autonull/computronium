"""TODO137 Phase 43 diag: bound-guard duplication + stale docstring.

Findings (tree-wide census over ``computronium/acceleration/``):

- The aligned guard (``if not self._reference_aligned: raise RuntimeError(
  "<Cls> is not bound to an aligned system; call bind_system(system)
  first")``) is copied at 14 sites across the nine ``_LinearBoundBackend``
  subclasses, and the layers guard (``if not self._layers: raise ...``) at
  4 more (FA/FF/PEPITA/Hebbian forwards). Both become
  ``_require_aligned()`` / ``_require_bound()`` on the shared base, with
  the class name interpolated via ``type(self).__name__`` (the form
  ``bound_backends`` already uses). Backprop keeps its own
  ``_require_bound`` (not a base subclass) with the same interpolation.
- ``kernel_backend``'s module docstring names a binding table that no
  longer exists (``computronium.acceleration.families.BINDINGS`` applied
  by ``families.register_all`` — neither module nor function exists).
  Registration actually lives in ``acceleration/__init__.py``'s
  ``_register_standard_kernels`` explicit table. Docstring corrected.

After: guard bodies defined once per base; hardcoded class names gone
from guard messages; docstring names the real registration site.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACC = ROOT / "computronium/acceleration"


def grep(pat: str) -> list[str]:
    r = subprocess.run(
        [
            "grep",
            "-rn",
            "-F",
            pat,
            "--include=*.py",
            str(ROOT / "computronium"),
            str(ROOT / "tests"),
        ],
        capture_output=True,
        text=True,
    )
    return [
        ln
        for ln in r.stdout.splitlines()
        if "scripts/probes" not in ln and "/acceleration/" in ln
    ]


def main() -> None:
    print(f"aligned-guard sites: {len(grep('is not bound to an aligned system'))}")
    print(f"layers-guard sites: {len(grep('is not bound to a system;'))}")
    print(f"_require_aligned calls: {len(grep('self._require_aligned()'))}")
    kb = (ACC / "kernel_backend.py").read_text()
    print(f"stale families.BINDINGS doc refs: {kb.count('families.BINDINGS')}")
    print(f"base _require_bound defs: {kb.count('def _require_bound')}")


if __name__ == "__main__":
    main()
