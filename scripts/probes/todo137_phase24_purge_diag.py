"""TODO137 Phase 24 diag: unselected HardwareTarget members.

``HardwareTarget`` declares eight members, but production only ever
constructs or probes CPU/CUDA/TRITON: ``kernel_config_of`` sets
CUDA-or-CPU, backends test ``config.hardware in {CUDA, TRITON}``,
and nothing parses a member by value. FPGA/NEUROMORPHIC/OPTICAL/
CROSSBAR/QUANTUM have zero references in ``computronium/`` +
``tests/``; their only effect is that ``acceleration/__init__``
registers every backend class under targets nothing can select.
After: the enum declares exactly the three constructed targets.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MEMBERS = (
    "CPU",
    "CUDA",
    "TRITON",
    "FPGA",
    "NEUROMORPHIC",
    "OPTICAL",
    "CROSSBAR",
    "QUANTUM",
)


def main() -> None:
    for member in MEMBERS:
        r = subprocess.run(
            [
                "grep",
                "-rn",
                rf"HardwareTarget\.{member}\b",
                "--include=*.py",
                str(ROOT / "computronium"),
                str(ROOT / "tests"),
            ],
            capture_output=True,
            text=True,
        )
        hits = [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]
        print(f"HardwareTarget.{member}: {len(hits)} refs")
    from computronium.acceleration.kernel_backend import HardwareTarget, KernelRegistry

    print(f"members: {[m.value for m in HardwareTarget]}")
    print(
        f"registered targets per family: {sorted({len(v) for v in KernelRegistry._backends.values()})}"
    )
    print(f"families: {len(KernelRegistry._backends)}")


if __name__ == "__main__":
    main()
