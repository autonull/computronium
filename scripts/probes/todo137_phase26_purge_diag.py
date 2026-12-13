"""TODO137 Phase 26 diag: dead config fields and dead instance stores.

Three dead surfaces in the acceleration package:
- ``KernelConfig`` fields ``gamma`` / ``spectral_norm`` /
  ``use_autograd``: no construction site (production or test) passes
  them, ``kernel_config_of`` never sets them, and no backend reads
  ``config.<field>`` (the one ``.spectral_norm`` hit in the package
  is an import line).
- ``self._config`` stores in nine backend files (bound, eqprop, fa,
  ff x2, hebbian, mep, pc, snn, tp): assigned in ``__init__`` and
  ``initialize``, never loaded (AST Load scan per file; backprop is
  the exception — it reads ``self._config.extra`` and keeps it).
- SNN ``self._num_steps`` (assigned twice, read never) and
  ``LinearView.in_features`` / ``out_features`` (slots no consumer
  reads in any form; ``source`` stays — FA's bind reads it via
  ``getattr(layer, "source", None)``, caught by the parity lock).
After: zero references in ``computronium/acceleration`` + ``tests``.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = (
    r"\.use_autograd\b",
    r"config\.gamma\b",
    r"config\.spectral_norm\b",
    r"self\._num_steps\b",
    r"view\.source\b|layer\.source\b",
)


def main() -> None:
    for pat in PATTERNS:
        r = subprocess.run(
            [
                "grep",
                "-rn",
                pat,
                "--include=*.py",
                str(ROOT / "computronium" / "acceleration"),
                str(ROOT / "tests"),
            ],
            capture_output=True,
            text=True,
        )
        hits = [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]
        print(f"{pat}: {len(hits)} refs")
        for hit in hits:
            print(f"  {hit}")
    import ast

    acc = ROOT / "computronium/acceleration"
    probe_files = [
        *sorted(acc.glob("*_kernels.py")),
        acc / "eqprop_kernel_backend.py",
        acc / "bound_backends.py",
    ]
    for f in probe_files:
        tree = ast.parse(f.read_text())
        loads = sum(
            1
            for n in ast.walk(tree)
            if isinstance(n, ast.Attribute)
            and isinstance(n.value, ast.Name)
            and n.value.id == "self"
            and n.attr == "_config"
            and isinstance(n.ctx, ast.Load)
        )
        print(f"{f.name}: self._config loads={loads}")


if __name__ == "__main__":
    main()
