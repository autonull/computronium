# Next campaign brief — what TODO161 answered and what it did not

Written 2026-12-21 from the TODO161 report
([`report.md`](report.md)). Spend: no rows yet; this page names the open
questions and the conditions for a later block.

## What the evidence says

- **The reference trains above its task's pass bar on 29 of 35 tasks** at L0 /
  1 epoch / seed 0, with the reference box
  `digital/feedforward/instantaneous/null/gradient/euclidean`. No refusals,
  crashes, or rung-0 wiring failures on any reference cell.
- **6 tasks below bar**, but 4 reach bar with a single-axis change:
  - `cartpole`: `dynamics=lazy` → 23.0 vs bar 20.0
  - `citeseer`: `substrate=noisy` → 0.232 vs bar 0.2107 (35/37 star cells above bar)
  - `dvs_gestures`: `dynamics=energy_minimization` → 0.15 vs bar 0.097 (36/48 above bar)
  - `cora`: `update=schedule_free` → 0.370 vs bar 0.316 (4/37 above bar)
  These are tuning matters (rung 2), not defects.
- **2 tasks genuinely stuck:** `graph_classification` exactly at bar (0.6579 vs 0.6579, 0 cells above) and `pendulum` consistently below (-1320 vs -1200 across all measured axes).
- **1 instrument defect:** `dvs_gestures` `geometry=tile` returns `cause=instrument`
  (composition fails at run time though `refusal_for` says `None`).

## What is still open

1. **Rung 2 ladders for 4 tasks.** `cartpole`, `citeseer`, `dvs_gestures`, `cora`
   each need a 3-point knob ladder on the winning axis to confirm a declared box
   trains above bar. These are tuning, not fixes.
2. **Instrument defect: `dvs_gestures` `geometry=tile`.** File a failing test:
   `refusal_for` returns `None` but composition fails. Either tighten `refusal_for`
   or fix the composer.
3. **Capability gaps: `pendulum` and `graph_classification`.** `pendulum` needs more
   measurement (environment hangs; only 13/40 star cells completed) and possibly a
   geometry or dynamics change. `graph_classification` is exactly at bar — no cell
   exceeds it.
4. **Whole-grid coverage.** Coverage gate fails (~1400 legal entries `not_measured`).
   Deferred to a later plan.
5. **Rung 3 / rung 4.** Matched-box paired claims (`n_max`) and competitiveness at
   each arm's best declared box are deferred per the plan.

## Cap and stop rule

- No rows are assigned by this brief. Any of the five items above opens a new plan
  with its own cap and stop rule.
- Reuse the TODO161 rows at code `a48ac6940c3c`; do not re-buy them.
- Measurements, not verdicts: gaps and tuning matters are named, not dropped, and no
  claim label is attached.
