"""TODO137 Phase 39 diag: duplicated bind/train-step fragments.

Findings (reference census over ``computronium/acceleration/``):

- The geometry activation scan (``for module in getattr(system.geometry,
  "_layers", [])`` → first relu/tanh/silu/gelu class name) is copied into
  five ``_bind_reference`` methods; TP/EqProp/Hebbian/MEP feed the name to
  ``get_activation``, PC stores the name itself. One shared
  ``geometry_activation_name`` in ``kernel_backend``.
- The credit-type guard ``str(getattr(credit_cfg, "credit_type", ""))
  != "<family>"`` repeats in six ``_bind_reference`` methods. Shared
  ``credit_type_is``.
- The class-target idiom ``y.argmax(-1) if y.dim() > 1 else y`` repeats at
  four train-step sites. Shared ``class_target``.
- The accuracy idiom ``(logits.argmax(-1) == target).float().mean().item()``
  repeats at ten train-step sites. Shared ``accuracy_of``.
- Considered and kept: the ``x.to(device=self._device,
  dtype=self._dtype)`` + ``flatten_batch`` pair (14 sites) — two trivial
  calls; a combined helper would need device/dtype plumbing for no
  semantic gain. ``ImplementationSpec`` fields all have readers (the P38
  ``evidence_ids`` was the only dead one).

After: the four fragments are defined once in ``kernel_backend``.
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
    print(f"geometry scan sites: {len(grep('getattr(system.geometry, "_layers"'))}")
    print(f"credit_type guard sites: {len(grep('getattr(credit_cfg, "credit_type"'))}")
    print(
        f"class-target idiom sites: {len(grep('y.argmax(-1) if y.dim() > 1 else y'))}"
    )
    print(
        f"accuracy idiom sites: {len([h for h in grep('.argmax(-1) == ') if 'float().mean()' in h])}"
    )
    kb = (ACC / "kernel_backend.py").read_text()
    helpers = (
        "geometry_activation_name",
        "credit_type_is",
        "class_target",
        "accuracy_of",
    )
    print(f"shared helpers present: {sum(kb.count(f'def {h}') for h in helpers)}/4")


if __name__ == "__main__":
    main()
