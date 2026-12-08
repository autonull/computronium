"""I7 probe — does a tight lazy tolerance crash the cell, or just burn its steps?

Question (TODO127 I7, defect D21): `lazy` at ``dynamics.convergence_threshold=1e-6``
on digits recorded exit −9 (SIGKILL) in the sweep126 matrix. Is the tight
tolerance itself lethal, or was the death external?

MEASURED 2026-12-08 (this machine, other sessions resident):

- In-process `run_cell`, digits/L0, step 0.1, 10 epochs: threshold 1e-4 →
  ok, 105.5 s, peak RSS 1772 MB; threshold 1e-6 → ok, 108.8 s, 1794 MB.
  Identical val_acc (0.0944). At 3 epochs both read settle_converged=0.0
  and settle_steps_used=30.0: neither tolerance is reached within
  max_steps — exhausting the step bound without converging is the
  protocol's normal termination (StateDynamics rule 1), not a hang.
- The exact ladder batch through the lab pool (5 thresholds, 3 workers,
  577 s watchdog): all five `ok`, 283 s total. No crash reproduces.
- Timeline of the recorded crash (sweep126.sqlite3): the two sibling
  ladder cells finished at +129 s walltime, the crash row was recorded
  10 s earlier — the worker died ~121 s into execution, not at its
  577 s watchdog. SIGKILL inside budget under shared-machine load is an
  external kill (the memory-pressure row is I10), honestly a `crash`.

VERDICT: the settle loop already bounds its steps; the remaining lab gap
was classification — a worker lost after its budget is spent must read
`timeout`, not `crash`. That is `lab/pool.py:_expired_row`, locked by
`tests/unit/lab/test_a_settle_past_its_tolerance_times_out.py`.
"""

from __future__ import annotations

import resource
import time

from computronium.lab.cell import CellSpec, run_cell
from computronium.lab.space import Box


def main() -> None:
    for threshold in (1e-4, 1e-6):
        box = Box(dynamics="lazy").with_(
            params={
                "dynamics.convergence_threshold": threshold,
                "update.step_size": 0.1,
            }
        )
        spec = CellSpec(
            box=box,
            task="digits",
            seed=38008358,
            epochs=10,
            fidelity="L0",
            threads=2,
            timeout_s=3600,
        )
        started = time.monotonic()
        result = run_cell(spec)
        peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        print(
            f"threshold={threshold:g} status={result.status} "
            f"elapsed={time.monotonic() - started:.1f}s peak_rss_mb={peak_mb:.0f} "
            f"settle_converged={result.metrics.get('settle_converged')} "
            f"settle_steps={result.metrics.get('settle_steps_used')} "
            f"val_acc={result.metrics.get('val_acc')}",
            flush=True,
        )


if __name__ == "__main__":
    main()
