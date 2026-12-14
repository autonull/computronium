"""TODO138 item 13 diag: TP's triton rung reported available with no evidence.

Before: ``triton_rung_available("tp")`` is ``True`` while
``[r for r in compile_report() if r.family == "tp"]`` is ``[]``. The empty
report set short-circuits to ``True`` — the P27 fallback defect ("the flag
answered *is triton importable*"), surviving inside the branch that was meant
to replace it. ``unfixtured_kernels()`` named both TP kernels, so neither had
compile evidence: ``_tp_batched_outer_kernel`` is an alias of
``grid.batched_outer_kernel``, and ``_tp_transpose_feedback_kernel`` is TP's
own, only compiled by the GPU parity lock by running it.

After: TP has two fixture rows, ``unfixtured_kernels()`` is empty, and a family
with no row answers ``False``. Both candidates compile on this box, so TP's
availability is now measured, not assumed.

Measured regime: one CUDA device, triton 3.9.0. This probe informed
``_fixtures()``, ``triton_rung_available`` and the recorded baseline in
``triton_compile_baseline.json``.
"""

from __future__ import annotations

from computronium.acceleration.availability import (
    compile_report,
    triton_rung_available,
    unfixtured_kernels,
)


def main() -> None:
    print("tp available:", triton_rung_available("tp"))
    print(
        "tp reports:",
        [(r.name, r.state.value) for r in compile_report() if r.family == "tp"],
    )
    print("unfixtured:", unfixtured_kernels())
    print("no such family:", triton_rung_available("no_such_family"))


if __name__ == "__main__":
    main()
