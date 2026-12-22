# Next campaign brief — what TODO162 answered and what it did not

Written 2026-12-21 from the TODO162 report
([`report.md`](report.md)). Spend: ~66 rows at code `2e97c369d721`.

## What the evidence says

### Rung 2 ladders — 3/4 confirmed, 1 not reproduced
- **`cartpole`**: `dynamics=lazy` with `convergence_threshold=0.0001` reaches 20.9 (bar 20.0). ✅
- **`citeseer`**: `substrate=noisy` reaches 0.232 at all 3 noise levels (bar 0.2107). ✅
- **`cora`**: `update=schedule_free` with `step_size=0.00316` reaches 0.322 (bar 0.316). ✅
- **`dvs_gestures`**: `dynamics=energy_minimization` — **rung 2 failed to reproduce** the star's 0.15. All 3 ladder points scored 0.08 (bar 0.0967). The star measurement used default params; the ladder swept `convergence_threshold` but may have missed the sweet spot or needed different `max_steps`.

### Capability gaps — 1 resolved, 1 confirmed
- **`pendulum`**: **Not a gap**. `geometry=attention` reaches -868 (bar -1200). The TODO161 star only completed 13/40 cells; this re-measure captured the winning geometry.
- **`graph_classification`**: **Confirmed gap**. 42 unique cells (star + companions + multi-axis) all score exactly 0.6579 (the bar). No cell exceeds it.

### Instrument defect — fixed
- **`dvs_gestures` `geometry=tile`**: `refusal_for` now correctly refuses at declaration time with a clear `StructuralVoidError` message (commit `d6799f9e`).

### Coverage — still failing
- 1,623 legal pairs, 1,311 `not_measured`, 312 `thin`. Whole-grid coverage deferred.

## What is still open

1. **`dvs_gestures` rung 2 reproduction** — The star showed `energy_minimization` at 0.15 (above bar), but the 3-point ladder on `convergence_threshold` didn't reproduce it. Need to:
   - Check what `max_steps` the star used (default is 30)
   - Run a ladder that includes the default params + knob sweep, or run a focused ladder around the star's params

2. **`graph_classification` capability gap** — No single-axis or tested multi-axis change beats the bar. Options:
   - Try different substrates with graph geometry (analog, memristive, optical, quantum)
   - Try different credit rules with graph geometry (forward_tangent, settle_aware_estimator, thermodynamic_contrast)
   - Try different plasticity rules (the companions already tested some)
   - Consider if the bar is set too high for this task/dataset

3. **Rung 3 confirm claim** — For the 3 confirmed rung 2 ladders (`cartpole`, `citeseer`, `cora`), run matched-box paired comparisons with pre-registered `n_max` and fresh seed lists.

4. **Rung 4 competitiveness** — At each arm's best declared box, compare against baseline algorithms.

5. **Whole-grid coverage** — Measure the remaining ~1,300 legal pairs. This is a large spend; run as background `comp loop --gate coverage` with a results budget.

## Cap and stop rule

- No rows are assigned by this brief. Each of the five items above opens a new plan with its own cap and stop rule.
- Reuse the TODO162 rows at code `2e97c369d721`; do not re-buy them.
- Measurements, not verdicts: gaps and tuning matters are named, not dropped, and no claim label is attached.