"""TODO137 Phase 37 diag: duplicated config extraction + internal constants.

Findings (AST + tree-wide reference census over ``computronium/`` + ``tests/``):

- The ``credit_cfg``/``dynamics_cfg`` two-line extraction
  (``getattr(getattr(system, "credit", None), "config", None)``) is copied
  into seven ``_bind_reference`` methods. One shared pair in
  ``kernel_backend`` (``credit_config``/``dynamics_config``).
- The device/dtype preamble of ``initialize`` (hardware CUDA-or-TRITON →
  ``self._device``/``self._dtype``) is copied into ten backends under three
  spellings. One shared ``device_dtype_of`` in ``kernel_backend``.
- Eight per-module Triton availability flags wear two public naming schemes
  (``TRITON_IMPORTED_*`` / ``HAS_TRITON_*``) with zero external references;
  each is a module-local launcher guard. All become ``_HAS_TRITON`` and
  leave ``__all__``. ``dispatch.PROMOTED_STATUSES`` and
  ``availability.BASELINE_PATH`` likewise: zero external references,
  internal-only → ``_``-prefixed (P29 precedent).
- Kept look-alikes: ``TritonEqPropOps._init_triton`` / ``MEP_TritonOps``
  ``._init_muon`` (called via ``cls.``), ``backends.TRITON_IMPORTED``
  (imported by ``triton_kernels``).

After: extractions defined once; flags ``_HAS_TRITON`` module-local; the two
constants ``_``-prefixed.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACC = ROOT / "computronium/acceleration"

OLD_FLAGS = (
    "TRITON_IMPORTED_FA",
    "TRITON_IMPORTED_TP",
    "TRITON_IMPORTED_PCALM",
    "HAS_TRITON_FF",
    "HAS_TRITON_HEBBIAN",
    "HAS_TRITON_PC",
    "HAS_TRITON_SNN",
)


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
    print(f"credit_cfg extraction lines: {len(grep('getattr(system, "credit"'))}")
    print(f"dynamics_cfg extraction lines: {len(grep('getattr(system, "dynamics"'))}")
    print(
        "hardware->device preamble lines: "
        f"{len(grep('config.hardware in {HardwareTarget')) + len(grep('config.hardware in (HardwareTarget'))}"
    )
    for name in OLD_FLAGS:
        print(f"{name}: {len(grep(name))} refs")
    print(f"_HAS_TRITON defs: {len(grep('_HAS_TRITON ='))}")
    for name in (
        "PROMOTED_STATUSES",
        "_PROMOTED_STATUSES",
        "BASELINE_PATH",
        "_BASELINE_PATH",
    ):
        print(f"{name}: {len(grep(name))} refs")
    kb = (ACC / "kernel_backend.py").read_text()
    print(
        f"kernel_backend helpers: {kb.count('def credit_config') + kb.count('def device_dtype_of')}"
    )
    print(f"cls._init_triton calls: {len(grep('cls._init_triton()'))}")


if __name__ == "__main__":
    main()
