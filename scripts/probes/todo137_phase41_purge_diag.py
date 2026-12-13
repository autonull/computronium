"""TODO137 Phase 41 diag: feedforward loop dedup.

Findings (AST statement n-gram census over ``computronium/acceleration/``):

- The feedforward activation loop (``h = layer(h)``; activation between
  layers; collect acts) is copied into six methods: FA ``forward``,
  FF ``_forward_layers``, PEPITA ``_forward_layers``, EqProp
  ``_init_acts``, MEP ``forward``, Hebbian ``forward`` (the last behind a
  vestigial ``hasattr(self, "_activation")`` guard — ``__init__`` always
  defines it). One shared ``forward_acts`` in ``kernel_backend`` taking
  the layer stack and activation explicitly.
- Kept variants: Backprop ``forward`` (collects pre/post separately), PC
  ``_init_acts`` (Triton launcher per layer), SNN/TP settle loops.
- Considered and kept: the shared ``_momentum``/``_velocity``/
  ``_grad_clip``/``_reference_aligned`` window in several ``initialize``
  methods — four trivial assignments interleaved with per-backend fields
  (and ``_lr`` vs ``_learning_rate`` naming divergence); a base helper
  would not reduce net lines honestly. FF/PC ``_train_step_reference``
  shared windows are frontier fragments of different maths.
- ``ParityTolerance`` fields verified alive (read in ``parity.py``
  gates); no dead locals anywhere in the package.

After: the loop is defined once in ``kernel_backend``.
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
    return [
        ln
        for ln in r.stdout.splitlines()
        if "scripts/probes" not in ln and "/acceleration/" in ln
    ]


def main() -> None:
    print(f"enumerate(self._layers) sites: {len(grep('enumerate(self._layers)'))}")
    print(
        f"enumerate(self._transition_modules) sites: {len(grep('enumerate(self._transition_modules)'))}"
    )
    print(
        f"hasattr _activation guard sites: {len(grep('hasattr(self, "_activation")'))}"
    )
    kb = (ACC / "kernel_backend.py").read_text()
    print(f"forward_acts defs: {kb.count('def forward_acts')}")


if __name__ == "__main__":
    main()
