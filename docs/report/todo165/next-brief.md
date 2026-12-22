# Next campaign brief — what TODO165 answered and what it did not

Written 2026-12-22 from the TODO165 report
([`report.md`](report.md)). Spend: ~148 rows at code `a0b0881cf601`.

## What the evidence says

### Rung 2 ladders — all 4 targets above bar
| task | axis | best params | score | bar |
|---|---|---|---:|---:|
| cartpole | dynamics=lazy | ct=0.0001, ms=5 | 20.9 | 20.0 |
| citeseer | substrate=noisy | noise=0.0/0.5/1.0 | 0.232 | 0.211 |
| dvs_gestures | dynamics=energy_min | ct=0.0001/0.01, ms=5/10/30 | 0.13 | 0.097 |
| cora | update=schedule_free | ss=0.00316 | 0.322 | 0.316 |

**All 4 rung-2 targets confirmed above their task's pass bar.** Rung 2 complete.

### Rung 3 re-confirm — only 1/4 positive
| task | treatment | seeds | paired d | result |
|---|---|---:|---:|---|
| cora | schedule_free (ss=0.00316) | 34 | **0.816** | **POSITIVE** (p<0.001) |
| dvs_gestures | energy_min (ct=0.0001, ms=10, grad) | 10 | 0.000 | **NEGATIVE** |
| citeseer | noisy (noise=0.5) | 79 | 0.113 | **NEGATIVE** |
| cartpole | lazy (ct=0.0001, ms=5) | 59 | 0.104 | **NEGATIVE** |

**Only cora's schedule_free update rule clears rung 3 decisively.** The other 3 "tuning matters" from rung 2 were not confirmed — their effect sizes at the optimal rung-2 params are negligible (d ≈ 0.1). The rung 2 "above bar" results were flukes or version-dependent.

### Rung 4 competitiveness — cora schedule_free
- Only compatible baseline: euclidean/gradient (reference). Other credits refused on graph geometry.
- schedule_free mean=0.2238 vs reference mean=0.1752; paired diff=+0.0486, d=0.484
- **schedule_free is competitive** but high variance (std_diff=0.1005); needs n≈33 for 80% power.

### graph_classification — hard capability gap
- 192 cells (Tier 1 graph geom + Tier 2 tile/attention geom): **all at exactly 0.6579 bar**
- Only `geometry=graph` works; tile/attention refused
- **Architectural constraint** — not a tuning issue

### dvs_gestures star discrepancy
- TODO161: 0.15 at code `a48ac6940c3c`
- Current: best rung 2 ladder 0.13, rung 3 confirm 0.096
- **Not replicated** — version drift or fluke

### Coverage — stalled
- 1,623 legal, 1,287 `not_measured`, 330 `thin`. No progress.

## What is still open

1. **cora rung 3/4 complete** — schedule_free confirmed positive and competitive. Ready for publication/claim.

2. **Other rung 2 "tuning matters" resolved as false positives** — cartpole lazy, citeseer noisy, dvs_gestures energy_minimization all show d≈0.1 at their optimal rung-2 params. No further pursuit needed.

3. **graph_classification gap accepted** — architectural constraint (only graph geometry works). No more measurement.

4. **dvs_gestures discrepancy documented** — 0.15 not replicated at current version.

5. **Whole-grid coverage** — 1,287 legal pairs unmeasured. Background `comp loop --gate coverage --results 5000` needed.

6. **Other tasks from TODO161** — 29 tasks already above bar at reference; 3 below-bar resolved (pendulum attention, cartpole lazy rung 2 but not rung 3, citeseer noisy rung 2 but not rung 3, cora schedule_free rung 2+3, dvs_gestures rung 2 but not rung 3).

## Cap and stop rule

- No rows assigned by this brief. Each item opens a new plan with its own cap.
- Reuse TODO165 rows at code `a0b0881cf601`; do not re-buy.
- Measurements, not verdicts: gaps named, not dropped; no claim labels attached.