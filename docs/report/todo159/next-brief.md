# Next campaign brief — equal-effort credit on the measured regions

Written 2026-12-19 from the TODO159 report
([`report.md`](report.md)). Spend: no rows yet; this page names the next
block, its cap and its stop rule.

## What the evidence says

- The campaign measured 21–22 cells per task at 32 L0 trials. `digits`
  reaches 0.9083 at 4.39 s; `breast_cancer` reaches 0.9825 at 0.54 s;
  `cora` stays graph-only and tops out at 0.3120; `char_ngram` reaches
  9.7857 perplexity on a tuned feedforward cell.
- The cheap Pareto cells are real: `digits` 0.6861 at 0.19 s,
  `breast_cancer` 0.9561 at 0.08 s, `cora` 0.0580 at 0.02 s. Price is a
  first-class axis, not noise.
- Equal-effort recovery is live on `digits`: FA tuned from 0.0917 to
  0.7593 under a declared 8-trial budget, so most of that arm's published
  gap was effort. FF did not recover (+0.0083, interval crosses 0).
  On `char_ngram` both families stay near their published perplexity.
- Parity is closed at 75 / 75. The named gaps are
  `plasticity.rule_state`, `plasticity.substrate_coupled` (unavailable),
  and the `substrate.complex` / `substrate.neuromorphic` legal-cell
  shadows.

## The next block

1. **FA at matched effort on two more tasks.** Repeat the 8-trial L0
   tuning plus published-vs-tuned L1 contrast for
   `credit.random_projections` on `breast_cancer` and `cora`, same seeds
   and budget. Question: does the `digits` recovery generalise, or is it
   task-specific?
2. **Cheap-region confirmation.** Re-measure the three cheap Pareto cells
   (`digits` 0.6861@0.19 s, `breast_cancer` 0.9561@0.08 s,
   `cora` 0.0580@0.02 s) at L1 on seeds 0–2 and report the price-quality
   interval. Question: does the cheap point hold at a longer schedule?
3. **FF is parked, not ranked.** No new FF rows until a depth or
   architecture change is proposed; the pilot says tuning alone does not
   move it on either task.
4. **No new primitives, no full census, no mechanism claim.** The block
   measures recovery and price, and reports intervals without verdict
   labels.

## Cap and stop rule

- At most 140 result rows: 2 tasks × 32 L0 trials (64), 3 cheap cells × 3
  seeds (9), FA published/tuned × 2 tasks × 3 seeds (12), and at most 20
  rows of retries or reference insertions.
- Stop a task's L0 search when its 32 trials are spent; stage at most its
  top two cells to L1. Reuse stored cells at the same task, box, seeds and
  code version before spending a row.
- A refusal is recorded with its reason; an illegal cell is never a gap.

## Exit condition

The block closes when every planned cell carries one legal `ok` seed, the
FA deltas carry 95% intervals, the three cheap cells are re-read at L1,
and the report is regenerated through `scripts/probes/todo159_recovery.py`
and its campaign sibling. Any arm that fails is named, not dropped.
