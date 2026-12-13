"""TODO137 Phase 18 diag: dead dispatcher/compile/registry machinery.

Before: ``backends.py`` carries AutoDispatcher/KernelProfiler/
BackendBenchmark/BackendDetector/dispatch_kernel/profile_kernel/
get_dispatcher/enable_tf32/check_* (zero consumers outside the
module; the only live exports are the HAS_CUPY/TRITON_IMPORTED
flags); ``compile.py`` (torch.compile wrappers + EqProp autograd
functions) has zero importers tree-wide; ``KernelRegistry`` carries
get/get_best/get_best_for_shape + autotune/benchmark caches whose
only callers are the dead dispatcher and one autotune test.
After: flags-only backends.py, compile.py deleted, registry is a
registration table (register + has/list_for/list_all readers).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SYMBOLS = (
    "AutoDispatcher",
    "KernelProfiler",
    "BackendBenchmark",
    "BackendDetector",
    "dispatch_kernel",
    "profile_kernel",
    "get_dispatcher",
    "enable_tf32",
    "check_cupy_available",
    "check_triton_available",
    "get_best",
    "get_best_for_shape",
    "compile_model",
    "compile_settling_loop",
    "EqPropTritonFunction",
)


def main() -> None:
    print(
        f"compile.py exists: {(ROOT / 'computronium/acceleration/compile.py').exists()}"
    )
    for sym in SYMBOLS:
        r = subprocess.run(
            [
                "grep",
                "-rn",
                rf"\b{sym}\b",
                "--include=*.py",
                str(ROOT / "computronium"),
                str(ROOT / "tests"),
            ],
            capture_output=True,
            text=True,
        )
        hits = [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]
        print(f"{sym}: {len(hits)} refs")
    from computronium.acceleration.backends import HAS_CUPY, TRITON_IMPORTED
    from computronium.acceleration.kernel_backend import KernelRegistry

    print(f"HAS_CUPY={HAS_CUPY} TRITON_IMPORTED={TRITON_IMPORTED}")
    print(f"registry families: {len(KernelRegistry._backends)}")


if __name__ == "__main__":
    main()
