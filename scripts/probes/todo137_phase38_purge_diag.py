"""TODO137 Phase 38 diag: raw extra access + flatten idiom + dead spec field.

Findings (AST + tree-wide reference census over ``computronium/`` + ``tests/``):

- Three backends still read ``config.extra`` raw (``float(extra.get(...))``
  with ``# type: ignore[arg-type]``) instead of the P34 shared helpers:
  backprop (5 sites), hebbian (3), snn (4). Migrate to
  ``cfg_str``/``extra_float`` (+ one new filtered ``extra_bool`` for
  backprop's ``train_biases``); the type-ignores die with the copies.
  Producers always write typed values (``coordinate.py`` casts), so the
  filtered semantics match the already-canonical PC/EqProp extractions.
- The flatten idiom ``x.view(x.size(0), -1) if x.dim() > 2`` repeats at 14
  sites in 9 files (block and ternary spellings). One shared
  ``flatten_batch`` in ``kernel_backend``.
- ``ImplementationSpec.evidence_ids`` (under a "# Future hooks" comment) is
  never set or read anywhere in the tree — the only ``evidence_ids``
  occurrence is its declaration. Deleted.
- Kept look-alikes: ``KernelReport.detail`` / ``Regression.was`` /
  ``Regression.detail`` / ``RungStatus.compiles`` — zero *external* readers
  but read in their own files (report rendering, status ``asdict`` tables).

After: raw ``extra.get`` survives only inside the shared helpers;
``flatten_batch`` defined once; ``evidence_ids`` gone.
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
    return [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]


def main() -> None:
    raw = [
        ln
        for ln in grep("extra.get(")
        if "/acceleration/" in ln and "kernel_backend.py" not in ln
    ]
    print(f"raw extra.get sites outside kernel_backend: {len(raw)}")
    for ln in raw:
        print(f"  {ln[:130]}")
    print(
        f"flatten idiom sites: {len(grep('x.view(x.size(0), -1)')) + len(grep('h.view(h.size(0), -1)'))}"
    )
    print(f"evidence_ids refs: {len(grep('evidence_ids'))}")
    kb = (ACC / "kernel_backend.py").read_text()
    print(
        f"shared helpers present: flatten_batch={kb.count('def flatten_batch')} extra_bool={kb.count('def extra_bool')}"
    )
    print(f"Regression.detail own-file reads: {len(grep('regression.detail'))}")


if __name__ == "__main__":
    main()
