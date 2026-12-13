"""TODO137 Phase 21 diag: isolated dead public surface in acceleration.

Before: seven module-level functions and one private helper in the
acceleration package have no caller outside their defining module and
no internal caller either (or, for ``contrastive_delta``, their only
caller is itself dead): ``contrastive_delta`` /
``contrastive_hebbian_update`` / ``stdp_update``
(``contrastive_primitives.py``), ``load_2d`` (``grid.py``),
``infer_algorithm_family`` (``kernel_backend.py``), ``list_by_axis``
(``registry.py``), ``triton_kernel_regime`` (``triton_launch.py``),
``_compile_states`` (``status.py``). Live look-alikes kept: the
P12-wired ``*_triton`` launchers (called by their bound backends in
the same module), ``activation_name`` (called by
``activation_derivative``), ``pcalm_settle_loop`` (compiled and used
by the PCALM dynamics), and the availability/status/matrix CLI
chains (live via ``main``).
After: zero references in ``computronium/`` + ``tests/``.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SYMBOLS = (
    "contrastive_delta",
    "contrastive_hebbian_update",
    "stdp_update",
    "load_2d",
    "infer_algorithm_family",
    "list_by_axis",
    "triton_kernel_regime",
    "_compile_states",
)


def main() -> None:
    for sym in SYMBOLS:
        r = subprocess.run(
            [
                "grep",
                "-rn",
                rf"\b{sym}\b",
                "--include=*.py",
                str(ROOT / "computronium"),
                str(ROOT / "tests"),
            ],
            capture_output=True,
            text=True,
        )
        hits = [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]
        print(f"{sym}: {len(hits)} refs")
        for hit in hits:
            print(f"  {hit}")


if __name__ == "__main__":
    main()
