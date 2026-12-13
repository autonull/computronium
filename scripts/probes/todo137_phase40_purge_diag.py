"""TODO137 Phase 40 diag: twin launchers + dead parameter plumbing.

Findings (AST + tree-wide reference census):

- ``fa_batched_outer_triton`` / ``tp_batched_outer_triton`` are
  byte-identical launchers modulo the (P36-deduped) kernel alias. One
  shared ``launch_batched_outer`` in ``grid.py`` (caller-guarded, like the
  kernels it launches); both public wrappers keep their names — parity
  locks monkeypatch them per module.
- TP's convergence plumbing is dead end-to-end: ``initialize`` reads
  ``convergence_threshold``/``convergence_start`` from config into attrs,
  ``_settle_cfg`` passes them to ``_settle_layered``, whose parameters are
  documented "Unused (kept for API compatibility)" on an internal method
  with exactly one caller. Params, cfg keys, config reads, and attrs all
  deleted.
- ``make_factory(extra_params=...)`` is accepted and documented but never
  read — the inner factory forwards ``**extra`` unfiltered regardless.
  22 algorithm factories pass it. Parameter and call-site lines deleted;
  forwarding behavior unchanged.
- Kept: the feedback-projection kernels/launchers (FA vs TP bodies differ
  — loop structure and messages), ``_init_acts`` EqProp/PC (activation
  application differs: module call vs Triton launcher).

After: one batched-outer launcher; no convergence plumbing; no
``extra_params`` parameter or passes.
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
    print(f"post-activation B-check sites: {len(grep('post-activation must have'))}")
    print(f"launch_batched_outer defs: {len(grep('def launch_batched_outer'))}")
    print(
        f"tp convergence plumbing refs: {len(grep('convergence_threshold')) + len(grep('convergence_start'))}"
    )
    print(f"extra_params refs: {len(grep('extra_params'))}")
    print(f"fa_batched_outer_triton refs: {len(grep('fa_batched_outer_triton'))}")
    print(f"tp_batched_outer_triton refs: {len(grep('tp_batched_outer_triton'))}")


if __name__ == "__main__":
    main()
