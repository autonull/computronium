"""TODO137 Phase 23 diag: dead KernelBackend protocol methods.

Qualified-call audit over the acceleration package (Phase 22 method
audit, refined with ``.name`` counts): the two lowest-traffic
protocol methods are ``get_memory_stats`` and
``get_settle_telemetry``. Both are declared on the ``KernelBackend``
protocol and implemented by all eleven backends, yet production
callers are zero for both: ``get_memory_stats`` is called once, by
the kernel truth lock's dynamic leg; kernel-backend
``get_settle_telemetry`` is called never (the same-named method on
ontology models is a different class). Most implementations are
``return None`` stubs; EqProp/PC/SNN store ``_last_settle_telemetry``
only for the getter (read nowhere else).
After: both methods deleted from the protocol and every backend,
the dead telemetry stores deleted, and the two truth-lock tests
whose subject was the stats dict deleted with it.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERNS = (
    r"\.get_memory_stats\b",
    r"\.get_settle_telemetry\b",
    r"_last_settle_telemetry",
)


def main() -> None:
    for pat in PATTERNS:
        r = subprocess.run(
            [
                "grep",
                "-rn",
                pat,
                "--include=*.py",
                str(ROOT / "computronium" / "acceleration"),
                str(ROOT / "tests"),
            ],
            capture_output=True,
            text=True,
        )
        hits = [ln for ln in r.stdout.splitlines() if "scripts/probes" not in ln]
        print(f"{pat}: {len(hits)} refs")
        for hit in hits:
            print(f"  {hit}")


if __name__ == "__main__":
    main()
