# Next campaign brief — what TODO163 answered and what it did not

Written 2026-12-22 from the TODO163 report
([`report.md`](report.md)). Spend: ~209 rows at code `c315669a211f`.

## What the evidence says

### dvs_gestures — rung 2 effectively confirmed
- Star's 0.15 **not reproduced** at current code version (`c315669a211f` vs star at `a48ac6940c3c`).
- Proper ladder with default `max_steps=10` finds **0.12** (bar 0.0967) at `convergence_threshold=0.0001` or `0.01`.
- **Conclusion**: The axis matters — `energy_minimization` trains above bar. The exact star score was likely a fluke or version-dependent.

### graph_classification — capability gap confirmed deeper
- Tier 1: 96 ok cells (substrate × credit × plasticity × dynamics with graph geometry).
- **All 96 score exactly 0.6579** (the bar). No cell above.
- `thermodynamic_contrast` credit causes runtime errors with `energy_minimization`/`lazy` dynamics.
- **Conclusion**: Hard ceiling for current search space. Not a tuning issue — architectural gap.

### Rung 3 confirm claim — inconclusive at n=10
| task | treatment | result |
|---|---|---|
| cartpole | lazy vs instantaneous | Only 3/10 seeds for lazy; high variance (26.7, 15.1, 9.3) |
| citeseer | noisy vs digital | Means: 0.184 vs 0.185; no advantage |
| cora | schedule_free vs euclidean | Means: 0.224 vs 0.175; treatment higher but high variance |

**Verdict**: n=10 insufficient for decisive paired comparison. Pre-register `n_max` from pilot variance.

### Coverage — slow progress
- 1,623 legal, 1,287 `not_measured` (was 1,311).
- 24 new measurements from this plan's Tier 1 and confirm runs.
- Whole-grid coverage needs systematic background spend.

## What is still open

1. **Rung 3 proper confirm** — For the 3 ladders, run with pre-registered `n_max` (computed from pilot variance) and full paired seed lists. Cartpole needs more seeds for lazy; citeseer needs more seeds for both arms; cora needs more to resolve variance.

2. **Rung 4 competitiveness** — At each arm's best declared box, compare against baseline algorithms (backprop, standard EqProp, etc.).

3. **graph_classification architectural gap** — No cell above bar in 138 measured cells (42 from TODO162 + 96 Tier 1). Options:
   - Try different geometry (tile, attention) with graph tasks
   - Try different substrate families (analog, memristive, optical, quantum) with graph geometry
   - Consider if the task's pass bar is set correctly for the dataset
   - Accept as named capability gap and move on

4. **dvs_gestures star discrepancy** — The 0.15 vs 0.12 gap is unexplained. Could run a re-measure of the original star at current code version to check for version drift.

5. **Whole-grid coverage** — 1,287 legal pairs unmeasured. Run `comp loop --gate coverage --results 2000` in background.

6. **Other rung 2 ladders from TODO161** — `dvs_gestures` `dynamics=energy_minimization` now confirmed; `cartpole` `dynamics=lazy`, `citeseer` `substrate=noisy`, `cora` `update=schedule_free` confirmed in TODO162. The remaining below-bar tasks from TODO161 (`cartpole` reference was below bar but lazy fixes it) are done.

## Cap and stop rule

- No rows assigned by this brief. Each item opens a new plan with its own cap.
- Reuse TODO163 rows at code `c315669a211f`; do not re-buy.
- Measurements, not verdicts: gaps named, not dropped; no claim labels attached.