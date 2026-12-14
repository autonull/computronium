"""Phase 12 diag (TODO137): unwired standalone triton launchers.

For every module-level ``@triton.jit`` kernel in the acceleration
``*_kernels.py`` census modules, report its size and where it is
referenced: production code (``computronium/``), tests, or nowhere
outside its own module. A kernel is "wired" when a production caller
reaches it without going through the availability census fixtures.

Run: uv run python scripts/probes/todo137_phase12_launcher_diag.py
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULES = (
    "computronium/acceleration/fa_kernels.py",
    "computronium/acceleration/ff_kernels.py",
    "computronium/acceleration/hebbian_kernels.py",
    "computronium/acceleration/pcalm_kernels.py",
    "computronium/acceleration/pc_kernels.py",
    "computronium/acceleration/snn_kernels.py",
    "computronium/acceleration/tile_kernels.py",
    "computronium/acceleration/tp_kernels.py",
    "computronium/acceleration/triton_kernels.py",
    "computronium/core/substrates/complex_substrate.py",
)


def _corpus(dirs: tuple[str, ...], exclude: tuple[str, ...]) -> dict[str, str]:
    corpus: dict[str, str] = {}
    for d in dirs:
        for path in sorted((ROOT / d).rglob("*.py")):
            rel = str(path.relative_to(ROOT))
            if rel in exclude:
                continue
            corpus[rel] = path.read_text(encoding="utf-8")
    return corpus


def _refs(name: str, corpus: dict[str, str], own: str) -> list[str]:
    pat = re.compile(rf"\b{re.escape(name)}\b")
    return sorted(
        rel for rel, text in corpus.items() if rel != own and pat.search(text)
    )


def main() -> None:
    prod = _corpus(("computronium",), ("computronium/acceleration/availability.py",))
    tests = _corpus(("tests",), ())
    total_lines = 0
    for rel in MODULES:
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        kernels = [
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and any("triton.jit" in ast.unparse(d) for d in node.decorator_list)
        ]
        # class-nested kernels (built lazily) count too
        nested = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
            and node not in kernels
            and any("triton.jit" in ast.unparse(d) for d in node.decorator_list)
        ]
        print(f"== {rel}")
        for node in sorted([*kernels, *nested], key=lambda n: n.lineno):
            span = node.end_lineno - node.lineno + 1
            total_lines += span
            p = _refs(node.name, prod, rel)
            t = _refs(node.name, tests, rel)
            where = "PROD" if p else ("test-only" if t else "NOWHERE")
            print(f"  {node.name} ({span} lines, @{node.lineno}): {where}")
            for hit in p:
                print(f"      prod: {hit}")
            for hit in t[:3]:
                print(f"      test: {hit}")
    print(f"\ntotal @triton.jit body lines: {total_lines}")


if __name__ == "__main__":
    main()
