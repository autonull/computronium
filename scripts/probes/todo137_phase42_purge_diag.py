"""TODO137 Phase 42 diag: dead register_module parameter.

Findings (AST + tree-wide reference census):

- ``registry.register_module(module_name, docstring, ...)`` never reads
  ``docstring`` in its body (exports are built from the submodule imports
  only). All 21 algorithm ``__init__.py`` callers pass ``__doc__`` — 20 of
  them a literal "No docstring." placeholder. Same dead-parameter class as
  P40's ``extra_params``: parameter, docstring entry, and the 21 call-site
  lines deleted.
- Extra-key flow audit (``kernel_config_of`` writes vs backend reads):
  clean — every written key is read; read-only keys (``activation``,
  ``lr``, ``step_size``, ``spike_threshold``) are deliberate override
  channels exercised by tests and defaulted in production, with bound
  ``_bind_reference`` adoption overriding them on aligned cells.
- Considered and kept: the ~52 ``float/int(getattr(cfg, ...))`` config-
  object extractions in ``_bind_reference`` methods. The config *objects*
  are already fetched centrally (P37 ``credit_config``/``dynamics_config``);
  per-key defaults are each backend's own vocabulary, and a ``float_of``
  rename would add indirection without semantic centralization (the
  ``or``-guarded producer sites in ``coordinate.py`` also differ).
  ``pcalm_kernels._TritonKernel.__getitem__`` is a TYPE_CHECKING protocol
  stub — correctly unused.

After: no ``docstring`` parameter on ``register_module``; no ``__doc__``
arguments at its call sites.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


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
    print(f"register_module docstring param refs: {len(grep('docstring: str'))}")
    inits = list((ROOT / "computronium/algorithms").glob("*/__init__.py"))
    passes = sum(f.read_text().count("        __doc__,\n") for f in inits)
    print(f"algorithms __init__ __doc__ pass lines: {passes}")
    reg = (ROOT / "computronium/acceleration/registry.py").read_text()
    print(
        f"def register_module signature has docstring: {'docstring: str' in reg.split(') ->')[0]}"
    )


if __name__ == "__main__":
    main()
