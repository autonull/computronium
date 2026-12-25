# Positive Results Ledger

**Date:** 2026-12-25
**Source:** `docs/report/todo168/preliminary_analysis.md`,
`docs/report/todo167/report.md`, `results/exp/`
**Reading rule:** Tier A results are pre-registered claims; Tier B are strongly
powered exploratory effects with stated confounds; Tier C are reusable rules
and infrastructure wins; Tier D are ranked leads awaiting confirmation.

---

## Tier A — Pre-registered claims (use directly)

| # | What works | Where | Effect [95% CI] | n | Margin |
|---|---|---|---|---:|---:|
| A1 | `geometry=attention` vs `feedforward` | `char_ngram`, val_ppl ↓ | **+2.6659** [2.4912, 2.8406] | 10 | 1.35 |
| A2 | `geometry=recurrent` vs `feedforward` | `copy_task`, val_acc ↑ | **+0.1348** [0.1238, 0.1457] | 100 | 0.01 |
| A3 | `update=elastic_consolidation` vs `euclidean` | `split_mnist`, avg_forgetting ↓ | **−0.2427** [−0.2635, −0.2220] | 5 | 0.05 |
| A3 | same | `split_mnist`, mean_final_acc ↑ | **+0.1644** [0.1423, 0.1866] | 5 | 0.05 |
| A3 | same | `split_mnist`, backward_transfer ↑ | **+0.3064** [0.2814, 0.3313] | 5 | 0.05 |
| A4 | `update=schedule_free` vs `euclidean` | `digits`, val_acc ↑ | **+0.030–0.043** (TODO166) | 18 | 0.01 |
| A5 | `update=adam` vs `euclidean` | `digits`, val_acc ↑ | **+0.013–0.023** (TODO166) | 5 | 0.01 |
| A6 | `update=schedule_free` vs `euclidean` | `char_ngram`, val_ppl ↓ | **+1.37–2.20** (TODO166) | 10 | 1.35 |
| A7 | `update=adam` vs `euclidean` | `char_ngram`, val_ppl ↓ | **+1.48–2.27** (TODO166) | 15 | 1.35 |

A3's explicit trade-off: last-task `val_acc` 0.8009 vs 0.9781. Use EWC when
retention across class-incremental binary tasks matters more than peak final
task accuracy.

## Tier B — Strongly powered exploratory positives

| # | What works | Where | Effect [95% CI] | n (distinct seeds) |
|---|---|---|---:|---:|
| B1 | `schedule_free + gradient` vs `euclidean + gradient`, `geometry=graph` | `pubmed`, val_acc ↑ | **+0.4362** [0.4171, 0.4553]; sd 0.1004 → **0.0082** (**148×** variance collapse, Levene p=6.1e-17) | 116 (105) |
| B1 | same | `cora`, val_acc ↑ | **+0.4053** [0.3560, 0.4546]; **18×** variance collapse (p=1.9e-8) | 137 (85) |
| B2 | `geometry=attention`, pooled matched pairs | `char_ngram`, val_ppl ↓ | **+2.6208** (262 margins), q=9.1e-34 | 36 |
| B3 | `update=adam`, pooled matched pairs | `char_ngram`, val_ppl ↓ | **+1.8883** (189 margins), q=1.2e-5 | 15 |
| B4 | `update=schedule_free` vs `euclidean` | `wine`, val_acc ↑ | **+0.0242** [0.0187, 0.0297], q=3.7e-11 | 62 |
| B5 | `update=schedule_free` vs `euclidean` | `digits`, val_acc ↑ | **+0.0553** [0.0156, 0.0949] | 19 |
| B6 | `geometry=attention` vs `feedforward` | `copy_task`, val_acc ↑ | **+0.0362** [0.0225, 0.0499] | 3 |

**B1 boundary conditions (part of the result, not a caveat to hide):** the
gain requires exact `gradient` credit — with `forward_tangent` on PubMed it is
−0.0028 [−0.0066, +0.0010] (n=10); on `char_ngram` it reverses to −2.09 ppl
(n=15). schedule_free used tuned step sizes (0.00316/0.001) vs euclidean
0.01; a matched-LR ladder is the single next experiment to make B1 a claim.

## Tier C — Reusable design rules and infrastructure wins

1. **Match geometry to task computation first.** In practical-margin units,
   structural matches (`attention` on language +262, `recurrent` on memory
   +13.6) dominate optimizer gains (`schedule_free` on wine +2.4) by 10–100×.
   Spend primitive-search budget on geometry before optimizer tuning.
2. **Pair schedule_free with gradient credit on graph tasks.** It delivers
   both the largest accuracy gain and an order-of-magnitude seed-variance
   reduction (sd 0.100 → 0.008 on PubMed) — useful for small-budget runs
   where seed variance otherwise masks signal.
3. **Use EWC for class-incremental splits, not input-permutation shifts.**
   C1 gives a claim on `split_mnist` and a powered negative on
   `permuted_mnist` (−0.284 mean_final_acc), so the boundary is known.
4. **Rank primitives from the early learning curve.** `curve_early_slope`
   correlates r=+0.402 (q=7.5e-44) with final within-task rank across 1,119
   ten-epoch curves; `curve_late_slope` does not (r=−0.034). Short early
   probes decide which full runs to fund.
5. **Compiled lazy settle**: 331 → 84 ms/step (~4×), parity 7e-7, 10/10
   unattributed cells re-measured `ok`. Store-wide `unattributed` and
   `blocked` are now 0.
6. **Coverage and capability completeness**: plan gate 16/16 cells, 12-task
   coverage gate PASS (577 legal pairs, 0 unfinished, 223→0),
   capabilities 70/70 legal primitives measured (64 viable, 10 kernel-verified).

## Tier D — Ranked positive leads (n < 5, worth confirming)

| lead | where | observed gain | n |
|---|---|---:|---:|
| `credit=pepita` | `char_ngram`, val_ppl ↓ | +0.8808 [0.6189, 1.1425] | 3 |
| `update=adafactor` | `digits`, val_acc ↑ | +0.0685 (9/11 tasks positive) | 3 |
| `update=adafactor` | `breast_cancer`, val_acc ↑ | +0.0409 [0.0003, 0.0816] | 3 |
| `geometry=recurrent` | `char_ngram`, val_ppl ↓ | +0.8836 [-0.1596, 1.9269] | 3 |
| `update=muon` | `usps`, `memristor_simulation`, `sequential_mnist` | +0.0304 / +0.0182 / +0.0165 | 1 each |
| `update=ortho_adam` | `spiking_mnist`, val_acc ↑ | +0.0161 | 1 |

Confirming B1 (matched LR ladder, ~80 rows) and the top two Tier D leads
(~40 rows) is the cheapest path from a positive preliminary report to a
second wave of pre-registered claims.
