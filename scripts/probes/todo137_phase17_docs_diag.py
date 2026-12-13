"""TODO137 Phase 17 diag: stale-surface prose in kernel docs.

Counts mentions of deleted surfaces (TODO137 P10-P16) in the three
hand-maintained docs that describe the acceleration layer:
``docs/kernel_backend_guide.md`` (protocol prose),
``docs/api/acceleration.md`` (family feature lists), and
``docs/readme/acceleration.md`` (module table, README source).
After: zero hits; guide rewritten to the bound-only protocol both
copies byte-identical; README regenerated from the readme source.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = (
    "docs/kernel_backend_guide.md",
    "docs/api/acceleration.md",
    "docs/readme/acceleration.md",
)
TERMS = (
    "kernel_train_step",
    "dispatch_train_step",
    "set_model_ref",
    "_run_kernel_train_step",
    "_resolve_model_activation",
    "get_algorithm_kernels",
    "TileKernelBackend",
    "Dion",
    "Fisher",
    "3-factor",
    "Oja",
    "test_family_kernel_parity",
    "test_kernel_accuracy_parity",
    "test_mep_backend_triton",
    "settle_manual_o1",
)


def main() -> None:
    total = 0
    for rel in DOCS:
        lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
        # Deletion/negation notices spanning lines ("… were deleted in P12:\n"
        # "no bound-step counterpart… (the Fisher form…)") are the correction,
        # not a claim: drop hits whose line or two predecessors carry one.
        live = [
            ln
            for idx, ln in enumerate(lines)
            if not any(
                "delet" in prev.lower() or "there is no" in prev.lower()
                for prev in lines[max(0, idx - 2) : idx + 1]
            )
        ]
        hits = {t: sum(t in ln for ln in live) for t in TERMS}
        hits = {t: c for t, c in hits.items() if c}
        total += sum(hits.values())
        print(f"{rel}: {sum(hits.values())} stale-term hits {hits}")
    print(f"total: {total}")
    a = (ROOT / "docs/kernel_backend_guide.md").read_bytes()
    b = (ROOT / "docs/api/kernel_backend_guide.md").read_bytes()
    print(f"guide copies identical: {a == b}")


if __name__ == "__main__":
    main()
