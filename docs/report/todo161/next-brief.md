# Next campaign brief — what TODO161 answered and what it did not

Written 2026-12-21 from the TODO161 report
([`report.md`](report.md)). Spend: no rows yet; this page names the open
questions and the conditions for a later block.

## What the evidence says

- **The reference trains above its task's pass bar on 5 of 6 tasks** at L0 /
  1 epoch / seed 0: `digits` 0.4083 ≥ 0.1000, `breast_cancer` 0.8421 ≥ 0.6316,
  `iris` 0.5667 ≥ 0.5055, `mnist` 0.9514 ≥ 0.1060,
  `pendulum_state` 0.0011 ≤ 1.331 (`val_loss`, minimizing). All cells `ok`:
  no refusals, crashes, or rung-0 wiring failures.
- **`cora` is the exception.** Its reference scores 0.0860 vs bar 0.3160
  (below 7-class chance ~0.143). Exactly one one-axis cell reaches the bar:
  `update=schedule_free` at `update.step_size=0.001` scores 0.3700. That is a
  tuning question (rung-2 ladder: which `update`/step size is viable for
  `cora`), not a correctness defect — so nothing is fixed in this block.

## What is still open

1. **`cora` viability at rung 2.** The `euclidean`/0.01 reference fails `cora`
   while `schedule_free`/0.001 passes. A 3-point knob ladder on the `update`
   axis (and step size) would say whether a declared box can train `cora` above
   bar; that is rung 2, deferred here.
2. **Whole-grid coverage.** The coverage gate fails (1532 legal entries
   `not_measured`). Satisfying `comp report --gate coverage` is a separate,
   larger block.
3. **Rung 3 / rung 4.** Matched-box paired claims (`n_max`) and competitiveness
   at each arm's best declared box are deferred per the plan.

## Cap and stop rule

- No rows are assigned by this brief. Any of the three items above opens a new
  plan with its own cap and stop rule.
- Reuse the TODO161 rows at code `7362ecf19a5f0675`; do not re-buy them.
- Measurements, not verdicts: the `cora` gap is named, not dropped, and no
  claim label is attached.
