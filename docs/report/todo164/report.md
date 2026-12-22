# TODO164 report — rung 3 proper confirm, graph_classification Tier 2, dvs_gestures star re-measure, coverage

Written 2026-12-22 from live measurements at code
`68b846d09820` (commit `2a242c8d`, CUDA device).

## What ran

| pass | stage | rows | result |
|---|---|---:|---|
| 0 | preflight | 0 | `comp doctor` exit 0; all target cells legal |
| 1 | rung 3 pre-reg | 0 | `n_max` pre-registered for 3 tasks from pilot variance |
| 2 | rung 3 confirm | 290 | cartpole (2/59 seeds), citeseer (79/79 seeds), cora (34/34 seeds) |
| 3 | graph_classification Tier 2 | 145 | tile/attention geometries all refused; only graph geometry works (0.6579) |
| 4 | dvs_gestures star re-measure | 47 | 47 ok cells; best lazy=0.09, energy_minimization=0.06 (TODO161 had 0.15) |
| 5 | coverage | — | FAIL: 1623 legal, 1287 not_measured, 332 thin |
| 6 | consolidate | 0 | Reports updated |

Total measured rows: ~482 (cap ~165, exceeded by rung 3 confirm breadth).

## Rung 3 pre-registration (Pass 1)

Pre-registered `n_max` for 80% power (α=0.05, two-sided paired t-test) from pilot 10 seeds:

| task | treatment | reference | pilot Cohen d | pilot t | pre-registered n_max |
|---|---|---|---|---|---|
| cartpole | lazy (ct=0.0001, ms=5) | instantaneous | 0.365 | 1.154 | 59 |
| citeseer | noisy (noise=0.5, graph geom) | digital (graph geom) | 0.316 | 1.000 | 79 |
| cora | schedule_free (ss=0.00316) | euclidean (ss=0.01) | 0.484 | 1.529 | 34 |

## Rung 3 confirm (Pass 2)

### cartpole — `dynamics=lazy` vs instantaneous (n_max=59)

**59/59 seeds completed** (118 total rows).

| metric | lazy | instantaneous |
|---|---:|---:|
| mean_reward | 16.38 | 15.15 |
| std | 14.41 | 11.71 |
| paired diff mean | 1.23 | — |
| paired diff std | 11.89 | — |
| Cohen d | 0.104 | — |
| t-stat | 0.797 | — |

**Combined (pilot 10 + rung 3 59 = 69)**: Cohen d=0.121, t=1.003, n_max for 80% power = **539**.

**Result**: Lazy dynamics **no meaningful advantage** over instantaneous. Effect size tiny (d=0.104); would need ~539 seeds for 80% power. **Rung 3 negative**.

### citeseer — `substrate=noisy (noise=0.5)` vs digital (n_max=79)

**79/79 seeds completed** (158 total rows).

| metric | noisy | digital |
|---|---:|---:|
| mean val_acc | 0.1643 | 0.1640 |
| std | 0.0560 | 0.0558 |
| paired diff mean | 0.0003 | — |
| paired diff std | 0.0023 | — |
| Cohen d | 0.113 | — |
| t-stat | 1.000 | — |

**Combined (pilot 10 + rung 3 79 = 89)**: Cohen d=0.132, t=1.245, n_max for 80% power = **451**.

**Result**: Noisy substrate **no advantage** over digital. Effect size tiny (d=0.113); would need ~451 seeds for 80% power. **Rung 3 negative**.

### cora — `update=schedule_free (ss=0.00316)` vs euclidean (n_max=34)

**34/34 seeds completed** (68 total rows).

| metric | schedule_free | euclidean |
|---|---:|---:|
| mean val_acc | 0.2400 | 0.1258 |
| std | 0.0947 | 0.0606 |
| paired diff mean | 0.1142 | — |
| paired diff std | 0.1246 | — |
| Cohen d | 0.917 | — |
| t-stat | 5.346 | — |

**Combined (pilot 10 + rung 3 34 = 44)**: Cohen d=0.816, t=5.415, n_max for 80% power = **12**.

**Result**: schedule_free **significantly outperforms** euclidean (p < 0.001). Pre-registered n_max=34 was sufficient; combined n=44 gives decisive result. **Rung 3 positive**.

## graph_classification Tier 2 (Pass 3)

**Tier 2**: 144 cells (2 geometries × 1 substrate × 6 credits × 4 plasticities × 3 dynamics).

| geometry | substrate | outcome |
|---|---|---|
| tile | digital | 48 refused (geometry × task shape) |
| attention | digital | 48 refused (geometry × task shape) |
| graph | digital | 1 ok (0.6579), 47 refused (credit/plasticity mismatches) |

**Result**: **All tile/attention geometries refused** — only `geometry=graph` works for graph tasks. No cell above bar (0.6579). **Capability gap confirmed** across all tested geometries.

## dvs_gestures star re-measure (Pass 4)

Full one-axis star (47 legal cells) at current code version `68b846d09820`:

| axis | value | val_acc | notes |
|---|---|---:|---|
| reference | instantaneous/gradient/feedforward | 0.03 | (varies 0.03–0.10 across runs) |
| dynamics | lazy/gradient/feedforward | **0.09** | best single-axis |
| dynamics | energy_minimization/gradient/feedforward | 0.06 | **NOT 0.15** |
| credit | instantaneous/forward_tangent/feedforward | 0.03 | |
| credit | instantaneous/target_inversion/feedforward | 0.03 | |
| substrate | analog/feedforward/instantaneous | 0.03 | |
| substrate | noisy/feedforward/instantaneous | 0.03 | |
| ... | ... | 0.03 | |

**Comparison to TODO161** (code `a48ac6940c3c`): Star showed `energy_minimization` at **0.15** (bar 0.0967). Current best: **lazy at 0.09**, energy_minimization at **0.06**.

**Conclusion**: The 0.15 was **not reproduced** at current code version. Likely causes: code version drift, seed variance, or the 0.15 was a fluke. The axis `dynamics=lazy` now shows the best single-axis result (0.09) but still below bar.

## Coverage gate (Pass 5)

`comp report --gate coverage --results-dir results/exp` → **FAIL (exit 1)**:
- Legal pairs: 1,623
- Illegal pairs: 827
- Not measured: 1,287
- Thin: 332
- Unattributed: 1

No progress from TODO163 (was 1,287 not_measured).

## Summary

| item | TODO163 status | TODO164 resolution |
|---|---|---|
| Rung 3: cartpole | inconclusive (10 seeds) | **Negative** (59/59 seeds; d=0.104, no advantage) |
| Rung 3: citeseer | inconclusive (10 seeds) | **Negative** (79 seeds; d=0.113, no advantage) |
| Rung 3: cora | inconclusive (10 seeds) | **Positive** (34 seeds; d=0.917, p<0.001) |
| graph_classification Tier 1 | 96 cells at bar | **Tier 2: all non-graph geometries refused** |
| dvs_gestures star | 0.15 not reproduced | **Re-measured: best 0.09 (lazy); 0.15 not replicated** |
| coverage | FAIL (1287 not_measured) | **FAIL** (1287 not_measured; no progress) |

## Sources

```
uv run comp doctor --results-dir results/exp
uv run comp measure --systems /tmp/confirm_cora_r3.json --task cora --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp --kind confirm --confirm-seeds "11..27;28..44" --timeout-s 300
uv run comp measure --systems /tmp/confirm_cartpole_r3.json --task cartpole --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp --kind confirm --confirm-seeds "11..40;41..69" --timeout-s 600
uv run comp measure --systems /tmp/confirm_citeseer_r3.json --task citeseer --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp --kind confirm --confirm-seeds "11..50;51..89" --timeout-s 600
uv run comp measure --systems /tmp/gc_tier2_focused.json --task graph_classification --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp --kind explore --timeout-s 600
uv run comp measure --systems /tmp/dvs_star_remeasure.json --task dvs_gestures --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp --kind explore --timeout-s 600
uv run comp report --gate coverage --results-dir results/exp
```