"""TODO137 Phase 29 diag: export-surface alignment + internal constants.

Remainder audit after Phases 21-28 (unused locals, unreachable code,
unimported modules, type aliases, baseline/fixture drift — all
clean except one):
- ``tp_kernels._settle_layered``: loop var ``step`` assigned, never
  loaded (the body uses ``step_size``).
- ``availability.__all__`` omits ``fixtures`` (17 external refs);
  ``kernel_backend.__all__`` omits ``heavy_ball`` /
  ``clip_global_norm`` (33/17 external refs). Sibling modules list
  their equivalents.
- ``coordinate.NULL_PLASTICITY`` and ``status.BENCH_DIR`` are
  public-named but referenced only inside their own module (0
  external refs) — internal constants wearing public names.
After: exports list the externally used names; internal constants
are ``_``-prefixed; the TP loop var is ``_step``.
"""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SYMBOLS = ("NULL_PLASTICITY", "BENCH_DIR", "_NULL_PLASTICITY", "_BENCH_DIR")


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
    for mod_name in ("availability", "kernel_backend"):
        path = ROOT / "computronium/acceleration" / f"{mod_name}.py"
        tree = ast.parse(path.read_text())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets
            ):
                names = [
                    e.value for e in node.value.elts if isinstance(e, ast.Constant)
                ]
                print(f"{mod_name}.__all__: {names}")


if __name__ == "__main__":
    main()
