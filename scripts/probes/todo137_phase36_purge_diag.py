"""TODO137 Phase 36 diag: dead seam + duplicated backend bind/plain-stack/kernel.

Findings (AST + tree-wide reference census over ``computronium/`` + ``tests/``):

- ``MEPKernelBackend._apply_gradient`` has zero callers tree-wide; the live
  pair ``_apply_weight_grads`` / ``_apply_bias_grads`` superseded it (and it
  applied ``add_`` where the pair subtracts).
- ``_plain_stack_ok`` is byte-identical in EqProp and SNN backends.
- ``bind_system`` is the same five lines in six backends (FA, FF, PEPITA,
  Hebbian, PC, SNN) and the same shape with a different layers attribute in
  TP (``_forward_layers``) and MEP (``_transition_modules``); EqProp adds
  device/dtype capture. One shared base in ``kernel_backend`` owns it.
- ``_fa_batched_outer_kernel`` and ``_tp_batched_outer_kernel`` are
  byte-identical Triton kernels; one definition moves to ``grid.py`` and
  both modules alias it (census paths unchanged).
- Kept look-alike: ``LinearView.source`` reads zero via attribute syntax but
  is read via ``getattr(layer, "source", None)`` in FA's ``_bind_reference``.

After: dead seam deleted; ``plain_stack_ok`` shared; bind_system defined
once; one ``batched_outer_kernel`` definition in ``grid.py``.
"""

from __future__ import annotations

import ast
import collections
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACC = ROOT / "computronium/acceleration"


def grep(pat: str) -> list[str]:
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
    return [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]


def main() -> None:
    print(f"MEP _apply_gradient refs: {len(grep(r'_apply_gradient'))}")
    for pat in ("_plain_stack_ok", "plain_stack_ok"):
        print(f"{pat} refs: {len(grep(pat))}")
    bind: collections.Counter[str] = collections.Counter()
    for f in sorted(ACC.glob("*.py")):
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for m in node.body:
                    if isinstance(m, ast.FunctionDef) and m.name == "bind_system":
                        bind[f.name] += 1
    print(f"bind_system definitions: {dict(bind)}")
    kb = (ACC / "kernel_backend.py").read_text()
    print(f"kernel_backend._LinearBoundBackend: {'class _LinearBoundBackend' in kb}")
    for f in sorted(ACC.glob("*.py")):
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.FunctionDef)
                and "batched_outer_kernel" in node.name
            ):
                seg = ast.get_source_segment(f.read_text(), node) or ""
                print(
                    f"batched_outer def: {f.name}:{node.lineno} {node.name} ({len(seg.splitlines())} lines)"
                )
    print(
        f"grid.batched_outer_kernel defs: {(ACC / 'grid.py').read_text().count('def batched_outer_kernel')}"
    )
    print("LinearView.source getattr reads:")
    for i, ln in enumerate((ACC / "fa_kernels.py").read_text().splitlines(), 1):
        if 'getattr(layer, "source"' in ln:
            print(f"  fa_kernels.py:{i}: {ln.strip()}")


if __name__ == "__main__":
    main()
