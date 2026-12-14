"""TODO137 Phase 30 diag: protocol ``backward`` coverage audit.

Method-coverage scan over every backend class: ``backward`` is
implemented only by ``BackpropKernelBackend`` (11 of 12 backend
classes lack it), and its only production caller is Backprop's own
``train_step`` via ``self.backward`` — no polymorphic
``backend.backward(...)`` call exists in production (the defect
audit calls the concrete Backprop method). The protocol therefore
overclaims a surface the family does not implement.
After: ``backward`` deleted from the ``KernelBackend`` protocol;
Backprop's concrete method stays (live internal + audit lock).
``forward`` stays declared despite the bound trio lacking it: the
attach gate calls it polymorphically (inside its try/except), so
it is a live gate surface, not a dead declaration.
"""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACC = ROOT / "computronium/acceleration"
PROTOCOL_METHODS = (
    "initialize",
    "bind_system",
    "train_step",
    "forward",
    "backward",
    "update_weights",
)


def main() -> None:
    classes: dict[str, tuple[str, set[str]]] = {}
    for f in sorted(ACC.glob("*.py")):
        tree = ast.parse(f.read_text())
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name != "KernelBackend":
                methods = {
                    i.name
                    for i in node.body
                    if isinstance(i, (ast.FunctionDef, ast.AsyncFunctionDef))
                }
                if methods & set(PROTOCOL_METHODS):
                    classes[node.name] = (f.name, methods)
    for method in PROTOCOL_METHODS:
        impls = [name for name, (_, m) in sorted(classes.items()) if method in m]
        print(f"{method}: direct impls {len(impls)} {impls}")
    r = subprocess.run(
        [
            "grep",
            "-rn",
            r"backend\.backward(\|kernel\.backward(",
            "--include=*.py",
            str(ROOT / "computronium"),
        ],
        capture_output=True,
        text=True,
    )
    hits = [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]
    print(f"polymorphic backend.backward calls: {len(hits)}")
    for hit in hits:
        print(f"  {hit}")


if __name__ == "__main__":
    main()
