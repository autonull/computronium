# TODO168 Preliminary High-Dimensional Analysis

**Date:** 2026-12-25
**Data:** `results/exp/` (203 SQLite batches, 5,275 rows, 4,969 `ok`, 36 tasks,
20 code versions, 48 dense scalar metrics; 1,263 unique paired design points
across 578 `(axis, value, task)` cells)
**Reproducibility:** `scripts/probes/todo168_{highdim_eda,effect_mining,highdim_signals,interactions,dedup_effects,curves}.py`

---

## Verdict: enough data for a preliminary report; targeted confirmation needed for general claims

The store already supports a **preliminary report** with one genuinely
surprising, strongly powered interaction, two confirmed structural claims, a
powered continual negative, and several useful negative results. It does
**not** yet support ontology-wide statements: after deduplicating repeated
measurements, 404 of 578 `(axis, value, task)` cells have a single paired
design point, 97 have ≥3, and only 28 have ≥5. Roughly 120–200 fresh rows
(~20–40 min on one RTX 3080) would decide the three highest-value leads below.

---

## Method

1. Load every batch into a tidy table with the six structural axes, all
   hyperparameters, batch version, schedule fields, and all scalar metrics.
2. For each `(task, version, epochs, fidelity, seed)`, match every non-default
   coordinate against the modal reference cell on that task; sign the
   difference so positive always means treatment better, and express it in
   **practical-margin units** (`gain / margin_for(task)`) so accuracy and
   perplexity tasks are comparable.
3. Deduplicate to unique `(axis, value, task, version, epochs, fidelity, seed)`
   design points before significance testing (BH FDR across cells).
4. Residualize 48 dense physical descriptors (energy, FLOPs, memory, spectral
   stability, convergence, drift) by task and correlate their deltas with
   paired gain; run PCA on the standardized delta matrix.
5. Extract learning-curve shape features from 1,119 usable 10-epoch curves.

---

## F1 — Astonishing: schedule-free + gradient collapses variance on graph tasks, and the effect vanishes under local credit

On `pubmed` at a single code version (`f8db5d8e9497`), 10 epochs, matched
`geometry=graph`, `credit=gradient`, `hidden_dim=64`, `num_layers=2`:

| update | step_size | n | val_acc mean | val_acc sd |
|---|---:|---:|---:|---:|
| euclidean | 0.01 | 110 | 0.3292 | 0.1004 |
| schedule_free | 0.00316 / 0.001 | 110 | **0.7675** | **0.0082** |

- Mean gain **+0.4362** (95% CI [0.4171, 0.4553], 105 distinct seeds).
- Variance ratio **148.1×** (Levene p = 6.1e-17).
- On `cora`, same pattern: gain **+0.4053** (n=137, 85 distinct seeds),
  variance ratio **18.2×** (Levene p = 1.9e-8).
- **Three-way interaction**: with `credit=forward_tangent` on PubMed
  (n=10 paired, 5 seeds), the effect is **−0.0028** [−0.0066, +0.0010] —
  the entire advantage disappears. On `char_ngram` (sequence LM), the same
  update × credit comparison is **−2.09 ppl** (worse, n=15).
- **Confound to resolve**: schedule_free rows used tuned step sizes
  (0.00316/0.001) while euclidean used 0.01; there are no same-version
  euclidean rows at 0.00316/0.001. The variance collapse is stable across
  both schedule_free step sizes, but a matched LR ladder is needed to
  separate the update rule from learning rate.

Why it matters: a 100×+ seed-variance collapse coupled with a 2.3× accuracy
gain is not a standard optimizer-speedup story; it suggests schedule-free
implicit annealing moves graph training into a distinct, low-variance basin,
gated by exact gradient credit. This is the strongest publishable lead in
the store (currently exploratory across 6 versions on Cora, 2 on PubMed —
needs a fresh pre-registered confirm at one version).

## F2 — Structural match beats optimizer tuning by 1–2 orders of magnitude in margin units

Deduplicated, FDR-significant positive one-axis effects (BH q < 0.05, n ≥ 3):

| axis=value | task | n | raw gain | margin units | q |
|---|---|---:|---:|---:|---:|
| geometry=attention | char_ngram (val_ppl ↓) | 36 | −2.6208 | +262.1 | 9.1e-34 |
| update=adam | char_ngram (val_ppl ↓) | 15 | −1.8883 | +188.8 | 1.2e-5 |
| geometry=recurrent | copy_task (val_acc ↑) | 103 | +0.1360 | +13.6 | 8.0e-43 |
| update=schedule_free | wine (val_acc ↑) | 62 | +0.0242 | +2.4 | 3.7e-11 |

Geometry choices that match the task's computational demand (attention for
language, recurrence for memory) yield 10–100× the practical effect of
optimizer tweaks. This is a usable design rule for architecture/primitive
search: spend the search budget on geometry–task matching first.

## F3 — Continual consolidation is task-dependent, not a universal remedy

Pre-registered C1 (n=5 paired seeds, version `39545378f21c5ce6`):
EWC reduces split-MNIST forgetting by −0.2427 [−0.2635, −0.2220] and raises
`mean_final_acc` by +0.1644 [0.1423, 0.1866], at the cost of last-task
`val_acc` 0.8009 vs 0.9781. On `permuted_mnist`, both EWC and SI are powered
negatives on `mean_final_acc` (−0.2840 / −0.2816, CI well below −0.05).
Mechanism: importance penalties tuned for class-incremental binary splits
collapse under input-permutation shifts; SI's `Ω = W/(Δ² + ε)` also diverges
when Δ is small (uncapped smoke, 2/2 seeds non-finite). Useful negative
result for continual-learning benchmarking.

## F4 — Useful negative results: no physics-based meta-predictor, no free compute lunch

- **Descriptor PCA**: 48 dense physical descriptors (energy, FLOPs, memory,
  spectral radius, contraction rate, Lyapunov exponent, convergence steps)
  yield 8 PCs explaining 17.6%/15.7%/8.4%/6.8% of variance, but their
  correlations with task-residualized paired gain are **|r| ≤ 0.03**
  (p > 0.25). The strongest raw correlations are tautological accuracy
  descriptors (`energy_efficiency`, `accuracy`, `val_acc`). Physical
  telemetry does **not** predict which primitive wins.
- **Cost of wins**: among 409 unique meaningful wins (>1 practical margin),
  median walltime ratio treatment/reference is **1.42×**; only **32.8%**
  are cheaper, 31.1% use fewer FLOPs, 11.2% use less energy per batch.
  Accuracy gains usually cost compute.
- **Defaults are strong**: median paired gain is negative for most
  non-default primitives across tasks (e.g. `sparse` substrate 0/6 tasks
  positive, `energy_minimization` 0/5, `forward_tangent` 1/14).
  `adafactor` is the notable positive generalist (9/11 tasks positive) but
  n ≤ 2 per task — an under-powered lead.

## F5 — Early learning slope predicts final rank; late slope does not

Across 1,119 usable 10-epoch curves (10 tasks, task-standardized final
score): `curve_early_slope` r = **+0.402** (q = 7.5e-44), `curve_end`
r = +0.349, `curve_reversals` r = +0.224, whereas `curve_late_slope`
r = −0.034 (q = 0.33) and `curve_last_jump` r = +0.042 (q = 0.29).
Practical implication: short early-trajectory probes can rank primitives
cheaply; spending extra epochs rarely changes the ranking.

## F6 — Pseudo-replication trap (methodological finding)

A naive row-level scan shows `substrate=noisy` on `spiral` at +0.131 val_acc
(13 margins, n=8, q=0.0024). All 8 rows are **seed 0** replicated across 8
batches/versions — one independent design point. Deduplication removes the
finding entirely. Any cross-version mining must deduplicate before testing.

---

## Targeted data collection plan (if continuing)

| priority | lead | fresh rows | box | decision |
|---|---|---:|---|---|
| 1 | F1 schedule_free × gradient × graph: matched LR ladder (euclidean at 0.001/0.00316/0.01, schedule_free at same) + forward_tangent control on PubMed/Cora | ~80 | 10 epochs, paired fresh seeds, frozen version | separate update rule from LR; confirm variance collapse |
| 2 | F1 cross-family reversal on char_ngram (gradient credit, matched LR) | ~20 | 10 epochs, paired fresh seeds | confirm/deny task-family sign reversal |
| 3 | F2 adafactor generalist (digits, breast_cancer, iris) + pepita on char_ngram | ~40 | matched box, paired fresh seeds | claim or powered negative for under-powered leads |
| 4 | C1 SI importance blow-up (adaptive ε / trust region) | ~40 | split_mnist + permuted_mnist | fix capability limit or park as gap |

Total ~180 rows (~25–40 min GPU). Existing data is sufficient to publish the
preliminary findings as an exploratory report with explicit confound labels;
the ~180 rows would upgrade F1 and the generalist leads to pre-registered
claims.
