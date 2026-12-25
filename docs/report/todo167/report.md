# TODO167 Campaign Report

**Dates:** 2026-12-25
**Frozen measurement version (Passes 1–3):** `77dc2f3a6374478d` (commit `62ad45c0`)
**Final code version (Passes 4–5):** `39545378f21c5ce6`
**Device:** cuda (Python 3.14.7, torch 2.15.0+cu132)
**Results dir:** `results/exp/`
**Plan:** `TODO167.md`; `results/plan/todo167/`

---

## Executive Summary

1. **Infra first**: preflight, archive, stale-header triage, and blocked retries
   closed; `dynamics=lazy` optimized ~4× on CUDA and re-measured (10/10 ok).
2. **Two new claims, one powered negative** from the frozen lead-confirm
   ladder: `recurrent` on `copy_task` (+0.1348 val_acc, n=100),
   `attention` on `char_ngram` (+2.6659 ppl, n=10); `closed_form_ridge` on
   `char_ngram` is a powered negative (+0.3846 ppl < margin 1.35, n=10).
3. **Panel coverage gate PASS**: 223 unfinished panel entries → 0; 417 rows
   spent by the background supervisor.
4. **Continual defect fixed**: the 6-axis path never called
   `update.consolidate()` at task boundaries; EWC now reduces split-MNIST
   forgetting by −0.2427 (CI [−0.2635, −0.2220], n=5) at the cost of
   last-task accuracy. On `permuted_mnist`, both EWC and SI are powered
   negatives on `mean_final_acc` — the advantage is task-dependent.
5. **Gates**: plan PASS (16/16 cells), 12-task coverage PASS, `comp doctor`
   exit 0, `defect_tracker --check-gaps` clean, capabilities 70/70 legal
   primitives measured (64 viable).

---

## Pass 0 — preflight and cleanup

- `comp doctor` version `9cefc3b90f240fc9`, cuda.
- Archived `results/exp` → `results/archive/todo166/results-exp-20261225.tar.gz`
  (6.8 MB, 174 SQLite batches); removed stale `supervisor.lock` (dead pid 158071).
- Triaged 8 `incomplete` (n=0) confirm headers as earlier-campaign artifacts
  (not TODO166 claims); kept for history, cited nowhere.
- Both blocked retries succeeded at current version:
  `memristor_simulation forward_tangent`, `sequential_mnist local_contrastive`.
- `scripts/todo167_systems.py` wrote 3 lead-confirm files, 10 lazy files,
  `cell_plan.json` (16 cells), and `hypotheses.json` (pilot stats, `n_max`,
  fresh seeds). Panel baseline: legal 577 — measured 358, not_measured 193,
  thin 29, unattributed 1, blocked 0. Plan gate 6/16 qualified.

## Pass 1 — lazy optimization + re-measure + freeze

- Added `_lazy_settle_chunk` (`torch.compile`) and a compiled driver in
  `LazyStateDynamics` (`StateDynamicsConfig.lazy(compiled=True,
  compiled_chunk_size=5)`); gated to CUDA digital feedforward stacks, with
  eager fallback for CPU, telemetry, pool/graph contexts, non-digital
  substrates. Eager `_run_sweep` now takes one device max-delta read per
  sweep. MNIST-shaped stack: 331 → 84 ms/step (~4×), parity 7e-7.
- Lock test `tests/integration/test_lazy_compiled_settle.py` (chunk arithmetic,
  CUDA compiled-vs-eager parity, `on_step` fallback, config round-trip).
- Filled the failing-then-passing lock requirement before landing (see
  `tests/integration/test_lazy_compiled_settle.py`).
- Re-measured all 10 unattributed `dynamics=lazy` cells at
  `logs/todo167_lazy.log`: 10/10 `ok`, moved from `unattributed` to `thin`.
  Store-wide `unattributed` 0, `blocked` 0; `dynamics=lazy` 23 measured,
  10 thin, 2 refused.
- Code frozen at **77dc2f3a6374478d** (`comp doctor` exit 0).

## Pass 2 — lead confirms (all three decided)

All headers were frozen before their first seed; `hypotheses.json` version pin
updated to the frozen code version beforehand. Pilot statistics from TODO166
were cross-batch/cross-coordinate, so fresh same-coordinate paired pilots
(seeds 0,1,2) were run for H5b/H6a before re-freezing disjoint fresh confirm
seed lists (`-v3`, `-v4`); H5a's pilot was already paired.

| id | treatment vs reference | task | ruler | margin | effect | 95% CI | n | MDE | verdict |
|---|---|---|---|---:|---:|---|---:|---:|---|
| H5a | recurrent vs feedforward | copy_task | val_acc ↑ | 0.01 | +0.1348 | [0.1238, 0.1457] | 100 | 0.0155 | **CLAIM** |
| H5b | attention vs feedforward | char_ngram | val_ppl ↓ | 1.35 | +2.6659 | [2.4912, 2.8406] | 10 | 0.2163 | **CLAIM** |
| H6a | closed_form_ridge vs null | char_ngram | val_ppl ↓ | 1.35 | +0.3846 | [0.1687, 0.6006] | 10 | 0.2675 | **NEGATIVE** |

H6a's pilot lead is real but below the practical margin (MDE 0.2675 ≤ 1.35).
H7 (update × credit interaction) stayed descriptive-only by decision.
Batches: `todo167-confirm-h5a`, `todo167-confirm-h5b-v3`,
`todo167-confirm-h6a-v4` (all version `77dc2f3a6374478d`).

## Pass 3 — coverage wave (12-task panel)

`comp loop --gate coverage --tasks <panel> --results 5000 --workers 1 --device cuda`
(`logs/todo167_coverage.log`): pass 0 startup 194 written/ok, pass 1 short
223 written/ok, 417 rows spent; **coverage gate PASS** — legal 577, illegal
263, 0 unfinished. Baseline 193 `not_measured` + 29 `thin` + 1 `unattributed`
→ 0. After this pass the frozen-version batches were all complete, so code
could change for Pass 4 without mixing versions inside a batch.

## Pass 4 — continual build + compare

Code inspection corrected the plan's premise: `elastic_consolidation` (EWC)
and `synaptic_intelligence` (SI) were **already** exposed as 6-axis update
primitives; LwF and replay require trainer-level loss/data hooks and are
recorded as capability gaps. The actual blocker was a named defect:
`_run_continual_training` called `trainer.fit()` per sub-task without ever
calling `update.consolidate()` at a boundary, so EWC/SI ran with empty state.

- Fix: `_consolidate_continual_boundary` in
  `computronium/experiment/kernel/_trainer_utils.py` calls
  `update.consolidate(params)` (and `start_task()` for SI) between sub-tasks;
  `_create_continual_trainer` extracted to keep complexity within Ruff limits.
  Failing-then-passing test:
  `tests/integration/test_continual_boundary_consolidation.py`.
- Second continual task: `permuted_mnist` registered in `task_registry.py`
  (`("vision", "continual")`, derived bar 0.119), `domains/registry.py`, and
  `domains/factory.py`, using the existing `PermutedMNIST` with `set_task`.
  Failing-then-passing test:
  `tests/integration/test_permuted_mnist_continual_task.py`.
- `results/plan/todo167/c1_preregistration.json` froze n=5 paired fresh
  seeds, arms (euclidean/EWC/SI), matched boxes per task, and margin 0.05 on
  `avg_forgetting` and `mean_final_acc` before any C1 row ran.

**C1 paired results (n=5, version `39545378f21c5ce6`):**

| task | arm vs euclidean | avg_forgetting Δ [CI] | mean_final_acc Δ [CI] | verdict |
|---|---|---|---|---|
| split_mnist (5 segments) | EWC | −0.2427 [−0.2635, −0.2220] | +0.1644 [0.1423, 0.1866] | **CLAIM** (MDE ≤ 0.05) |
| split_mnist | SI | +0.0288 [−0.0127, 0.0703] | −0.0528 [−0.0900, −0.0155] | powered null / negative |
| permuted_mnist (3 segments) | EWC | −0.0024 [−0.0109, 0.0061] | −0.2840 [−0.3010, −0.2671] | **NEGATIVE** |
| permuted_mnist | SI | −0.0031 [−0.0110, 0.0049] | −0.2816 [−0.2961, −0.2670] | **NEGATIVE** |

The split-MNIST trade-off is explicit: EWC's last-task `val_acc` 0.8009 vs
euclidean 0.9781, while `backward_transfer` improves by +0.3064. On
`permuted_mnist` at default penalties both consolidation arms collapse
`mean_final_acc` (~0.10 vs 0.385); an un-capped exploratory smoke (full
batches) also produced non-finite loss for SI on 2/2 seeds, mechanism:
SI importance `Ω = W/(Δ² + ε)` with `ε=1e-3` explodes when the parameter
delta between task boundaries is small on the 10-class task. Both are
recorded as task-dependent capability limits, not mechanism verdicts.

## Pass 5 — synthesis and gates

- Plan gate: **PASS** (16/16 cells qualified).
- 12-task coverage gate: **PASS** (legal 577, 0 unfinished).
- Capabilities: 70 legal primitives, 70 measured, 64 viable, 10 kernel_verified;
  unavailable: `plasticity.rule_state`, `plasticity.substrate_coupled`.
- `comp doctor`: exit 0, version `39545378f21c5ce6`.
- `defect_tracker --check-gaps`: clean.
- Hygiene: `uv run ruff format --check`, `uv run ruff check`, `uv run pyright`
  on all changed files; 45 lock/integration tests pass. Global `ruff` 0.15.9
  rejects the legacy `line-too-long` ignore in `pyproject.toml`; the
  project-pinned `uv run ruff` 0.17.5 is the toolchain.

## Named gaps and defects carried

| Item | Status |
|---|---|
| LwF / replay as 6-axis primitives | capability gap: need trainer-level loss and data-buffer hooks |
| SI divergence on uncapped permuted_mnist | capability limit: `Ω = W/(Δ² + ε)` explodes at small Δ; default box C1 negative |
| `graph_classification` | accepted capability gap (only graph geometry legal; no cell above bar) |
| `pendulum` env hang, `optical_mnist_sim` transient error | documented; not on panel |
| H7 update × credit interaction | descriptive only by decision |

## Budget ledger

| pass | cap | spent | remaining |
|---|---:|---:|---:|
| 0 preflight + cleanup | 30 | ~30 | 0 |
| 1 lazy optimization + re-measure | 40 | 40 | 0 |
| 2 lead confirms | 80 | 270 + 40 pilot + 40 re-confirm | 0 (decided) |
| 3 coverage lane | 2000 | 417 | 1583 (gate PASS) |
| 4 continual build + compare | 120 | 30 C1 + 6 smoke | 0 (decided) |
| 5 synthesis | 0 | 0 | 0 |

Pass 2 exceeded its nominal cap because fresh paired pilots and disjoint
seed-list re-confirms were required to satisfy the claim gate's
`direction_check_before` and `two_fresh_disjoint_lists` checks.
