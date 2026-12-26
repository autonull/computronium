# Positive Results Ledger

**Date:** 2026-12-25
**Source:** `docs/report/todo168/preliminary_analysis.md`,
`docs/report/todo167/report.md`, `docs/report/todo168/report.md`, `results/exp/`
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
| A8 | `schedule_free + gradient` vs `euclidean + gradient`, `geometry=graph`, matched LR | `pubmed`, val_acc ↑ | **+0.4008** [0.3407, 0.4653]; 2.79× variance collapse (log ratio 1.0267 [0.6963, 1.6704]) | 12 | 0.01 |
| A8 | same | `cora`, val_acc ↑ | **+0.5345** [0.4747, 0.5898] | 12 | 0.01 |
| A8 | same | `citeseer`, val_acc ↑ | **+0.4080** [0.3654, 0.4528] | 10 | 0.01 |
| A9 | `adafactor` vs `euclidean` | `digits`, val_acc ↑ | **+0.0322** | 10 | 0.01 |
| A9 | `muon` vs `euclidean` | `usps`, val_acc ↑ | **+0.0234** | 10 | 0.01 |

A3's explicit trade-off: last-task `val_acc` 0.8009 vs 0.9781. Use EWC when
retention across class-incremental binary tasks matters more than peak final
task accuracy. A3 reproduces at the Pass 3 version (`+0.2604` avg_forgetting
improvement, `+0.1312` mean_final_acc, `mde <= 0.01`; SI is a powered negative
on both continual tasks). A8's four falsifiable clauses (mean gain, variance
collapse, `forward_tangent` credit gate reducing the gain to +0.0842,
`char_ngram` reversal −1.4252 ppl) are pre-registered in
`results/plan/todo168/preregistration.json`; seed budget is 2 seeds per arm.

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
(n=15). The matched-LR ladder and frozen confirms in TODO168 promote B1 to
Tier A8 while retaining both boundary conditions; `adafactor`/breast_cancer
(−0.0044, mde 0.007) is a powered negative and `pepita`/char_ngram (+1.0657 ppl
< 1.35 margin) does not clear its margin.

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
6. **Coverage and capability completeness**: TODO168 plan gate 18/18 cells,
   12-task coverage gate PASS (577 legal pairs, 0 unfinished, 223→0),
   capabilities 70/70 legal primitives measured (64 viable, 10 kernel-verified).
7. **Robustness bands**: 6 log-spaced 5-point parameter ladders + 2
   two-dimensional maps on `update.step_size`, `geometry.hidden_dim`,
   `geometry.num_layers`, `dynamics.convergence_threshold`,
   `substrate.noise_level`, `update.ewc_lambda`; all 30 nulls pass
   `mde <= 0.01`.
8. **SEC-02 fix**: SI adaptive damping `ε + ρ·mean(Δ²)` plus finite
   `Ω ∈ [0, 1/ξ]` removes the non-finite loss at Δ≈0 (`comp fix`
   failing→passing); `LwFLoss` and `ReplayBuffer` now declare
   `CAPABILITY_FLAGS` (SEC-07).

## Tier D — Remaining ranked positive leads (n < 5, worth confirming)

| lead | where | observed gain | n |
|---|---|---:|---:|
| `credit=pepita` | `char_ngram`, val_ppl ↓ | +0.8808 [0.6189, 1.1425] (confirm +1.0657 ppl < 1.35 margin) | 3 |
| `geometry=recurrent` | `char_ngram`, val_ppl ↓ | +0.8836 [-0.1596, 1.9269] | 3 |
| `update=muon` | `memristor_simulation`, `sequential_mnist` | +0.0182 / +0.0165 | 1 each |
| `update=ortho_adam` | `spiking_mnist`, val_acc ↑ | +0.0161 | 1 |

`adafactor`/digits, `muon`/usps and `schedule_free + gradient`/graph are
confirmed above (Tier A8–A9); `adafactor`/breast_cancer is a powered negative
and `ortho_adam`/spiking_mnist was watchdog-cut (unattributed).

## TODO169 addendum — capability completeness and the matched 6-axis continual family

Version `896745f8c2c9`; `results/plan/todo169/contrasts.json`.

9. **0 unavailable primitives (Tier C).** CAP-03/06/07 closed: 79/79
   standalone parity, `GAPS == {}`, learnable `graph_classification` label
   channel with bar `0.675 > 25/38 = 0.6579`, and declared-flag `lwf`/`replay`
   backends on the 6-axis update path. One-step fingerprints of `rule_state`
   and `substrate_coupled` differ from `null`.
10. **Replay on the matched 6-axis continual family (Tier A).** At 5+5 fresh
    paired seeds, `--epochs 10 --continual-tasks 5`, margin 0.05 on both rulers:
    `replay` beats `euclidean` on `split_mnist` (+0.3298 forgetting ↓,
    +0.3305 mean_final_acc ↑, mde 0.0112 / 0.0108) and `permuted_mnist`
    (+0.1258 / +0.1271, mde 0.0179). LwF (+0.2596 / +0.1747) and EWC
    (+0.2478 / +0.1696) clear on `split_mnist`; SI is a powered negative on
    both tasks and is parked at its default `si_lambda=0.1`.
11. **Power-gate discipline (Tier C).** `pepita`/`char_ngram` parked as a
    powered exploratory coordinate result (mde 0.1717 <= 1.35); C2 F1 graph
    extension and C3 positive control are unattributed (mde > margin on
    MUTAG's 38-graph split); C6 `muon`/`ortho_adam` stopped by the 600 s
    per-result watchdog with no negative claimed.
