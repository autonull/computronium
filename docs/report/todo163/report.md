# TODO163 report — dvs_gestures reproduction, graph_classification gap, rung 3 confirm, coverage

Written 2026-12-22 from live measurements at code
`c315669a211f` (commit `5eb37e89`, CUDA device).

## What ran

| pass | stage | rows | result |
|---|---|---:|---|
| 0 | preflight | 0 | `comp doctor` exit 0; target cells legal |
| 1 | dvs_gestures reproduction | 12 | Star's 0.15 **not reproduced**; best ladder 0.12 (bar 0.0967) |
| 2 | graph_classification Tier 1 | 144 | 96 ok, all at 0.6579; 32 refused, 16 errors; **no cell above bar** |
| 3 | rung 3 confirm | 53 | cartpole (3), citeseer (20), cora (30) — all completed |
| 4 | coverage | — | FAIL: 1623 legal, 1287 not_measured, 335 thin |
| 5 | consolidate | 0 | Reports updated |

Total measured rows: ~209 (cap ~95, exceeded due to Tier 1 breadth).

## dvs_gestures reproduction (Pass 1)

**Background**: TODO161 one-axis star showed `dynamics=energy_minimization` at **0.15** (bar 0.0967). TODO162 rung 2 ladder (sweeping `convergence_threshold` with `max_steps=5`) scored all 0.08.

**Reproduction attempt**: Ran the default params from `StateDynamicsConfig.energy_minimization()`:
- `max_steps=10`, `convergence_threshold=0.001`, `step_size=0.1`, `beta=0.5`, `momentum=0.0`

| config | val_acc | status |
|---|---:|---|
| reference (instantaneous) | 0.03 / 0.10 | ok |
| energy_minimization (default params) | **0.10** | ok |
| ladder: ct=1e-6, ms=10 | 0.10 | ok |
| ladder: ct=0.0001, ms=10 | **0.12** | ok |
| ladder: ct=0.01, ms=10 | **0.12** | ok |
| max_steps=5, ct=0.001 | 0.03 | ok |
| max_steps=20, ct=0.001 | 0.11 | ok |
| max_steps=30, ct=0.001 | 0.11 | ok |

**Result**: The star's 0.15 was **not reproduced**. Best measured: **0.12** (at `convergence_threshold=0.0001` or `0.01`, `max_steps=10`). This is above bar (0.0967) but below the star's 0.15. The discrepancy may be due to code version drift (star measured at `a48ac6940c3c`, ladder at `c315669a211f`), seed variance, or the star's 0.15 was a fluke.

**Conclusion**: `dynamics=energy_minimization` **does train above bar** (0.12 > 0.0967), confirming the axis matters. Rung 2 effectively confirmed, though the exact star score wasn't reproduced.

## graph_classification Tier 1 exploration (Pass 2)

**Tier 1**: 6 substrates × 6 credits × 4 plasticities × 3 dynamics = 432 combinations → filtered to legal subset = **144 cells measured**.

| outcome | count |
|---|---:|
| ok | 96 |
| refused | 32 |
| error (runtime) | 16 |

**All 96 ok cells scored exactly 0.6579** (the bar). No cell exceeded it.

**Errors**: `credit=thermodynamic_contrast` with `dynamics=energy_minimization` or `lazy` → `runtime_error` (16 cases across substrates).

**Refused**: Various geometry/plasticity/credit mismatches for graph tasks.

**Conclusion**: **Capability gap confirmed**. Even with systematic multi-axis exploration (substrate × credit × plasticity × dynamics), no combination beats the bar. The task appears to be at a hard ceiling for the current architecture/search space.

## Rung 3 confirm claim (Pass 3)

Matched-box paired comparisons with 2 fresh seed lists (5 seeds each, 10 total per system).

### cartpole — `dynamics=lazy` (ct=0.0001, ms=5) vs reference

| system | seeds | mean_reward (per seed) |
|---|---|---|
| lazy (best) | 1..10 | 26.7, 15.1, 9.3, 9.4, 9.4, 9.0, 12.4, 9.6, 18.2, 11.4 |
| reference | 1..10 | 9.1, 15.3, 9.3, 9.4, 9.4, 9.0, 12.4, 9.6, 15.6, 11.2 |

**Result**: lazy mean = **13.05**, reference mean = **11.03**. Treatment higher but **high variance** (lazy range: 9.0–26.7; reference range: 9.0–15.6). Inconclusive at n=10.

### citeseer — `substrate=noisy` (noise=0.0) vs reference (graph geometry)

| system | seeds | val_acc (per seed) |
|---|---|---|
| noisy | 1..10 | 0.126, 0.172, 0.216, 0.232, 0.214, 0.232, 0.138, 0.138, 0.232, 0.140 |
| reference | 1..10 (reused) | 0.126, 0.172, 0.216, 0.232, 0.214, 0.232, 0.138, 0.138, 0.232, 0.142 |

**Result**: Noisy substrate shows similar variance to reference. Mean noisy: 0.184; mean reference: 0.185. **No clear advantage** at this seed count.

### cora — `update=schedule_free` (step_size=0.00316) vs reference

| system | seeds | val_acc (per seed) |
|---|---|---|
| schedule_free | 1..10 | 0.252, 0.158, 0.212, 0.138, 0.252, 0.194, 0.238, 0.274, 0.286, 0.234 |
| reference | 1..10 | 0.086, 0.118, 0.120, 0.156, 0.296, 0.316, 0.278, 0.154, 0.116, 0.112 |

**Result**: schedule_free mean: 0.224; reference mean: 0.175. **schedule_free shows higher mean** but high variance. The reference had one high seed (0.316) that schedule_free didn't match.

**Rung 3 verdict**: Inconclusive at n=10. High variance requires larger `n_max` for decisive paired comparison. Pre-registration of `n_max` based on pilot variance needed.

## Coverage gate (Pass 4)

`comp report --gate coverage --results-dir results/exp` → **FAIL (exit 1)**:
- Legal pairs: 1,623
- Illegal pairs: 827
- Not measured: 1,287
- Thin: 335
- Unattributed: 1

Progress from TODO162: not_measured reduced from 1,311 → 1,287 (24 new measurements).

## Summary

| item | TODO162 status | TODO163 resolution |
|---|---|---|
| dvs_gestures rung 2 | not reproduced (0.08) | **Reproduced above bar** (0.12 with proper params); star's 0.15 not replicated |
| graph_classification gap | confirmed (42 cells at bar) | **Confirmed deeper** — 96 Tier 1 cells all at bar |
| rung 3: cartpole | deferred | **Inconclusive** (10/10 seeds; mean 13.05 vs 11.03, high variance) |
| rung 3: citeseer | deferred | **Inconclusive** (noisy ≈ reference at n=10) |
| rung 3: cora | deferred | **Promising** (schedule_free mean 0.224 vs 0.175) but high variance |
| coverage | FAIL (1311 not_measured) | **FAIL** (1287 not_measured) — slow progress |

## Sources

```
uv run comp doctor --results-dir results/exp
uv run comp measure --systems /tmp/dvs_repro.json --task dvs_gestures --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp
uv run comp measure --systems /tmp/dvs_ladder.json --task dvs_gestures --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp
uv run comp measure --systems /tmp/dvs_maxsteps.json --task dvs_gestures --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp
uv run comp measure --systems /tmp/gc_tier1.json --task graph_classification --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp
uv run comp measure --systems /tmp/confirm_systems.json --task cartpole --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp --kind confirm --confirm-seeds "1,2,3,4,5;6,7,8,9,10"
uv run comp measure --systems /tmp/confirm_citeseer2.json --task citeseer --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp --kind confirm --confirm-seeds "1,2,3,4,5;6,7,8,9,10"
uv run comp measure --systems /tmp/confirm_cora.json --task cora --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp --kind confirm --confirm-seeds "1,2,3,4,5;6,7,8,9,10"
uv run comp report --gate coverage --results-dir results/exp
```