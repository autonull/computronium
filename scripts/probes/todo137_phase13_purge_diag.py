"""TODO137 Phase 13 diag: standalone EqProp trainer cluster disposition.

Before: ``acceleration/kernels.py`` (EqPropKernel numpy/CuPy trainer,
EqPropKernelBPTT, compare_memory_autograd_vs_kernel, duplicated helper
wrappers, CUDA-path import side effect) plus the TritonEqPropOps methods
only it called (step_layered_cupy_torch, step_linear_cupy, step_linear,
clear_cache). After: file and methods deleted; bound EqPropKernelBackend
unchanged and still steps; tanh_deriv lives in core.utils.activations.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _grep(pattern: str, *roots: str) -> list[str]:
    out: list[str] = []
    for root in roots:
        r = subprocess.run(
            ["grep", "-rn", pattern, "--include=*.py", str(ROOT / root)],
            capture_output=True,
            text=True,
        )
        out += [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]
    return out


def main() -> None:
    kernels = ROOT / "computronium/acceleration/kernels.py"
    print(f"kernels.py exists: {kernels.exists()}")
    if kernels.exists():
        print(f"kernels.py lines: {len(kernels.read_text().splitlines())}")
    for name in (
        "EqPropKernel",
        "EqPropKernelBPTT",
        "compare_memory_autograd_vs_kernel",
    ):
        hits = [
            h
            for h in _grep(rf"\b{name}\b", "computronium", "tests")
            if "EqPropKernelBackend" not in h and "eqprop_kernel_backend" not in h
        ]
        print(f"{name}: {len(hits)} non-bound refs")
        for h in hits[:6]:
            print(f"  {h[len(str(ROOT)) + 1 :]}")
    for name in ("step_layered_cupy_torch", "step_linear_cupy"):
        hits = _grep(rf"{name}", "computronium", "tests")
        print(f"TritonEqPropOps.{name}: {len(hits)} refs")
    # Bound production path smoke (must survive).
    from computronium.acceleration.eqprop_kernel_backend import EqPropKernelBackend
    from computronium.acceleration.triton_kernels import TritonEqPropOps

    print(
        f"bound EqPropKernelBackend supports_momentum: {EqPropKernelBackend.supports_momentum}"
    )
    print(
        f"TritonEqPropOps.step present: {callable(getattr(TritonEqPropOps, 'step', None))}"
    )
    print(f"TritonEqPropOps.is_available: {TritonEqPropOps.is_available()}")


if __name__ == "__main__":
    main()
