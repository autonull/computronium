"""TODO137 Phase 34 diag: duplicated config-extra helpers.

Duplication census over the acceleration package: the module-level
``_cfg_int`` / ``_cfg_float`` / ``_cfg_str`` helpers (config-taking,
coercive) are byte-identical copies in up to four backend files,
and the nested ``_num`` / ``_text`` closures (dict-taking,
isinstance-filtered) are duplicated inside EqProp's and PC's
``initialize``. After: one shared implementation each in
``kernel_backend.py`` (``cfg_int``/``cfg_float``/``cfg_str`` and
``extra_float``/``extra_str``), per-file copies deleted.
``_render`` in availability/status are different functions (report
vs rung tables) and stay.
"""

from __future__ import annotations

import ast
import collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACC = ROOT / "computronium/acceleration"


def main() -> None:
    by_name: dict[str, list[str]] = collections.defaultdict(list)
    nested = 0
    for f in sorted(ACC.glob("*.py")):
        tree = ast.parse(f.read_text())
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                by_name[node.name].append(f.name)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in {"_num", "_text"}:
                nested += 1
                print(f"nested {node.name}: {f.name}:{node.lineno}")
    for name in (
        "_cfg_int",
        "_cfg_float",
        "_cfg_str",
        "cfg_int",
        "cfg_float",
        "cfg_str",
        "extra_float",
        "extra_str",
    ):
        files = sorted(set(by_name.get(name, [])))
        print(f"{name}: defined in {files}")
    print(f"nested _num/_text defs: {nested}")
    kb = (ACC / "kernel_backend.py").read_text()
    print(
        f"kernel_backend shared helpers present: {kb.count('def cfg_float') + kb.count('def extra_float')}"
    )


if __name__ == "__main__":
    main()
