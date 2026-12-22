# Next campaign brief — what TODO164 answered and what it did not

Written 2026-12-22 from the TODO164 report
([`report.md`](report.md)). Spend: ~482 rows at code `68b846d09820`.

## What the evidence says

### Rung 3 confirm — 1 positive, 1 negative, 1 inconclusive
| task | treatment | n_max | seeds run | result |
|---|---|---:|---:|---|
| cartpole | lazy vs instantaneous | 59 | 59/59 | **Negative** (d=0.104; combined n=69, d=0.121; needs n≈539) |
| citeseer | noisy (noise=0.5) vs digital | 79 | 79/79 | **Negative** (d=0.113; combined n=89, d=0.132; needs n≈450) |
| cora | schedule_free vs euclidean | 34 | 34/34 | **Positive** (d=0.917; combined n=44, d=0.816; p<0.001) |

**Verdict**: Only cora's schedule_free update rule clears rung 3 decisively. Citeseer's noisy substrate and cartpole's lazy dynamics show no meaningful advantage (d≈0.1). Both would need ~500+ seeds for 80% power. Not worth pursuing.

### graph_classification — architectural gap confirmed
- Tier 1 (graph geometry): 96 cells all at exactly 0.6579 bar.
- Tier 2 (tile/attention geometries): **All 96 refused** (geometry × task shape disagreement).
- **Only `geometry=graph` works for graph tasks**. No cell above bar in 192 total cells.
- **Hard capability gap** — not a tuning issue; the architecture space for graph tasks is constrained to graph geometry.

### dvs_gestures star re-measure — 0.15 not replicated
- Current code version (`68b846d09820`): best single-axis = `dynamics=lazy` at **0.09**; `energy_minimization` at **0.06**.
- TODO161 (code `a48ac6940c3c`): star showed `energy_minimization` at **0.15** (bar 0.0967).
- **Discrepancy confirmed**: 0.15 not replicated. Likely version drift, seed variance, or fluke.

### Coverage — stalled
- 1,623 legal, 1,287 `not_measured`, 332 `thin`. No progress from TODO163.

## What is still open

1. **Rung 3 cartpole** — **Negative result** (59/59 seeds, d=0.104). Lazy dynamics no advantage over instantaneous; would need ~539 seeds for 80% power. Not worth pursuing.

2. **Rung 3 citeseer** — **Negative result**. Noisy substrate (noise=0.5) shows no advantage over digital. Effect size d=0.113; would need ~450 seeds for 80% power. Not worth pursuing.

3. **Rung 3 cora** — **Positive result**. schedule_free decisively beats euclidean (d=0.816, p<0.001). Ready for rung 4 competitiveness.

4. **Rung 4 competitiveness** — For cora's schedule_free (and any other rung 3 positives), compare against baseline algorithms (backprop, standard EqProp, etc.) at best declared box.

5. **graph_classification gap** — Accepted as named capability gap. Only graph geometry works; no cell above bar in 192 cells. Options:
   - Try different task formulation (node vs graph classification)
   - Try different datasets
   - Accept and move on

6. **dvs_gestures** — The 0.15 vs 0.09 discrepancy is unexplained. Could:
   - Re-measure TODO161 star at current version (already done)
   - Check if specific seed gave 0.15
   - Accept current best (lazy=0.09) and note gap

7. **Whole-grid coverage** — 1,287 legal pairs unmeasured. Background `comp loop --gate coverage --results 5000` needed.

8. **Other rung 2 ladders** — All 4 from TODO161 addressed: cartpole (lazy), citeseer (noisy), dvs_gestures (energy_minimization), cora (schedule_free). Three confirmed above bar; dvs_gestures ladder reaches 0.12 (above bar) but star re-measure only 0.09.

## Cap and stop rule

- No rows assigned by this brief. Each item opens a new plan with its own cap.
- Reuse TODO164 rows at code `68b846d09820`; do not re-buy.
- Measurements, not verdicts: gaps named, not dropped; no claim labels attached.